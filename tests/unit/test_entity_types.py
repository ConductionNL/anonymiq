"""GET /api/v1/entity-types lists the entity types the service can report.

It loads no model, so these tests need no spaCy model and no torch.
"""

from fastapi.testclient import TestClient

from src.api.analysis.analyzer import analysis_settings
from src.api.analysis.engine import pattern_entity_types
from src.api.config import settings
from tests.unit.conftest import VALID_AUTH

URL = "/api/v1/entity-types"


def test_refuses_a_caller_without_credentials(client: TestClient) -> None:
    """The route sits behind the same HTTP Basic dependency as the text routes."""
    assert client.get(URL).status_code == 401
    assert client.get(URL, auth=("unit-user", "wrong")).status_code == 401


def test_lists_requestable_and_pattern_types_for_the_default_engine(
    client: TestClient,
) -> None:
    """The default engine answers with both lists and their union."""
    response = client.get(URL, auth=VALID_AUTH)

    assert response.status_code == 200
    body = response.json()
    assert body["nlp_engine"] == analysis_settings.DEFAULT_NLP_ENGINE
    assert body["language"] == analysis_settings.DEFAULT_LANGUAGE
    assert body["requestable_entity_types"] == list(
        settings.SUPPORTED_PII_ENTITIES_TO_ANONYMIZE
    )
    assert body["pattern_entity_types"] == pattern_entity_types()
    assert "BSN" in body["pattern_entity_types"]
    assert "CASE_NO" in body["pattern_entity_types"]


def test_union_keeps_requestable_types_first_without_duplicates(
    client: TestClient,
) -> None:
    """A type both lists carry (EMAIL, IBAN) appears once, in its first place."""
    body = client.get(URL, auth=VALID_AUTH).json()
    types = body["entity_types"]

    assert len(types) == len(set(types))
    assert (
        types[: len(body["requestable_entity_types"])]
        == (body["requestable_entity_types"])
    )
    assert set(types) == set(body["requestable_entity_types"]) | set(
        body["pattern_entity_types"]
    )


def test_names_the_engine_asked_for(client: TestClient) -> None:
    """The flavor is the NLP engine; any known engine is answered."""
    for engine in ("spacy", "transformers", "SPACY"):
        response = client.get(URL, params={"nlp_engine": engine}, auth=VALID_AUTH)
        assert response.status_code == 200
        assert response.json()["nlp_engine"] == engine.lower()


def test_refuses_an_unknown_engine(client: TestClient) -> None:
    """An engine this service does not run is a 400, not a guess."""
    response = client.get(URL, params={"nlp_engine": "gliner"}, auth=VALID_AUTH)

    assert response.status_code == 400
    assert "gliner" in response.json()["detail"]
