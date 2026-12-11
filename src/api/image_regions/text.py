"""Text printed inside a page image: OCR words, pattern findings, regions (REQ-ITE-001).

Tesseract (Apache-2.0) runs as the ``tesseract`` binary on the image held in
memory (piped on stdin, never written to disk) and answers its words with boxes
as TSV. The words are joined in reading order with their character offsets,
anonymiq's own pattern recognizers run over that text, and every finding becomes
one region whose box is the union of the boxes of the words it covers. Each type
is offered only when the corpus evaluation measured it (``registry``).
"""

import io
import shutil
import subprocess
from dataclasses import dataclass
from typing import Callable, Optional

from PIL import Image

from src.api.analysis.analyzer import image_text_types, pattern_findings
from src.api.image_regions.detector import ModelRecord, Region

ENGINE_NAME = "Tesseract OCR"
ENGINE_LICENCE = "Apache-2.0"
LANGUAGES = "nld+eng"
# Tesseract reads small print poorly below about 300 dpi; a page image smaller
# than this on its long side is scaled up before OCR (boxes stay relative).
MIN_LONG_SIDE = 2000
# Two digit groups on one line closer than this share of the word height are one
# number Tesseract split on kerning ("668486" "168" for 668486168).
DIGIT_GAP_FACTOR = 0.6


@dataclass(frozen=True)
class Word:
    """One OCR word: its text and its box in pixels (left, top, right, bottom)."""

    text: str
    left: int
    top: int
    right: int
    bottom: int
    line: tuple[int, int, int, int]


def parse_tsv(tsv: str) -> list[Word]:
    """The words of Tesseract's TSV, in its reading order.

    A word Tesseract is unsure of is kept: for redaction a missed digit leaks,
    while a false finding is only one more box the reviewer can release.
    """
    words: list[Word] = []
    for row in tsv.splitlines()[1:]:
        cells = row.split("\t")
        if len(cells) < 12 or cells[0] != "5":
            continue
        text = cells[11].strip()
        try:
            left, top, width, height = (int(cells[i]) for i in range(6, 10))
            line = (int(cells[1]), int(cells[2]), int(cells[3]), int(cells[4]))
        except ValueError:
            continue
        if not text:
            continue
        words.append(Word(text, left, top, left + width, top + height, line))
    return words


def join_words(words: list[Word]) -> tuple[str, list[tuple[int, int]]]:
    """The text of the words (a space within a line, a newline between lines) and each word's span."""
    parts: list[str] = []
    spans: list[tuple[int, int]] = []
    offset = 0
    previous: Optional[Word] = None
    for word in words:
        if previous is not None:
            separator = _separator(previous, word)
            parts.append(separator)
            offset += len(separator)
        spans.append((offset, offset + len(word.text)))
        parts.append(word.text)
        offset += len(word.text)
        previous = word
    return "".join(parts), spans


def _separator(previous: Word, word: Word) -> str:
    """What goes between two words: a newline between lines, else a space or nothing."""
    if word.line != previous.line:
        return "\n"
    gap = word.left - previous.right
    height = max(word.bottom - word.top, previous.bottom - previous.top, 1)
    if (
        previous.text.isdigit()
        and word.text.isdigit()
        and gap < DIGIT_GAP_FACTOR * height
    ):
        return ""
    return " "


def regions_of(
    words: list[Word],
    size: tuple[int, int],
    find: Callable[[str], list[dict]],
) -> list[Region]:
    """One region per finding, its box the union of the words it touches, relative to ``size``."""
    text, spans = join_words(words)
    width, height = size
    regions: list[Region] = []
    for finding in find(text):
        covered = [
            word
            for word, (start, end) in zip(words, spans)
            if start < finding["end"] and finding["start"] < end
        ]
        if not covered:
            continue
        left = min(word.left for word in covered) / width
        top = min(word.top for word in covered) / height
        right = max(word.right for word in covered) / width
        bottom = max(word.bottom for word in covered) / height
        left, top = max(left, 0.0), max(top, 0.0)
        right, bottom = min(right, 1.0), min(bottom, 1.0)
        if right <= left or bottom <= top:
            continue
        regions.append(
            Region(
                finding["entity_type"],
                left,
                top,
                right - left,
                bottom - top,
                round(min(float(finding["score"]), 1.0), 4),
            )
        )
    return regions


def ocr_words(binary: str, image: Image.Image) -> tuple[list[Word], tuple[int, int]]:
    """Tesseract's words for the image and the size their boxes are in."""
    page = image.convert("RGB")
    long_side = max(page.size)
    if long_side < MIN_LONG_SIDE:
        scale = MIN_LONG_SIDE / long_side
        page = page.resize((round(page.width * scale), round(page.height * scale)))
    buffer = io.BytesIO()
    page.save(buffer, format="PNG")
    answer = subprocess.run(
        [binary, "stdin", "stdout", "-l", LANGUAGES, "--psm", "3", "tsv"],
        input=buffer.getvalue(),
        capture_output=True,
        check=True,
    )
    return parse_tsv(answer.stdout.decode("utf-8", "replace")), page.size


class TextModel:
    """The OCR text leg: one model for every pattern type it reads."""

    entity_type = "TEXT"

    def __init__(self, binary: str, entity_types: tuple[str, ...]) -> None:
        """Keep the binary and the types it may answer."""
        self.binary = binary
        self.entity_types = entity_types

    def detect(self, image: Image.Image) -> list[Region]:
        """The findings printed in the image, of the offered types."""
        words, size = ocr_words(self.binary, image)
        types = list(self.entity_types)
        return regions_of(words, size, lambda text: pattern_findings(text, types))

    def offering(self, entity_types: tuple[str, ...]) -> "TextModel":
        """The same leg answering only the given types."""
        return TextModel(self.binary, entity_types)


def engine_version(binary: str) -> str:
    """The version Tesseract reports, or "unknown"."""
    try:
        answer = subprocess.run(
            [binary, "--version"], capture_output=True, check=True, timeout=10
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    first = (answer.stdout or answer.stderr).decode("utf-8", "replace").splitlines()
    return first[0].replace("tesseract", "").strip() if first else "unknown"


def records(binary: str) -> list[ModelRecord]:
    """What the about route says of the text leg: one record per type."""
    version = engine_version(binary)
    return [
        ModelRecord(entity_type, ENGINE_NAME, version, ENGINE_LICENCE, "")
        for entity_type in image_text_types()
    ]


def load(which: Callable[[str], Optional[str]] = shutil.which) -> Optional[TextModel]:
    """The text leg when the ``tesseract`` binary is on the path, else None."""
    binary = which("tesseract")
    if binary is None:
        return None
    return TextModel(binary, image_text_types())
