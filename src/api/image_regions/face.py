"""FACE: YuNet (OpenCV Zoo, MIT) run with ONNX Runtime (MIT), on the CPU.

The weights are pinned by sha256; a missing file or a different hash means the
model is not loaded and FACE is not offered (REQ-IOD-002). Decoding follows
OpenCV's FaceDetectorYN for the 2023mar model: anchor-free, strides 8/16/32,
score sqrt(cls * obj), then non-maximum suppression.
"""

import hashlib
import math
from pathlib import Path
from typing import Any, Optional

import numpy as np
from PIL import Image

from src.api.image_regions.detector import ModelRecord, Region

MODEL_NAME = "YuNet face_detection_yunet_2023mar"
MODEL_VERSION = "2023mar"
MODEL_LICENCE = "MIT"
MODEL_SHA256 = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
INPUT_SIZE = 640
STRIDES = (8, 16, 32)
SCORE_THRESHOLD = 0.9
NMS_IOU = 0.3


def sha256_of(path: Path) -> str:
    """The sha256 of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 16), b""):
            digest.update(chunk)
    return digest.hexdigest()


def record() -> ModelRecord:
    """What the about route says of this model."""
    return ModelRecord("FACE", MODEL_NAME, MODEL_VERSION, MODEL_LICENCE, MODEL_SHA256)


def letterbox(image: Image.Image) -> tuple[np.ndarray, float, int, int]:
    """Scale the image into a 640 square, padded; return the BGR blob and the mapping."""
    width, height = image.size
    scale = INPUT_SIZE / max(width, height)
    new_w, new_h = max(1, round(width * scale)), max(1, round(height * scale))
    resized = image.convert("RGB").resize((new_w, new_h))
    canvas = Image.new("RGB", (INPUT_SIZE, INPUT_SIZE))
    pad_x, pad_y = (INPUT_SIZE - new_w) // 2, (INPUT_SIZE - new_h) // 2
    canvas.paste(resized, (pad_x, pad_y))
    rgb = np.asarray(canvas, dtype=np.float32)
    blob = rgb[:, :, ::-1].transpose(2, 0, 1)[np.newaxis, ...].copy()
    return blob, scale, pad_x, pad_y


def decode(
    outputs: dict[str, np.ndarray],
) -> list[tuple[float, float, float, float, float]]:
    """Boxes (x1, y1, x2, y2, score) in input pixels, above the threshold."""
    found = []
    for stride in STRIDES:
        cols = INPUT_SIZE // stride
        cls = np.clip(outputs[f"cls_{stride}"][0, :, 0], 0, 1)
        obj = np.clip(outputs[f"obj_{stride}"][0, :, 0], 0, 1)
        bbox = outputs[f"bbox_{stride}"][0]
        scores = np.sqrt(cls * obj)
        for index in np.nonzero(scores >= SCORE_THRESHOLD)[0]:
            row, col = divmod(int(index), cols)
            cx = (col + float(bbox[index, 0])) * stride
            cy = (row + float(bbox[index, 1])) * stride
            w = math.exp(float(bbox[index, 2])) * stride
            h = math.exp(float(bbox[index, 3])) * stride
            found.append(
                (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, float(scores[index]))
            )
    return suppress(found)


def suppress(
    boxes: list[tuple[float, float, float, float, float]],
) -> list[tuple[float, float, float, float, float]]:
    """Non-maximum suppression: keep the best box of every overlapping group."""
    kept: list[tuple[float, float, float, float, float]] = []
    for box in sorted(boxes, key=lambda b: b[4], reverse=True):
        if all(iou(box, other) <= NMS_IOU for other in kept):
            kept.append(box)
    return kept


def iou(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    """Intersection over union of two (x1, y1, x2, y2, ...) boxes."""
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def to_region(
    box: tuple[float, float, float, float, float],
    size: tuple[int, int],
    scale: float,
    pad: tuple[int, int],
) -> Optional[Region]:
    """Map an input-pixel box back onto the page, relative 0-1 and clipped."""
    width, height = size
    x1 = min(max((box[0] - pad[0]) / scale, 0.0), width)
    y1 = min(max((box[1] - pad[1]) / scale, 0.0), height)
    x2 = min(max((box[2] - pad[0]) / scale, 0.0), width)
    y2 = min(max((box[3] - pad[1]) / scale, 0.0), height)
    if x2 <= x1 or y2 <= y1:
        return None
    return Region(
        "FACE",
        x1 / width,
        y1 / height,
        (x2 - x1) / width,
        (y2 - y1) / height,
        round(min(max(box[4], 0.0), 1.0), 4),
    )


class FaceModel:
    """YuNet on ONNX Runtime."""

    entity_type = "FACE"

    def __init__(self, session: Any) -> None:
        """Keep the inference session."""
        self.session = session

    def detect(self, image: Image.Image) -> list[Region]:
        """The faces in the image."""
        blob, scale, pad_x, pad_y = letterbox(image)
        names = [output.name for output in self.session.get_outputs()]
        values = self.session.run(names, {self.session.get_inputs()[0].name: blob})
        outputs = dict(zip(names, values))
        regions = [
            to_region(box, image.size, scale, (pad_x, pad_y)) for box in decode(outputs)
        ]
        return [region for region in regions if region is not None]


def load(path: Path) -> Optional[FaceModel]:
    """Load the model when the file is there with the pinned hash, else None."""
    if not path.is_file() or sha256_of(path) != MODEL_SHA256:
        return None
    try:
        import onnxruntime
    except ImportError:
        return None
    session = onnxruntime.InferenceSession(
        str(path), providers=["CPUExecutionProvider"]
    )
    return FaceModel(session)
