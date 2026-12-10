"""POST /api/v1/image/regions and its about route (object-detection-in-page-images).

No model is registered yet, so the route must refuse to answer rather than
report a clean page; a stub model stands in to prove the answer's shape.
"""

import base64
import io
import logging
import time

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from src.api.image_regions import detector as detector_module
from src.api.image_regions.detector import ImageRegionDetector, ModelRecord, Region
from tests.unit.conftest import VALID_AUTH

URL = "/api/v1/image/regions"


def _png(width: int = 200, height: int = 100, fmt: str = "PNG") -> str:
    """A blank page image, base64."""
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format=fmt)
    return base64.b64encode(buffer.getvalue()).decode()


class StubSignatureModel:
    """Finds one signature in the lower right of every page."""

    entity_type = "SIGNATURE"

    def detect(self, image: Image.Image) -> list[Region]:
        """One signature box."""
        return [Region("SIGNATURE", 0.6, 0.8, 0.3, 0.1, 0.91)]


class SlowModel:
    """Takes longer than the timeout."""

    entity_type = "FACE"

    def detect(self, image: Image.Image) -> list[Region]:
        """Sleep past the timeout."""
        time.sleep(0.5)
        return []


@pytest.fixture
def with_detector(monkeypatch: pytest.MonkeyPatch):
    """Install a detector for one test."""

    def install(detector: ImageRegionDetector) -> None:
        monkeypatch.setattr(detector_module, "_detector", detector)

    yield install


def test_refuses_a_caller_without_credentials(client: TestClient) -> None:
    """The route sits behind HTTP Basic, like the other routes."""
    assert client.post(URL, json={"image": _png(), "page": 1}).status_code == 401
    assert client.get(URL + "/about").status_code == 401


def test_no_class_available_is_503_not_a_clean_page(
    client: TestClient, with_detector
) -> None:
    """Without a loaded model the answer is 503, never 200 with no regions."""
    with_detector(ImageRegionDetector())
    response = client.post(URL, json={"image": _png(), "page": 1}, auth=VALID_AUTH)
    assert response.status_code == 503


def test_a_signature_on_page_two_is_answered_in_openregisters_shape(
    client: TestClient, with_detector
) -> None:
    """The answer carries page, box 0-1, entityType, confidence and the detector."""
    with_detector(ImageRegionDetector(models=[StubSignatureModel()]))
    response = client.post(URL, json={"image": _png(), "page": 2}, auth=VALID_AUTH)

    assert response.status_code == 200
    body = response.json()
    assert body["regions"] == [
        {
            "page": 2,
            "box": {"x": 0.6, "y": 0.8, "w": 0.3, "h": 0.1},
            "entityType": "SIGNATURE",
            "confidence": 0.91,
        }
    ]
    assert body["detector"]["name"] == detector_module.DETECTOR_NAME
    assert body["detector"]["version"] == detector_module.DETECTOR_VERSION
    assert body["detector"]["classes"] == ["SIGNATURE"]


def test_a_standalone_image_has_page_null(client: TestClient, with_detector) -> None:
    """page null is echoed for an image that is not a page."""
    with_detector(ImageRegionDetector(models=[StubSignatureModel()]))
    body = client.post(URL, json={"image": _png(fmt="JPEG")}, auth=VALID_AUTH).json()
    assert body["regions"][0]["page"] is None


@pytest.mark.parametrize(
    "image",
    ["not base64 at all!", base64.b64encode(b"plain text, no image").decode()],
    ids=["not-base64", "not-an-image"],
)
def test_an_undecodable_image_is_422(
    client: TestClient, with_detector, image: str
) -> None:
    """An image that cannot be read is a 422 with a reason, not a clean page."""
    with_detector(ImageRegionDetector(models=[StubSignatureModel()]))
    response = client.post(URL, json={"image": image, "page": 1}, auth=VALID_AUTH)
    assert response.status_code == 422
    assert response.json()["detail"]


