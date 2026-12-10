"""SIGNATURE: tech4humans conditional-detr-50-signature-detector (Apache-2.0).

Conditional DETR with a ResNet-50 backbone, fine-tuned on document pages to
find handwritten signatures; run with PyTorch on the CPU through transformers
(both already in the image for the NER engine) and timm for the backbone. The
weights directory is pinned by sha256 per file; a missing file or a different
hash means the model is not loaded and SIGNATURE is not offered (REQ-IOD-002).
Nothing is downloaded at load time: the backbone is built without ImageNet
weights and every weight comes from the pinned file.

Pre- and post-processing follow the model's ``preprocessor_config.json``:
resize to 640 x 640 (bilinear), scale to 0-1, ImageNet mean and std; a box is
(cx, cy, w, h) relative to the image and its score the sigmoid of its logit.
"""

from pathlib import Path
from typing import Any, Optional

import numpy as np
from PIL import Image

from src.api.image_regions.detector import ModelRecord, Region
from src.api.image_regions.face import sha256_of, suppress

MODEL_NAME = "tech4humans conditional-detr-50-signature-detector"
MODEL_VERSION = "9582471a229a9cbbe721e56dcd4e95e1fef7cb8b"
MODEL_LICENCE = "Apache-2.0"
MODEL_SHA256 = "d76af422bc714de4e13e585e25ed5cf64f2934c795f70450f642a3769c363bde"
# Every file in the weights directory, pinned.
FILES = {
    "model.safetensors": MODEL_SHA256,
    "config.json": "7824c75d76c3c73daf0411d2e6da3d66ddab9e9a0ff545b948d9e2d62fcac3e7",
    "preprocessor_config.json": (
        "191f9d2429a42bc4d3a0f0a67e3e2d8e38436d733ffd68679e7202c3767b8e4f"
    ),
}
INPUT_SIZE = 640
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)
SCORE_THRESHOLD = 0.5


def record() -> ModelRecord:
    """What the about route says of this model."""
    return ModelRecord(
        "SIGNATURE", MODEL_NAME, MODEL_VERSION, MODEL_LICENCE, MODEL_SHA256
    )


def preprocess(image: Image.Image) -> np.ndarray:
    """The 1 x 3 x 640 x 640 normalised input for an image."""
    resized = image.convert("RGB").resize(
        (INPUT_SIZE, INPUT_SIZE), Image.Resampling.BILINEAR
    )
    rgb = np.asarray(resized, dtype=np.float32) / 255.0
    return ((rgb - MEAN) / STD).transpose(2, 0, 1)[np.newaxis, ...].copy()


def to_regions(
    logits: np.ndarray, boxes: np.ndarray, threshold: float = SCORE_THRESHOLD
) -> list[Region]:
    """Regions from one image's logits (queries x 1) and boxes (queries x 4)."""
    scores = 1.0 / (1.0 + np.exp(-logits[:, 0].astype(np.float64)))
    found = []
    for index in np.nonzero(scores >= threshold)[0]:
        cx, cy, w, h = (float(v) for v in boxes[index])
        x1, y1 = max(cx - w / 2, 0.0), max(cy - h / 2, 0.0)
        x2, y2 = min(cx + w / 2, 1.0), min(cy + h / 2, 1.0)
        if x2 > x1 and y2 > y1:
            found.append((x1, y1, x2, y2, float(scores[index])))
    kept = suppress(found)
    return [
        Region("SIGNATURE", x1, y1, x2 - x1, y2 - y1, round(min(score, 1.0), 4))
        for x1, y1, x2, y2, score in kept
    ]


class SignatureModel:
    """Conditional DETR on PyTorch; the image is resized to 640 x 640."""

    entity_type = "SIGNATURE"

    def __init__(self, model: Any) -> None:
        """Keep the loaded model (in eval mode)."""
        self.model = model

    def detect(self, image: Image.Image) -> list[Region]:
        """The signatures in the image."""
        import torch

        pixels = torch.from_numpy(preprocess(image))
        with torch.no_grad():
            out = self.model(pixel_values=pixels)
        return to_regions(out.logits[0].numpy(), out.pred_boxes[0].numpy())


def pinned(directory: Path) -> bool:
    """Whether every pinned file is there with its hash."""
    return all(
        (directory / name).is_file() and sha256_of(directory / name) == digest
        for name, digest in FILES.items()
    )


def load(directory: Path) -> Optional[SignatureModel]:
    """Load the model when every file is there with the pinned hash, else None."""
    if not directory.is_dir() or not pinned(directory):
        return None
    try:
        import torch  # noqa: F401 (the model runs on it)
        from transformers import (
            ConditionalDetrConfig,
            ConditionalDetrForObjectDetection,
        )
    except ImportError:
        return None
    try:
        config = ConditionalDetrConfig.from_json_file(str(directory / "config.json"))
        # The backbone's weights are in the pinned file; never fetch ImageNet ones.
        config.use_pretrained_backbone = False
        model = ConditionalDetrForObjectDetection.from_pretrained(
            str(directory), config=config, local_files_only=True
        )
    except (ImportError, OSError, ValueError):
        return None
    return SignatureModel(model.eval())
