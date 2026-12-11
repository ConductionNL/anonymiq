"""LICENSE_PLATE: LPD_YuNet priors and decoding, and the pinned hash."""

from pathlib import Path

import numpy as np

from src.api.image_regions import plate
from src.api.image_regions.detector import Region


def test_the_priors_match_the_models_output_count() -> None:
    """The ONNX model answers 4385 rows for a 320 x 240 input."""
    assert plate.PRIORS.shape == (4385, 4)


def test_a_hit_decodes_to_the_box_around_its_quad() -> None:
    """Zero offsets put every corner on the prior centre; offsets spread the quad."""
    rows = len(plate.PRIORS)
    loc = np.zeros((rows, 14), np.float32)
    conf = np.zeros((rows, 2), np.float32)
    iou = np.zeros((rows, 1), np.float32)
    index = 0
    conf[index, 1], iou[index, 0] = 0.9, 0.9
    loc[index, 4:6] = [-10, -5]
    loc[index, 6:8] = [10, -5]
    loc[index, 10:12] = [10, 5]
    loc[index, 12:14] = [-10, 5]
    boxes = plate.decode(loc, conf, iou)
    assert len(boxes) == 1
    cx, cy, sw, sh = plate.PRIORS[index]
    x1, y1, x2, y2, score = boxes[0]
    assert np.isclose(x1, (cx - 10 * 0.1 * sw) * 320)
    assert np.isclose(y2, (cy + 5 * 0.1 * sh) * 240)
    assert np.isclose(score, 0.9)


def test_a_weak_hit_is_dropped() -> None:
    rows = len(plate.PRIORS)
    conf = np.zeros((rows, 2), np.float32)
    conf[0, 1] = 0.5
    iou = np.ones((rows, 1), np.float32)
    assert plate.decode(np.zeros((rows, 14), np.float32), conf, iou) == []


def test_a_box_maps_to_relative_coordinates() -> None:
    region = plate.to_region((32, 24, 96, 48, 0.95), (1000, 800))
    assert region is not None and region.entity_type == "LICENSE_PLATE"
    expected = Region("LICENSE_PLATE", 0.1, 0.1, 0.2, 0.1, 0.95)
    for key in ("x", "y", "w", "h", "confidence"):
        assert np.isclose(getattr(region, key), getattr(expected, key))
    assert plate.to_region((-5, -5, -1, -1, 0.9), (1000, 800)) is None


def test_a_missing_or_changed_weights_file_is_not_loaded(tmp_path: Path) -> None:
    assert plate.load(tmp_path / "absent.onnx") is None
    changed = tmp_path / "changed.onnx"
    changed.write_bytes(b"x")
    assert plate.load(changed) is None
