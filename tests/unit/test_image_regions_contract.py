"""anonymiq answers what OpenRegister's image seam reads (task 3.2).

The fixture is recorded from OpenRegister's AnonymiqImageRegionsContractTest;
every key OpenRegister reads must be present with its type, and the values
must pass the checks OpenRegister's ImageRegion::fromDetector applies.
"""

import base64
import io
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from src.api.image_regions import detector as detector_module
from src.api.image_regions.detector import ImageRegionDetector, Region
from tests.unit.conftest import VALID_AUTH

CONTRACT = json.loads(
    (
        Path(__file__).parents[1]
        / "fixtures"
        / "image-regions"
        / "openregister-contract.json"
    ).read_text()
)


class _Face:
    entity_type = "FACE"

    def detect(self, image: Image.Image) -> list[Region]:
        return [Region("FACE", 0.1, 0.1, 0.1, 0.1, 0.8)]


@pytest.fixture
def answer(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> dict:
    """anonymiq's answer to the recorded request, with a stub FACE model."""
    monkeypatch.setattr(
        detector_module, "_detector", ImageRegionDetector(models=[_Face()])
    )
    buffer = io.BytesIO()
    Image.new("RGB", (64, 64), "white").save(buffer, format="PNG")
    request = dict(
        CONTRACT["request"], image=base64.b64encode(buffer.getvalue()).decode()
    )
    assert list(request) == CONTRACT["requestKeys"]
    response = client.request(
        CONTRACT["method"], CONTRACT["route"], json=request, auth=VALID_AUTH
    )
    assert response.status_code == 200
    return response.json()


def test_the_answer_matches_openregisters_contract(answer: dict) -> None:
    """Every key OpenRegister reads is there, with OpenRegister's types and ranges."""
    for key in CONTRACT["responseKeys"]:
        assert key in answer
    for key in CONTRACT["detectorKeys"]:
        assert isinstance(answer["detector"][key], str)
    assert isinstance(answer["regions"], list) and answer["regions"]
    for region in answer["regions"]:
        for key in CONTRACT["regionKeys"]:
            assert key in region
        assert region["page"] is None or (
            isinstance(region["page"], int) and region["page"] >= 1
        )
        assert isinstance(region["entityType"], str) and region["entityType"].strip()
        assert (
            isinstance(region["confidence"], (int, float))
            and 0 <= region["confidence"] <= 1
        )
        box = region["box"]
        assert list(box) == CONTRACT["boxKeys"]
        assert all(isinstance(box[k], (int, float)) and 0 <= box[k] <= 1 for k in box)
        assert box["x"] + box["w"] <= 1.000001 and box["y"] + box["h"] <= 1.000001


def test_the_recorded_region_reads_back_identically(answer: dict) -> None:
    """The stub's region comes back exactly as OpenRegister's recorded response holds it."""
    assert answer["regions"] == CONTRACT["response"]["regions"]
