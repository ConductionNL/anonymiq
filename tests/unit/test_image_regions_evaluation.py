"""Precision and recall per class on the corpus, and the floor gate (2.2)."""

import json
import os
from pathlib import Path

import pytest
from PIL import Image

from src.api.image_regions import registry
from src.api.image_regions.detector import Region
from src.api.image_regions.evaluation import box_iou, evaluate, evaluate_all

ROOT = Path(__file__).parents[1] / "fixtures" / "image-regions"
LABELS = json.loads((ROOT / "labels.json").read_text())


class _Oracle:
    """Answers the labels of the image it is shown, found by its size and pixels."""

    entity_type = "SIGNATURE"

    def __init__(self, shift: float = 0.0, extra: bool = False) -> None:
        self.shift, self.extra = shift, extra
        self._by_bytes = {}
        for name, entry in LABELS["images"].items():
            with Image.open(ROOT / "corpus" / name) as image:
                self._by_bytes[image.convert("RGB").tobytes()] = entry["labels"]

    def detect(self, image: Image.Image) -> list[Region]:
        labels = self._by_bytes[image.convert("RGB").tobytes()]
        found = [
            Region(
                label["entityType"],
                min(label["box"]["x"] + self.shift, 1 - label["box"]["w"]),
                label["box"]["y"],
                label["box"]["w"],
                label["box"]["h"],
                0.9,
            )
            for label in labels
        ]
        if self.extra:
            found.append(Region("SIGNATURE", 0.0, 0.0, 0.05, 0.05, 0.5))
        return found


def test_iou_of_equal_and_disjoint_boxes() -> None:
    box = {"x": 0.1, "y": 0.1, "w": 0.2, "h": 0.2}
    assert abs(box_iou(box, box) - 1.0) < 1e-9
    assert box_iou(box, {"x": 0.5, "y": 0.5, "w": 0.1, "h": 0.1}) == 0.0


def test_a_perfect_model_has_recall_and_precision_one() -> None:
    result = evaluate(_Oracle(), ROOT / "corpus", LABELS)
    assert result["labelled"] == 21
    assert (result["recall"], result["precision"]) == (1.0, 1.0)


def test_a_box_that_misses_by_more_than_half_is_not_a_match() -> None:
    result = evaluate(_Oracle(shift=0.5), ROOT / "corpus", LABELS)
    assert result["truePositives"] < result["labelled"]


def test_extra_regions_lower_precision_not_recall() -> None:
    result = evaluate(_Oracle(extra=True), ROOT / "corpus", LABELS)
    assert result["recall"] == 1.0
    assert result["precision"] < 1.0


def test_the_document_names_corpus_and_iou() -> None:
    document = evaluate_all([_Oracle()], ROOT / "corpus", LABELS)
    assert document["corpusVersion"] == LABELS["corpusVersion"]
    assert document["iou"] == 0.5
    assert set(document["classes"]) == {"SIGNATURE"}


def test_every_offered_class_meets_the_recall_floor() -> None:
    """The shipped evaluation never offers a class below the floor."""
    floor = float(
        os.getenv("IMAGE_REGIONS_RECALL_FLOOR", str(registry.DEFAULT_RECALL_FLOOR))
    )
    evaluation = registry.read_evaluation()
    for entity_type, entry in evaluation.get("classes", {}).items():
        if registry.meets_floor(evaluation, entity_type, floor):
            assert entry["recall"] >= floor
            assert entry["labelled"] >= 5, f"{entity_type}: too few labels to offer"


def test_the_shipped_evaluation_was_measured_on_this_corpus() -> None:
    """A changed corpus needs a new measurement before any class is offered."""
    evaluation = registry.read_evaluation()
    if evaluation:
        assert evaluation["corpusVersion"] == LABELS["corpusVersion"]


def test_the_written_document_reads_back(tmp_path: Path) -> None:
    from src.api.image_regions.evaluation import write

    document = evaluate_all([_Oracle()], ROOT / "corpus", LABELS)
    write(document, tmp_path / "evaluation.json")
    assert registry.read_evaluation(tmp_path / "evaluation.json") == document


def test_the_timeout_comes_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """IMAGE_REGIONS_TIMEOUT_SECONDS sets the per-page timeout; 0 keeps the default."""
    from src.api.image_regions.detector import DEFAULT_TIMEOUT_SECONDS

    monkeypatch.setenv("IMAGE_REGIONS_MODEL_DIR", str(tmp_path))
    monkeypatch.setenv("IMAGE_REGIONS_TIMEOUT_SECONDS", "12.5")
    assert registry.detector_from_environment().timeout_seconds == 12.5
    monkeypatch.setenv("IMAGE_REGIONS_TIMEOUT_SECONDS", "0")
    assert registry.detector_from_environment().timeout_seconds == DEFAULT_TIMEOUT_SECONDS
