"""The image-region detector: which classes are offered, and running them.

A class is offered only when its model loaded and met the recall floor
(REQ-IOD-002, see ``registry``). With no class offered the route refuses to
answer "no regions": an absent class must never read as a clean page.
"""

import io
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from typing import Optional, Protocol

from PIL import Image, UnidentifiedImageError

DETECTOR_NAME = "anonymiq-image-regions"
DETECTOR_VERSION = "0.1.0"
# The classes this detector can offer once their models are loaded.
KNOWN_CLASSES = ("SIGNATURE", "FACE", "LICENSE_PLATE")
MAX_PIXELS = 40_000_000
MAX_BODY_BYTES = 25 * 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 30.0
ACCEPTED_FORMATS = ("PNG", "JPEG", "TIFF", "WEBP")


class ImageRejected(Exception):
    """The image cannot be read; ``status`` is the HTTP status to answer."""

    def __init__(self, status: int, reason: str) -> None:
        """Keep the status and the reason."""
        super().__init__(reason)
        self.status = status
        self.reason = reason


class DetectionUnavailable(Exception):
    """No answer can be given: no class is offered, or a model timed out."""


@dataclass(frozen=True)
class Region:
    """One object found, its box relative to the image (0 to 1)."""

    entity_type: str
    x: float
    y: float
    w: float
    h: float
    confidence: float


class ClassModel(Protocol):
    """A loaded model for one class."""

    entity_type: str

    def detect(self, image: Image.Image) -> list[Region]:
        """Return the objects of this class found in the image."""
        ...


@dataclass
class ModelRecord:
    """What the about route says of one model."""

    entity_type: str
    name: str
    version: str
    licence: str
    sha256: str


@dataclass
class ImageRegionDetector:
    """The loaded class models, and how long one image may take."""

    models: list[ClassModel] = field(default_factory=list)
    records: list[ModelRecord] = field(default_factory=list)
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS

    def classes(self) -> list[str]:
        """The classes offered: those with a loaded model, in a fixed order."""
        loaded = {model.entity_type for model in self.models}
        offered = [name for name in KNOWN_CLASSES if name in loaded]
        # A multi-class model (the OCR text leg) offers each of its entity_types.
        for model in self.models:
            for name in getattr(model, "entity_types", ()):
                if name not in offered:
                    offered.append(name)
        return offered

    def detect(self, image: Image.Image) -> list[Region]:
        """Run every loaded model on the image, within the timeout.

        Raises:
            DetectionUnavailable: no class is offered, or a model timed out.
        """
        if not self.models:
            raise DetectionUnavailable("No image-region class is available.")
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(self._run_all, image)
            try:
                return future.result(timeout=self.timeout_seconds)
            except FutureTimeout as error:
                raise DetectionUnavailable(
                    "Image-region detection timed out."
                ) from error

    def _run_all(self, image: Image.Image) -> list[Region]:
        """Run the models one after another."""
        regions: list[Region] = []
        for model in self.models:
            regions.extend(model.detect(image))
        return regions


def decode_image(data: bytes) -> Image.Image:
    """Decode a page image in memory, refusing what cannot be a page.

    Raises:
        ImageRejected: 413 when too large, 422 when it is not a readable image.
    """
    if len(data) > MAX_BODY_BYTES:
        raise ImageRejected(413, "The image is larger than 25 MB.")
    try:
        with Image.open(io.BytesIO(data)) as probe:
            image_format = probe.format
            width, height = probe.size
    except Image.DecompressionBombError as error:
        raise ImageRejected(413, "The image is larger than 40 megapixels.") from error
    except (UnidentifiedImageError, OSError, ValueError) as error:
        raise ImageRejected(422, "The image cannot be decoded.") from error
    if image_format not in ACCEPTED_FORMATS:
        raise ImageRejected(422, f"Unsupported image format: {image_format}.")
    if width * height > MAX_PIXELS:
        raise ImageRejected(413, "The image is larger than 40 megapixels.")
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except (OSError, ValueError) as error:
        raise ImageRejected(422, "The image cannot be decoded.") from error
    return image


_detector: Optional[ImageRegionDetector] = None


def image_region_detector() -> ImageRegionDetector:
    """The process-wide detector, built once from the models on disk."""
    global _detector
    if _detector is None:
        # Imported here: the registry imports the class models, which import this.
        from src.api.image_regions.registry import detector_from_environment

        _detector = detector_from_environment()
    return _detector
