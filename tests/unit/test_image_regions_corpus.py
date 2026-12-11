"""The image-region corpus is labelled and every label lies inside its image (2.1)."""

import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).parents[1] / "fixtures" / "image-regions"
LABELS = json.loads((ROOT / "labels.json").read_text())
CLASSES = {"SIGNATURE", "FACE", "LICENSE_PLATE", "BSN", "EMAIL", "PHONE_NUMBER", "IBAN"}


def test_every_image_has_labels_and_no_label_points_outside_its_image() -> None:
    """Each corpus file is labelled, each label is a known class inside the image."""
    files = {path.name for path in (ROOT / "corpus").glob("*.png")}
    assert files == set(LABELS["images"])
    for name, entry in LABELS["images"].items():
        with Image.open(ROOT / "corpus" / name) as image:
            assert list(image.size) == entry["size"]
        for label in entry["labels"]:
            assert label["entityType"] in CLASSES
            assert label["page"] is None or label["page"] >= 1
            box = label["box"]
            assert all(0 <= box[k] <= 1 for k in ("x", "y", "w", "h"))
            assert box["w"] > 0 and box["h"] > 0
            assert box["x"] + box["w"] <= 1 and box["y"] + box["h"] <= 1


def test_the_corpus_has_positives_and_negatives() -> None:
    """Both signature and plate positives, and pages with nothing to find."""
    counts: dict[str, int] = {}
    negatives = 0
    for entry in LABELS["images"].values():
        if not entry["labels"]:
            negatives += 1
        for label in entry["labels"]:
            counts[label["entityType"]] = counts.get(label["entityType"], 0) + 1
    assert counts.get("SIGNATURE", 0) >= 5 and counts.get("LICENSE_PLATE", 0) >= 5
    assert negatives >= 3


def test_signed_letter_p2_is_labelled_page_two() -> None:
    """The fixture REQ-IOD-001's scenario names carries one signature on page 2."""
    labels = LABELS["images"]["signed-letter-p2.png"]["labels"]
    assert [(label["entityType"], label["page"]) for label in labels] == [
        ("SIGNATURE", 2)
    ]
