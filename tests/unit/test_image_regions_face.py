"""FACE: YuNet decoding, the pinned hash, and the recall-floor gate.

No weights and no ONNX Runtime are needed: the decoder is fed synthetic
outputs and the loaders are stubbed.
"""

import math
from pathlib import Path

import numpy as np
from PIL import Image

from src.api.image_regions import face, registry
from src.api.image_regions.detector import Region


def _outputs(hits: dict[int, tuple[int, int, float]]) -> dict[str, np.ndarray]:
    """YuNet-shaped outputs with a hit at (row, col, score) per stride."""
    out = {}
    for stride in face.STRIDES:
        cells = (face.INPUT_SIZE // stride) ** 2
        cls = np.zeros((1, cells, 1), np.float32)
        obj = np.zeros((1, cells, 1), np.float32)
        bbox = np.zeros((1, cells, 4), np.float32)
        if stride in hits:
            row, col, score = hits[stride]
            index = row * (face.INPUT_SIZE // stride) + col
            cls[0, index, 0] = score
            obj[0, index, 0] = score
            bbox[0, index] = [0.5, 0.5, math.log(4), math.log(4)]
        out[f"cls_{stride}"] = cls
        out[f"obj_{stride}"] = obj
        out[f"bbox_{stride}"] = bbox
    return out


def test_a_hit_decodes_to_its_box() -> None:
    """Centre (col + 0.5) * stride, size exp(log 4) * stride."""
    boxes = face.decode(_outputs({32: (2, 3, 0.95)}))
    assert len(boxes) == 1
    x1, y1, x2, y2, score = boxes[0]
    assert np.allclose((x1, y1, x2, y2), (112 - 64, 80 - 64, 112 + 64, 80 + 64))
    assert math.isclose(score, 0.95, rel_tol=1e-5)


def test_a_weak_hit_is_dropped() -> None:
    """Below the score threshold nothing is reported."""
    assert face.decode(_outputs({16: (5, 5, 0.5)})) == []


def test_overlapping_boxes_keep_the_best() -> None:
    """Non-maximum suppression keeps the higher score of two overlapping boxes."""
    kept = face.suppress(
        [(0, 0, 10, 10, 0.91), (1, 1, 11, 11, 0.97), (50, 50, 60, 60, 0.92)]
    )
    assert [box[4] for box in kept] == [0.97, 0.92]


def test_a_box_maps_back_through_the_letterbox() -> None:
    """A 1280x640 page is scaled by 0.5 and padded 160 rows; the box comes back relative."""
    _, scale, pad_x, pad_y = face.letterbox(Image.new("RGB", (1280, 640)))
    assert (scale, pad_x, pad_y) == (0.5, 0, 160)
    region = face.to_region(
        (64, 192, 128, 224, 0.93), (1280, 640), scale, (pad_x, pad_y)
    )
    assert region == Region("FACE", 0.1, 0.1, 0.1, 0.1, 0.93)


def test_a_box_outside_the_page_is_dropped() -> None:
    """A box entirely in the padding is not a region."""
    assert face.to_region((0, 0, 10, 10, 0.95), (1280, 640), 0.5, (0, 160)) is None


def test_a_missing_or_changed_weights_file_is_not_loaded(tmp_path: Path) -> None:
    """Only the pinned hash loads."""
    assert face.load(tmp_path / "absent.onnx") is None
    changed = tmp_path / "changed.onnx"
    changed.write_bytes(b"not the model")
    assert face.load(changed) is None


class _Loaded:
    entity_type = "FACE"

    def detect(self, image: Image.Image) -> list[Region]:
        return []


def _loaders(model: object | None) -> dict:
    return {"FACE": ("face.onnx", lambda path: model, face.record())}


def test_a_loaded_model_without_evaluation_is_listed_but_not_offered(
    tmp_path: Path,
) -> None:
    """REQ-IOD-002: no measured recall, no class."""
    detector = registry.build_detector(tmp_path, {}, 0.9, _loaders(_Loaded()))
    assert detector.classes() == []
    assert [r.entity_type for r in detector.records] == ["FACE"]


def test_a_model_meeting_the_floor_is_offered(tmp_path: Path) -> None:
    """Recall at the floor offers the class; below it does not."""
    good = {"classes": {"FACE": {"recall": 0.92, "precision": 0.95}}}
    bad = {"classes": {"FACE": {"recall": 0.85}}}
    assert registry.build_detector(
        tmp_path, good, 0.9, _loaders(_Loaded())
    ).classes() == ["FACE"]
    assert (
        registry.build_detector(tmp_path, bad, 0.9, _loaders(_Loaded())).classes() == []
    )


def test_a_model_that_did_not_load_is_neither_listed_nor_offered(
    tmp_path: Path,
) -> None:
    """No weights: nothing about FACE."""
    good = {"classes": {"FACE": {"recall": 0.99}}}
    detector = registry.build_detector(tmp_path, good, 0.9, _loaders(None))
    assert detector.classes() == [] and detector.records == []


def test_the_evaluation_file_is_optional(tmp_path: Path) -> None:
    """A missing or malformed evaluation reads as none."""
    assert registry.read_evaluation(tmp_path / "absent.json") == {}
    bad = tmp_path / "bad.json"
    bad.write_text("[")
    assert registry.read_evaluation(bad) == {}


def test_every_model_has_a_recorded_licence_and_hash() -> None:
    """Each class model names its licence and a sha256 that docs/image-regions.md records."""
    docs = (Path(__file__).parents[2] / "docs" / "image-regions.md").read_text()
    for entity_type, (file_name, _, record) in registry.LOADERS.items():
        assert record.entity_type == entity_type
        assert record.licence and record.licence != "AGPL"
        assert len(record.sha256) == 64 and int(record.sha256, 16) >= 0
        assert record.sha256 in docs and file_name in docs