def test_an_unsupported_format_is_422(client: TestClient, with_detector) -> None:
    """A GIF is not one of the page formats."""
    with_detector(ImageRegionDetector(models=[StubSignatureModel()]))
    response = client.post(
        URL, json={"image": _png(fmt="GIF"), "page": 1}, auth=VALID_AUTH
    )
    assert response.status_code == 422


def test_a_page_below_one_is_refused(client: TestClient) -> None:
    """page is null or a whole number from 1."""
    response = client.post(URL, json={"image": _png(), "page": 0}, auth=VALID_AUTH)
    assert response.status_code == 422


def test_an_oversized_image_is_413(
    client: TestClient, with_detector, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Over the pixel limit, or over the byte limit, is 413."""
    with_detector(ImageRegionDetector(models=[StubSignatureModel()]))
    monkeypatch.setattr(detector_module, "MAX_PIXELS", 100 * 100)
    response = client.post(
        URL, json={"image": _png(200, 100), "page": 1}, auth=VALID_AUTH
    )
    assert response.status_code == 413

    monkeypatch.setattr(detector_module, "MAX_BODY_BYTES", 10)
    response = client.post(URL, json={"image": _png(5, 5), "page": 1}, auth=VALID_AUTH)
    assert response.status_code == 413


def test_a_model_timeout_is_503(client: TestClient, with_detector) -> None:
    """A model that does not finish in time is a 503."""
    with_detector(ImageRegionDetector(models=[SlowModel()], timeout_seconds=0.05))
    response = client.post(URL, json={"image": _png(), "page": 1}, auth=VALID_AUTH)
    assert response.status_code == 503


def test_a_missing_model_drops_its_class(client: TestClient, with_detector) -> None:
    """Only classes with a loaded model are listed as looked for."""
    with_detector(ImageRegionDetector(models=[StubSignatureModel()]))
    about = client.get(URL + "/about", auth=VALID_AUTH).json()
    assert about["classes"] == ["SIGNATURE"]
    assert about["knownClasses"] == ["SIGNATURE", "FACE", "LICENSE_PLATE"]


def test_about_lists_models(client: TestClient, with_detector) -> None:
    """The about answer names each model with its licence and hash."""
    record = ModelRecord("SIGNATURE", "stub", "1", "MIT", "0" * 64)
    with_detector(ImageRegionDetector(models=[StubSignatureModel()], records=[record]))
    about = client.get(URL + "/about", auth=VALID_AUTH).json()
    assert about["models"] == [
        {
            "entityType": "SIGNATURE",
            "name": "stub",
            "version": "1",
            "licence": "MIT",
            "sha256": "0" * 64,
        }
    ]
    assert about["limits"]["maxPixels"] == 40_000_000


def test_about_lists_models_and_evaluation(client: TestClient, with_detector) -> None:
    """The about answer carries the shipped per-class evaluation (3.3)."""
    from src.api.image_regions.registry import read_evaluation

    with_detector(ImageRegionDetector(models=[StubSignatureModel()]))
    about = client.get(URL + "/about", auth=VALID_AUTH).json()
    assert about["evaluation"] == read_evaluation()
    assert about["evaluation"]["iou"] == 0.5
    assert about["evaluation"]["classes"]["SIGNATURE"]["recall"] >= 0.9


def test_the_image_is_not_logged(
    client: TestClient, with_detector, caplog: pytest.LogCaptureFixture
) -> None:
    """The log line has the size and region count, never the base64."""
    with_detector(ImageRegionDetector(models=[StubSignatureModel()]))
    image = _png()
    with caplog.at_level(logging.DEBUG):
        client.post(URL, json={"image": image, "page": 1}, auth=VALID_AUTH)
    assert "regions=1" in caplog.text
    assert image[:40] not in caplog.text


def test_the_default_detector_offers_no_class() -> None:
    """Until a model is registered, nothing is offered."""
    assert detector_module.ImageRegionDetector().classes() == []
