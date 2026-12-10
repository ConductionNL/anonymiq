"""LICENSE_PLATE: LPD_YuNet (OpenCV Zoo, Apache-2.0) run with ONNX Runtime, on the CPU.

Trained on Chinese plates; the corpus evaluation decides whether it is offered
for Dutch plates (REQ-IOD-002). Decoding follows OpenCV Zoo's ``lpd_yunet.py``:
prior boxes over strides 8/16/32/64, a four-corner quad per prior, score
sqrt(cls * iou), then non-maximum suppression on the quad's bounding box.
"""

from itertools import product
from pathlib import Path
from typing import Any, Optional

import numpy as np
from PIL import Image

from src.api.image_regions.detector import ModelRecord, Region
from src.api.image_regions.face import sha256_of, suppress

MODEL_NAME = "LPD_YuNet license_plate_detection_lpd_yunet_2023mar"
MODEL_VERSION = "2023mar"
MODEL_LICENCE = "Apache-2.0"
MODEL_SHA256 = "6d4978a7b6d25514d5e24811b82bfb511d166bdd8ca3b03aa63c1623d4d039c7"
INPUT_W, INPUT_H = 320, 240
MIN_SIZES = ((10, 16, 24), (32, 48), (64, 96), (128, 192, 256))
STEPS = (8, 16, 32, 64)
VARIANCE = 0.1
SCORE_THRESHOLD = 0.8


def record() -> ModelRecord:
    """What the about route says of this model."""
    return ModelRecord(
        "LICENSE_PLATE", MODEL_NAME, MODEL_VERSION, MODEL_LICENCE, MODEL_SHA256
    )


def priors() -> np.ndarray:
    """The prior boxes (cx, cy, sw, sh), relative, as lpd_yunet.py builds them."""
    second = [int(int((INPUT_H + 1) / 2) / 2), int(int((INPUT_W + 1) / 2) / 2)]
    maps = []
    current = [int(second[0] / 2), int(second[1] / 2)]
    for _ in range(4):
        maps.append(current)
        current = [int(current[0] / 2), int(current[1] / 2)]
    out = []
    for k, (rows, cols) in enumerate(maps):
        for i, j in product(range(rows), range(cols)):
            for size in MIN_SIZES[k]:
                out.append(
                    [
                        (j + 0.5) * STEPS[k] / INPUT_W,
                        (i + 0.5) * STEPS[k] / INPUT_H,
                        size / INPUT_W,
                        size / INPUT_H,
                    ]
                )
    return np.array(out, dtype=np.float32)


PRIORS = priors()


def decode(
    loc: np.ndarray, conf: np.ndarray, iou: np.ndarray
) -> list[tuple[float, float, float, float, float]]:
    """Boxes (x1, y1, x2, y2, score) in input pixels around each quad, above the threshold."""
    scores = np.sqrt(conf[:, 1] * np.clip(iou[:, 0], 0, 1))
    scale = np.array([INPUT_W, INPUT_H], dtype=np.float32)
    found = []
    for index in np.nonzero(scores >= SCORE_THRESHOLD)[0]:
        prior = PRIORS[index]
        corners = [
            (prior[0:2] + loc[index, a : a + 2] * VARIANCE * prior[2:4]) * scale
            for a in (4, 6, 10, 12)
        ]
        xs = [float(c[0]) for c in corners]
        ys = [float(c[1]) for c in corners]
        found.append((min(xs), min(ys), max(xs), max(ys), float(scores[index])))
    return suppress(found)


def to_region(
    box: tuple[float, float, float, float, float], size: tuple[int, int]
) -> Optional[Region]:
    """Map an input-pixel box back onto the (stretched) image, relative 0-1."""
    x1 = min(max(box[0] / INPUT_W, 0.0), 1.0)
    y1 = min(max(box[1] / INPUT_H, 0.0), 1.0)
    x2 = min(max(box[2] / INPUT_W, 0.0), 1.0)
    y2 = min(max(box[3] / INPUT_H, 0.0), 1.0)
    if x2 <= x1 or y2 <= y1:
        return None
    return Region("LICENSE_PLATE", x1, y1, x2 - x1, y2 - y1, round(min(box[4], 1.0), 4))


class PlateModel:
    """LPD_YuNet on ONNX Runtime; the image is resized to 320 x 240."""

    entity_type = "LICENSE_PLATE"

    def __init__(self, session: Any) -> None:
        """Keep the inference session."""
        self.session = session

    def detect(self, image: Image.Image) -> list[Region]:
        """The plates in the image."""
        resized = image.convert("RGB").resize((INPUT_W, INPUT_H))
        rgb = np.asarray(resized, dtype=np.float32)
        blob = rgb[:, :, ::-1].transpose(2, 0, 1)[np.newaxis, ...].copy()
        loc, conf, iou = self.session.run(
            ["loc", "conf", "iou"], {self.session.get_inputs()[0].name: blob}
        )
        regions = [to_region(box, image.size) for box in decode(loc, conf, iou)]
        return [region for region in regions if region is not None]


def load(path: Path) -> Optional[PlateModel]:
    """Load the model when the file is there with the pinned hash, else None."""
    if not path.is_file() or sha256_of(path) != MODEL_SHA256:
        return None
    try:
        import onnxruntime
    except ImportError:
        return None
    return PlateModel(
        onnxruntime.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    )
