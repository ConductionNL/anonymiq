"""POST /api/v1/image/regions and its about route (REQ-IOD-001, -003, -004).

The answer has the shape OpenRegister's image seam reads
(openregister ``AnonymiqRegionDetector``). An image is decoded in memory and
never stored or logged; the log line carries the size and the region count.
"""

import base64
import binascii
import logging
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, field_validator

from src.api.auth import get_user
from src.api.image_regions.detector import (
    DETECTOR_NAME,
    DETECTOR_VERSION,
    KNOWN_CLASSES,
    MAX_BODY_BYTES,
    MAX_PIXELS,
    DetectionUnavailable,
    ImageRejected,
    decode_image,
    image_region_detector,
)
from src.api.image_regions.registry import read_evaluation

logger = logging.getLogger(__name__)

# Behind the same HTTP Basic dependency as the text and document routes.
image_regions_router = APIRouter(
    prefix="/image/regions",
    tags=["image-regions"],
    dependencies=[Depends(get_user)],
)


class ImageRegionsRequest(BaseModel):
    """One page image, base64, and its page number (null for a lone image)."""

    image: str
    page: Optional[int] = None

    @field_validator("page")
    def validate_page(cls, value: Optional[int]) -> Optional[int]:
        """A page is a whole number from 1, or null."""
        if value is not None and value < 1:
            raise ValueError("page must be null or a whole number from 1")
        return value


def _image_bytes(encoded: str) -> bytes:
    """Decode the base64 image, refusing what is not base64 or too large."""
    # base64 is 4/3 of the bytes; refuse before decoding a body that is too big.
    if len(encoded) > (MAX_BODY_BYTES * 4) // 3 + 4:
        raise ImageRejected(413, "The image is larger than 25 MB.")
    try:
        return base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ImageRejected(422, "The image is not valid base64.") from error


@image_regions_router.post("")
def image_regions(body: ImageRegionsRequest, request: Request) -> dict:
    """Answer the objects found in one page image, as regions.

    Raises:
        HTTPException: 413 too large, 422 undecodable, 503 no class offered or
            a model timed out; never an empty 200 for an image not looked at.
    """
    request_id = request.headers.get("x-request-id") or uuid.uuid4().hex
    detector = image_region_detector()
    try:
        image = decode_image(_image_bytes(body.image))
    except ImageRejected as rejected:
        logger.info("image-regions %s refused: %s", request_id, rejected.status)
        raise HTTPException(status_code=rejected.status, detail=rejected.reason)
    try:
        width, height = image.size
        found = detector.detect(image)
    except DetectionUnavailable as error:
        logger.warning("image-regions %s unavailable: %s", request_id, error)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(error)
        )
    finally:
        image.close()
    logger.info(
        "image-regions %s %dx%d regions=%d", request_id, width, height, len(found)
    )
    return {
        "regions": [
            {
                "page": body.page,
                "box": {"x": r.x, "y": r.y, "w": r.w, "h": r.h},
                "entityType": r.entity_type,
                "confidence": r.confidence,
            }
            for r in found
        ],
        "detector": {
            "name": DETECTOR_NAME,
            "version": DETECTOR_VERSION,
            "classes": detector.classes(),
        },
    }


@image_regions_router.get("/about")
def image_regions_about() -> dict:
    """Say what the detector is built from and which classes it offers."""
    detector = image_region_detector()
    return {
        "name": DETECTOR_NAME,
        "version": DETECTOR_VERSION,
        "classes": detector.classes(),
        "knownClasses": list(KNOWN_CLASSES),
        "models": [
            {
                "entityType": record.entity_type,
                "name": record.name,
                "version": record.version,
                "licence": record.licence,
                "sha256": record.sha256,
            }
            for record in detector.records
        ],
        "limits": {"maxPixels": MAX_PIXELS, "maxBodyBytes": MAX_BODY_BYTES},
        "timeoutSeconds": detector.timeout_seconds,
        "evaluation": read_evaluation(),
    }
