import logging
import time
from dataclasses import dataclass
from typing import Optional, Protocol, Union

from fastapi import APIRouter, Depends, HTTPException, Query, status

from src.api.analysis.analyzer import analysis_settings, text_analyzer
from src.api.auth import get_user
from src.api.config import settings
from src.api.dtos import (
    AnalyzeTextRequest,
    AnalyzeTextResponse,
    AnonymizeTextRequest,
    AnonymizeTextResponse,
    EntityTypesResponse,
    PIIEntity,
)

logger = logging.getLogger(__name__)
# The text routes take raw text that still carries personal data, the same
# exposure as the document routes, so they sit behind the same HTTP Basic
# dependency. It is on the router, so a text route added later is protected
# without remembering to.
text_analysis_router = APIRouter(
    tags=["text-analysis"],
    dependencies=[Depends(get_user)],
)


def create_pii_entities_from_results(results: list[dict]) -> list[PIIEntity]:
    """Convert text analyzer results to PIIEntity DTOs."""
    return [
        PIIEntity(
            entity_type=result["entity_type"],
            text=result["text"],
            start=result["start"],
            end=result["end"],
            score=_score(result),
        )
        for result in results
    ]


def _score(result: dict) -> Optional[Union[float, str]]:
    """Return the result's score, or None when it is missing or blank.

    Some models return an empty string, others a float.
    """
    score = result.get("score")
    if score is None or (isinstance(score, str) and score.strip() == ""):
        return None
    return score  # type: ignore[no-any-return]


class _TextAnalyzer(Protocol):
    """The text analyzer methods the text routes call."""

    def analyze_text(self, text: str, entities: list, language: str) -> list:
        """Return the entities found, as dicts with type, text, span and score."""

    def anonymize_text(self, text: str, entities: list, language: str) -> str:
        """Return the text with every entity found replaced by ``<TYPE>``."""


@dataclass(frozen=True)
class _Anonymized:
    """The entities found in a text and the text with them replaced."""

    entities_found: list[PIIEntity]
    anonymized_text: str


@dataclass(frozen=True)
class _Analysis:
    """The analyzer for one request, with its engine, entity types and start time."""

    nlp_engine: str
    analyzer: _TextAnalyzer
    entities: list[str]
    start_time: float

    @classmethod
    def of(cls, request: AnalyzeTextRequest | AnonymizeTextRequest) -> "_Analysis":
        """Build the analyzer the request asks for, or the default one."""
        start_time = time.perf_counter()
        nlp_engine = request.nlp_engine or analysis_settings.DEFAULT_NLP_ENGINE
        return cls(
            nlp_engine=nlp_engine,
            analyzer=text_analyzer(nlp_engine),
            entities=request.entities or analysis_settings.DEFAULT_ENTITIES,
            start_time=start_time,
        )

    def entities_in(
        self, request: AnalyzeTextRequest | AnonymizeTextRequest
    ) -> list[PIIEntity]:
        """Analyze the request's text and return the entities found."""
        results = self.analyzer.analyze_text(
            text=request.text, entities=self.entities, language=request.language
        )
        return create_pii_entities_from_results(results)

    def anonymize(self, request: AnonymizeTextRequest) -> _Anonymized:
        """Find the entities in the request's text and replace them."""
        return _Anonymized(
            entities_found=self.entities_in(request),
            anonymized_text=self.analyzer.anonymize_text(
                text=request.text, entities=self.entities, language=request.language
            ),
        )

    def elapsed_ms(self) -> int:
        """Return the milliseconds since the request started."""
        return int((time.perf_counter() - self.start_time) * 1000)

    def analyze_response(
        self, request: AnalyzeTextRequest, pii_entities: list[PIIEntity]
    ) -> AnalyzeTextResponse:
        """Log the analysis and describe it in the response."""
        processing_time_ms = self.elapsed_ms()
        logger.info(
            f"Text analysis completed: {len(pii_entities)} entities found "
            f"in {processing_time_ms}ms using {self.nlp_engine} engine"
        )
        return AnalyzeTextResponse(
            pii_entities=pii_entities,
            text_length=len(request.text),
            processing_time_ms=processing_time_ms,
            nlp_engine_used=self.nlp_engine,
        )

    def anonymize_response(
        self, request: AnonymizeTextRequest, result: _Anonymized
    ) -> AnonymizeTextResponse:
        """Log the anonymization and describe it in the response."""
        processing_time_ms = self.elapsed_ms()
        logger.info(
            f"Text anonymization completed: {len(result.entities_found)} entities anonymized "
            f"in {processing_time_ms}ms using {self.nlp_engine} engine and {request.anonymization_strategy} strategy"
        )
        return AnonymizeTextResponse(
            original_text=request.text,
            anonymized_text=result.anonymized_text,
            entities_found=result.entities_found,
            text_length=len(request.text),
            processing_time_ms=processing_time_ms,
            nlp_engine_used=self.nlp_engine,
            anonymization_strategy=request.anonymization_strategy,
        )


