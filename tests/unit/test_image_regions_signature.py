"""SIGNATURE: conditional DETR decoding, preprocessing and the pinned files.

The model itself needs PyTorch, which CI does not install; the real-model test
runs only where IMAGE_REGIONS_MODEL_DIR holds the pinned weights and torch is
importable (the image build, or a lane's sandbox), and is skipped otherwise.
"""

import json
import os
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from src.api.image_regions import registry, signature

ROOT = Path(__file__).parents[1] / "fixtures" / "image-regions"


def _logit(probability: float) -> float:
    """The logit whose sigmoid is the probability."""
    return float(np.log(probability / (1 - probability)))


def test_a_confident_query_becomes_a_relative_region() -> None:
    """(cx, cy, w, h) relative becomes (x, y, w, h); the score is the sigmoid."""
    logits = np.array([[_logit(0.9)], [_logit(0.1)]], np.float32)
    boxes = np.array([[0.5, 0.75, 0.2, 0.1], [0.2, 0.2, 0.1, 0.1]], np.float32)
    regions = signature.to_regions(logits, boxes)
    assert len(regions) == 1
    region = regions[0]
    assert region.entity_type == "SIGNATURE"
    assert np.isclose(region.x, 0.4) and np.isclose(region.y, 0.7)
    assert np.isclose(region.w, 0.2) and np.isclose(region.h, 0.1)
    assert np.isclose(region.confidence, 0.9, atol=1e-4)


def test_a_box_past_the_edge_is_clipped_to_the_image() -> None:
    logits = np.array([[_logit(0.8)]], np.float32)
    boxes = np.array([[0.95, 0.5, 0.2, 0.2]], np.float32)
    region = signature.to_regions(logits, boxes)[0]
    assert np.isclose(region.x + region.w, 1.0)
    assert 0 <= region.x <= 1 and 0 <= region.y <= 1


def test_overlapping_queries_keep_the_best_one() -> None:
    logits = np.array([[_logit(0.7)], [_logit(0.9)]], np.float32)
    boxes = np.array([[0.5, 0.5, 0.2, 0.1], [0.51, 0.5, 0.2, 0.1]], np.float32)
    regions = signature.to_regions(logits, boxes)
    assert [round(r.confidence, 2) for r in regions] == [0.9]


def test_preprocessing_is_640_square_and_imagenet_normalised() -> None:
    blob = signature.preprocess(Image.new("RGB", (850, 1100), "white"))
    assert blob.shape == (1, 3, 640, 640)
    expected = (1.0 - signature.MEAN) / signature.STD
    assert np.allclose(blob[0, :, 0, 0], expected)


def test_a_missing_or_changed_file_is_not_loaded(tmp_path: Path) -> None:
    """No directory, or any pinned file with another hash, means no model."""
    assert signature.load(tmp_path / "absent") is None
    for name in signature.FILES:
        (tmp_path / name).write_text("{}")
    assert not signature.pinned(tmp_path)
    assert signature.load(tmp_path) is None


def test_the_registry_loads_signature_from_its_directory() -> None:
    name, loader, record = registry.LOADERS["SIGNATURE"]
    assert loader is signature.load
    assert record.licence == "Apache-2.0"
    assert record.sha256 == signature.FILES["model.safetensors"]
    assert name == "signature_conditional_detr_50"


def _model_dir() -> Path:
    return Path(os.getenv("IMAGE_REGIONS_MODEL_DIR", "models")) / registry.LOADERS[
        "SIGNATURE"
    ][0]


def test_a_signature_on_page_two_is_found() -> None:
    """The real model finds the signature of the page-2 fixture (IoU >= 0.5)."""
    pytest.importorskip("torch")
    pytest.importorskip("timm")
    model = signature.load(_model_dir())
    if model is None:
        pytest.skip("no pinned SIGNATURE weights in IMAGE_REGIONS_MODEL_DIR")
    from src.api.image_regions.evaluation import box_iou

    labels = json.loads((ROOT / "labels.json").read_text())
    wanted = labels["images"]["signed-letter-p2.png"]["labels"][0]["box"]
    with Image.open(ROOT / "corpus" / "signed-letter-p2.png") as image:
        found = model.detect(image.convert("RGB"))
    assert any(
        box_iou(wanted, {"x": r.x, "y": r.y, "w": r.w, "h": r.h}) >= 0.5
        for r in found
    )
