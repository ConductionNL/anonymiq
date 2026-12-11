"""Measure precision and recall per class on the labelled corpus (task 2.2).

A found region counts as a true positive when it has the label's class and an
intersection over union of at least 0.5 with a not yet matched label of the
same image; each label matches at most once. The result is written to
``evaluation.json`` next to this module, which the registry reads to decide
which classes are offered.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image

from src.api.image_regions.detector import ClassModel, Region

IOU_MATCH = 0.5


def box_iou(a: dict[str, float], b: dict[str, float]) -> float:
    """Intersection over union of two relative {x, y, w, h} boxes."""
    ix = max(0.0, min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"]))
    iy = max(0.0, min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"]))
    inter = ix * iy
    union = a["w"] * a["h"] + b["w"] * b["h"] - inter
    return inter / union if union > 0 else 0.0


def _region_box(region: Region) -> dict[str, float]:
    """A region's box as a dict."""
    return {"x": region.x, "y": region.y, "w": region.w, "h": region.h}


def _types_of(model: ClassModel) -> tuple[str, ...]:
    """The classes a model answers: its ``entity_types``, or its one ``entity_type``."""
    return tuple(getattr(model, "entity_types", ())) or (model.entity_type,)


def evaluate_types(
    model: ClassModel, corpus_dir: Path, labels: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    """Precision and recall per class of one model over the whole corpus.

    The model runs once per image; a multi-class model (the OCR text leg) is
    measured for each of its classes from the same run.
    """
    types = _types_of(model)
    counts = {t: {"tp": 0, "fp": 0, "labelled": 0} for t in types}
    for name, entry in sorted(labels["images"].items()):
        with Image.open(corpus_dir / name) as image:
            regions = model.detect(image.convert("RGB"))
        for entity_type in types:
            wanted = [
                label["box"]
                for label in entry["labels"]
                if label["entityType"] == entity_type
            ]
            count = counts[entity_type]
            count["labelled"] += len(wanted)
            found = [r for r in regions if r.entity_type == entity_type]
            unmatched = list(wanted)
            for region in sorted(found, key=lambda r: r.confidence, reverse=True):
                best = max(
                    unmatched,
                    key=lambda box: box_iou(box, _region_box(region)),
                    default=None,
                )
                if (
                    best is not None
                    and box_iou(best, _region_box(region)) >= IOU_MATCH
                ):
                    unmatched.remove(best)
                    count["tp"] += 1
                else:
                    count["fp"] += 1
    return {t: _result(c["tp"], c["fp"], c["labelled"]) for t, c in counts.items()}


def _result(true_pos: int, false_pos: int, labelled: int) -> dict[str, Any]:
    """The evaluation entry of one class."""
    recall = true_pos / labelled if labelled else 0.0
    found_total = true_pos + false_pos
    precision = true_pos / found_total if found_total else 0.0
    return {
        "labelled": labelled,
        "truePositives": true_pos,
        "falsePositives": false_pos,
        "recall": round(recall, 4),
        "precision": round(precision, 4),
    }


def evaluate(
    model: ClassModel, corpus_dir: Path, labels: dict[str, Any]
) -> dict[str, Any]:
    """Precision and recall of one class model over the whole corpus."""
    return evaluate_types(model, corpus_dir, labels)[model.entity_type]


def evaluate_all(
    models: list[ClassModel], corpus_dir: Path, labels: dict[str, Any]
) -> dict[str, Any]:
    """The evaluation document for every given model."""
    classes: dict[str, Any] = {}
    for model in models:
        classes.update(evaluate_types(model, corpus_dir, labels))
    return {
        "corpusVersion": labels.get("corpusVersion"),
        "iou": IOU_MATCH,
        "measuredAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "classes": classes,
    }


def write(document: dict[str, Any], path: Path) -> None:
    """Write the evaluation document as the registry reads it."""
    path.write_text(json.dumps(document, indent=2, sort_keys=True) + "\n")
