"""Build the detector from the models on disk and the evaluation (REQ-IOD-002).

A class is offered only when its model loaded with the pinned hash AND the
evaluation on the corpus shows a recall at or above the floor. Without an
evaluation entry a loaded model is listed in ``about`` but not offered.
"""

import json
import os
from pathlib import Path
from typing import Any, Callable, Optional

from src.api.image_regions import face, plate, signature, text
from src.api.image_regions.detector import (
    DEFAULT_TIMEOUT_SECONDS,
    ClassModel,
    ImageRegionDetector,
    ModelRecord,
)

EVALUATION_FILE = Path(__file__).with_name("evaluation.json")
DEFAULT_RECALL_FLOOR = 0.9

# Class name to (weights file or directory name, loader, record).
LOADERS: dict[str, tuple[str, Callable[[Path], Optional[Any]], ModelRecord]] = {
    "SIGNATURE": (
        "signature_conditional_detr_50",
        signature.load,
        signature.record(),
    ),
    "FACE": ("face_detection_yunet_2023mar.onnx", face.load, face.record()),
    "LICENSE_PLATE": (
        "license_plate_detection_lpd_yunet_2023mar.onnx",
        plate.load,
        plate.record(),
    ),
}


def read_evaluation(path: Path = EVALUATION_FILE) -> dict[str, Any]:
    """The per-class evaluation, or an empty one when there is none yet."""
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def meets_floor(evaluation: dict[str, Any], entity_type: str, floor: float) -> bool:
    """Whether the class's measured recall reaches the floor."""
    entry = evaluation.get("classes", {}).get(entity_type)
    if not isinstance(entry, dict):
        return False
    recall = entry.get("recall")
    return isinstance(recall, (int, float)) and recall >= floor


def build_detector(
    model_dir: Path,
    evaluation: dict[str, Any],
    floor: float,
    loaders: Optional[dict] = None,
    text_loader: Optional[Callable[[], Optional[text.TextModel]]] = None,
) -> ImageRegionDetector:
    """Load every model that is there; offer those that meet the floor.

    The OCR text leg (REQ-ITE-001) is one model for several types; each of its
    types is offered on its own evaluation entry, like an object class.
    """
    models: list[ClassModel] = []
    records: list[ModelRecord] = []
    for entity_type, (file_name, loader, record) in (loaders or LOADERS).items():
        model = loader(model_dir / file_name)
        if model is None:
            continue
        records.append(record)
        if meets_floor(evaluation, entity_type, floor):
            models.append(model)
    text_model = (text_loader or text.load)()
    if text_model is not None:
        records.extend(text.records(text_model.binary))
        offered = tuple(
            entity_type
            for entity_type in text_model.entity_types
            if meets_floor(evaluation, entity_type, floor)
        )
        if offered:
            models.append(text_model.offering(offered))
    return ImageRegionDetector(models=models, records=records)


def detector_from_environment() -> ImageRegionDetector:
    """The detector for this process, from IMAGE_REGIONS_* settings.

    IMAGE_REGIONS_MODEL_DIR (weights), IMAGE_REGIONS_RECALL_FLOOR (default 0.9)
    and IMAGE_REGIONS_TIMEOUT_SECONDS (per image, default 30).
    """
    model_dir = Path(os.getenv("IMAGE_REGIONS_MODEL_DIR", "models"))
    floor = float(os.getenv("IMAGE_REGIONS_RECALL_FLOOR", str(DEFAULT_RECALL_FLOOR)))
    detector = build_detector(model_dir, read_evaluation(), floor)
    timeout = float(
        os.getenv("IMAGE_REGIONS_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS))
    )
    if timeout > 0:
        detector.timeout_seconds = timeout
    return detector