def _failure(action: str, error: Exception) -> HTTPException:
    """Log a failed request and return the 500 to raise for it."""
    logger.error(f"{action} failed: {str(error)}", exc_info=True)
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail=f"{action} failed: {str(error)}",
    )


@text_analysis_router.post("/analyze")
async def analyze_text(
    request: AnalyzeTextRequest,
) -> AnalyzeTextResponse:
    """Analyze text for PII entities using the specified NLP engine.

    This endpoint accepts a text string and returns detected PII entities
    with their positions, types, and confidence scores (when available).

    Args:
        request: AnalyzeTextRequest containing text and analysis parameters

    Returns:
        AnalyzeTextResponse with detected PII entities and metadata

    Raises:
        HTTPException: On analysis failure or invalid parameters
    """
    try:
        analysis = _Analysis.of(request)
        pii_entities = analysis.entities_in(request)
    except Exception as e:
        raise _failure("Text analysis", e)
    return analysis.analyze_response(request, pii_entities)


@text_analysis_router.post("/anonymize")
async def anonymize_text(
    request: AnonymizeTextRequest,
) -> AnonymizeTextResponse:
    """Anonymize PII entities in text using the specified strategy.

    This endpoint accepts a text string and returns the anonymized version
    along with details about the entities that were found and anonymized.

    Args:
        request: AnonymizeTextRequest containing text and anonymization parameters

    Returns:
        AnonymizeTextResponse with original text, anonymized text, and entities found

    Raises:
        HTTPException: On anonymization failure or invalid parameters
    """
    try:
        analysis = _Analysis.of(request)
        result = analysis.anonymize(request)
    except Exception as e:
        raise _failure("Text anonymization", e)
    return analysis.anonymize_response(request, result)


# The NLP engines an analysis can run on; the `nlp_engine` a request names.
NLP_ENGINES = ("spacy", "transformers")


@text_analysis_router.get("/entity-types")
async def entity_types(
    nlp_engine: Optional[str] = Query(default=None),
) -> EntityTypesResponse:
    """List the entity types this service can report, for the given NLP engine.

    Read-only and loads no model. ``requestable_entity_types`` are the values
    the ``entities`` filter of /analyze and /anonymize accepts;
    ``pattern_entity_types`` come from the pattern recognizers, which run on
    every analysis whatever the engine. ``entity_types`` is both, without
    duplicates, requestable types first. A caller (OpenRegister, for an app
    that maps entity types to something) uses it instead of a list of its own.

    Args:
        nlp_engine: The engine to list for; the service default when omitted.

    Returns:
        EntityTypesResponse with the engine, language and the type lists.

    Raises:
        HTTPException: 400 when the engine is not one this service runs.
    """
    engine = (nlp_engine or analysis_settings.DEFAULT_NLP_ENGINE).lower()
    if engine not in NLP_ENGINES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown nlp_engine: {engine}. Supported: {', '.join(NLP_ENGINES)}",
        )
    # Imported here: the engine module pulls in presidio, which the other
    # text routes only load when they analyze.
    from src.api.analysis.engine import pattern_entity_types

    requestable = list(settings.SUPPORTED_PII_ENTITIES_TO_ANONYMIZE)
    patterns = pattern_entity_types()
    return EntityTypesResponse(
        nlp_engine=engine,
        language=analysis_settings.DEFAULT_LANGUAGE,
        entity_types=list(dict.fromkeys(requestable + patterns)),
        requestable_entity_types=requestable,
        pattern_entity_types=patterns,
    )
