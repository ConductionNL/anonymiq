"""The OCR text leg of the image-region detector (text-entities-in-page-images)."""

import shutil
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from src.api.image_regions import registry, text
from src.api.image_regions.detector import ImageRegionDetector

FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def _word(value: str, left: int, top: int, line: int = 1) -> text.Word:
    return text.Word(value, left, top, left + 10 * len(value), top + 20, (1, 1, 1, line))


def test_a_value_split_over_words_keeps_one_box() -> None:
    """A BSN read as three words gives one region spanning them."""
    words = [
        _word("BSN:", 10, 100),
        _word("123", 60, 100),
        _word("456", 100, 102),
        _word("782", 140, 98),
        _word("Groet", 10, 200, line=2),
    ]
    regions = text.regions_of(
        words, (1000, 500), lambda t: text.pattern_findings(t, ["BSN"])
    )
    assert [r.entity_type for r in regions] == ["BSN"]
    region = regions[0]
    assert region.x == pytest.approx(0.06)
    assert region.y == pytest.approx(98 / 500)
    assert region.x + region.w == pytest.approx(170 / 1000)
    assert region.y + region.h == pytest.approx(122 / 500)


def test_words_on_two_lines_are_not_joined_into_one_value() -> None:
    """Digits split over two lines are no BSN: lines are separated by a newline."""
    words = [_word("123", 10, 10), _word("456", 60, 10), _word("782", 10, 60, line=2)]
    assert (
        text.regions_of(words, (500, 500), lambda t: text.pattern_findings(t, ["BSN"]))
        == []
    )


def test_tsv_word_rows_are_read_and_unsure_words_kept() -> None:
    """Word rows (level 5) become words, also those Tesseract is unsure of."""
    tsv = "\n".join(
        [
            "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext",
            "4\t1\t1\t1\t1\t0\t5\t5\t100\t20\t-1\t",
            "5\t1\t1\t1\t1\t1\t5\t5\t40\t20\t96.1\tBSN",
            "5\t1\t1\t1\t1\t2\t50\t5\t40\t20\t12.0\t~~",
        ]
    )
    words = text.parse_tsv(tsv)
    assert [(w.text, w.left, w.right, w.bottom) for w in words] == [
        ("BSN", 5, 45, 25),
        ("~~", 50, 90, 25),
    ]


def test_a_number_split_on_kerning_is_read_as_one() -> None:
    """Digit groups closer than half a glyph join; a wide gap stays a space."""
    close = [_word("668486", 10, 10), _word("168", 75, 10)]
    assert text.join_words(close)[0] == "668486168"
    apart = [_word("668486", 10, 10), _word("168", 100, 10)]
    assert text.join_words(apart)[0] == "668486 168"
    words = [_word("Nr", 10, 10), _word("12", 35, 10)]
    assert text.join_words(words)[0] == "Nr 12"


def test_no_tesseract_loads_nothing() -> None:
    """Without the binary the text leg is not loaded."""
    assert text.load(lambda name: None) is None


def test_a_text_class_is_offered_only_when_measured(tmp_path: Path) -> None:
    """A text type is offered on its own evaluation entry, like an object class."""
    model = text.TextModel("/bin/tesseract", ("BSN", "EMAIL"))
    evaluation = {"classes": {"BSN": {"recall": 1.0}, "EMAIL": {"recall": 0.5}}}
    detector = registry.build_detector(
        tmp_path, evaluation, 0.9, loaders={}, text_loader=lambda: model
    )
    assert detector.classes() == ["BSN"]
    none_measured = registry.build_detector(
        tmp_path, {}, 0.9, loaders={}, text_loader=lambda: model
    )
    assert none_measured.classes() == []
    assert {r.entity_type for r in none_measured.records} >= {"BSN", "EMAIL"}


@pytest.mark.needs_tesseract
@pytest.mark.skipif(shutil.which("tesseract") is None, reason="no tesseract binary")
@pytest.mark.skipif(not FONT.is_file(), reason="no DejaVu font")
def test_a_bsn_printed_in_a_photo_is_found() -> None:
    """The real OCR reads a printed BSN in an image and boxes it."""
    image = Image.new("RGB", (1200, 500), (236, 232, 220))
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(FONT), 36)
    draw.text((60, 120), "Burgerservicenummer:", fill=(20, 20, 20), font=font)
    draw.text((60, 200), "123456782", fill=(20, 20, 20), font=font)
    box = draw.textbbox((60, 200), "123456782", font=font)
    model = text.load()
    assert model is not None
    detector = ImageRegionDetector(models=[model])
    found = [r for r in detector.detect(image) if r.entity_type == "BSN"]
    assert len(found) == 1
    region = found[0]
    label = (box[0] / 1200, box[1] / 500, box[2] / 1200, box[3] / 500)
    got = (region.x, region.y, region.x + region.w, region.y + region.h)
    inter_w = max(0.0, min(label[2], got[2]) - max(label[0], got[0]))
    inter_h = max(0.0, min(label[3], got[3]) - max(label[1], got[1]))
    inter = inter_w * inter_h
    union = (
        (label[2] - label[0]) * (label[3] - label[1])
        + (got[2] - got[0]) * (got[3] - got[1])
        - inter
    )
    assert inter / union >= 0.5
