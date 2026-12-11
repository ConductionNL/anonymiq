"""Measure every loaded image-region model on the corpus (object-detection 2.2).

The OCR text leg (text-entities-in-page-images) is measured per text type when
the ``tesseract`` binary is on the path.

Loads each class model from IMAGE_REGIONS_MODEL_DIR (default ``models``) with
its pinned hash, runs it over tests/fixtures/image-regions/, and writes
src/api/image_regions/evaluation.json, the document the registry reads to
decide which classes are offered. A class whose model is not there is left
out (and so stays unoffered). Run from the repository root:

    IMAGE_REGIONS_MODEL_DIR=/path/to/models uv run python scripts/evaluate_image_regions.py
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.api.image_regions import evaluation, registry, text  # noqa: E402

CORPUS = Path("tests/fixtures/image-regions")


def main() -> None:
    """Evaluate the models that load and write evaluation.json."""
    model_dir = Path(os.getenv("IMAGE_REGIONS_MODEL_DIR", "models"))
    labels = json.loads((CORPUS / "labels.json").read_text())
    models = []
    for entity_type, (name, loader, _record) in registry.LOADERS.items():
        model = loader(model_dir / name)
        if model is None:
            print(f"{entity_type}: no model with the pinned hash in {model_dir}")
            continue
        models.append(model)
    text_model = text.load()
    if text_model is None:
        print("text leg: no tesseract binary on the path")
    else:
        models.append(text_model)
    document = evaluation.evaluate_all(models, CORPUS / "corpus", labels)
    for entity_type, result in document["classes"].items():
        print(entity_type, result)
    evaluation.write(document, registry.EVALUATION_FILE)


if __name__ == "__main__":
    main()
