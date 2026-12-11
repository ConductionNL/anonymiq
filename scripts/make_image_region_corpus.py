"""Generate the synthetic image-region corpus (object-detection-in-page-images 2.1).

Deterministic (fixed seeds): letters with a drawn signature, number plates on a
drawn car, photographed text pages with printed fictitious values (BSN, e-mail,
phone, IBAN: text-entities-in-page-images), and blank or text-only pages as
negatives. No real personal data:
the text is placeholder Dutch filler sentences, the signatures are generated
cursive loops (trochoids with a slant, a capital loop and an underline
flourish, not anyone's hand), the plates carry made-up registrations. Run from the repository root:

    uv run python scripts/make_image_region_corpus.py

It rewrites tests/fixtures/image-regions/corpus/ and labels.json.
"""

import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = Path("tests/fixtures/image-regions")
CORPUS_VERSION = "3"
SIGNED_LETTERS = 20
FILLER = (
    "Hierbij ontvangt u het besluit op uw verzoek van vorige maand.",
    "Wij hebben uw aanvraag zorgvuldig beoordeeld en besproken.",
    "Tegen dit besluit kunt u binnen zes weken bezwaar maken.",
    "Voor vragen kunt u contact opnemen met het klantcontactcentrum.",
    "De stukken liggen ter inzage op het gemeentehuis.",
    "Wij vertrouwen erop u hiermee voldoende te hebben ingelicht.",
)
PAGE = (850, 1100)


def _text_lines(
    draw: ImageDraw.ImageDraw, rng: random.Random, top: int, bottom: int
) -> None:
    """Lines of typed placeholder text (filler sentences, no personal data)."""
    font = ImageFont.load_default(size=15)
    y = top
    while y < bottom:
        draw.text((80, y), rng.choice(FILLER), fill=(30, 30, 30), font=font)
        y += rng.randint(22, 30)


def _signature(
    draw: ImageDraw.ImageDraw, rng: random.Random, origin: tuple[int, int], width: int
) -> tuple[int, int, int, int]:
    """Draw a generated cursive signature; return the bounding box of its ink.

    A capital loop, then a run of slanted trochoid loops (cursive letters), then
    an underline flourish. Shapes come from the seed only.
    """
    x0, y0 = origin
    base = y0 + 60
    slant = rng.uniform(0.15, 0.45)
    ink = (rng.randint(10, 40), rng.randint(20, 50), rng.randint(90, 150))
    pen = rng.randint(2, 3)
    points: list[tuple[float, float]] = []
    big = rng.uniform(28, 42)
    for step in range(40):
        a = step / 39 * 2 * math.pi
        points.append((x0 + 18 + 14 * math.sin(a), base - big + big * math.cos(a)))
    x = x0 + 30.0
    end = x0 + width * rng.uniform(0.7, 0.95)
    t = 0.0
    while x < end:
        radius = rng.uniform(5, 15)
        height = radius * rng.choice((0.8, 1.0, 1.3, 2.0, 3.0))
        wobble = rng.uniform(-5, 5)
        for _ in range(10):
            t += math.pi / 5
            px = x + radius * rng.uniform(0.5, 1.1) * math.sin(t)
            py = base + wobble - height * (1 - math.cos(t)) / 2
            points.append((px + (base - py) * slant, py))
            x += radius * rng.uniform(0.08, 0.3)
    draw.line(points, fill=ink, width=pen, joint="curve")
    flourish = [
        (x0 + 10 + i * (end - x0) / 30, base + 12 + 6 * math.sin(i / 30 * math.pi))
        for i in range(31)
    ]
    if rng.random() < 0.7:
        draw.line(flourish, fill=ink, width=pen, joint="curve")
        points += flourish
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return (
        int(min(xs)) - pen,
        int(min(ys)) - pen,
        int(math.ceil(max(xs))) + pen,
        int(math.ceil(max(ys))) + pen,
    )


def signed_letter(seed: int, page: int) -> tuple[Image.Image, list[dict]]:
    """A letter page with one signature in the lower half."""
    rng = random.Random(seed)
    image = Image.new("RGB", PAGE, "white")
    draw = ImageDraw.Draw(image)
    _text_lines(draw, rng, 120, 640)
    draw.text(
        (80, 680), "Met vriendelijke groet,", fill=(30, 30, 30),
        font=ImageFont.load_default(size=15),
    )
    origin = (rng.randint(80, 420), rng.randint(700, 860))
    box = _signature(draw, rng, origin, rng.randint(200, 320))
    _text_lines(draw, rng, box[3] + 20, box[3] + 50)
    return image, [_label("SIGNATURE", box, PAGE, page)]


def plate(seed: int) -> tuple[Image.Image, list[dict]]:
    """A drawn car rear with a yellow Dutch-style plate and a made-up registration."""
    rng = random.Random(seed)
    size = (960, 640)
    image = Image.new("RGB", size, (150, 160, 170))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        [160, 180, 800, 560], radius=60, fill=(rng.randint(30, 200), 40, 60)
    )
    w, h = rng.randint(220, 300), rng.randint(50, 66)
    x0, y0 = (size[0] - w) // 2 + rng.randint(-40, 40), rng.randint(400, 460)
    box = (x0, y0, x0 + w, y0 + h)
    draw.rectangle(box, fill=(245, 200, 30), outline=(0, 0, 0), width=3)
    draw.rectangle([x0, y0, x0 + 18, y0 + h], fill=(20, 50, 160))
    letters = "BDFGHJKLNPRSTVXZ"
    text = f"{rng.choice(letters)}{rng.choice(letters)}-{rng.randint(100, 999)}-{rng.choice(letters)}"
    font = ImageFont.load_default(size=int(h * 0.7))
    draw.text((x0 + 26, y0 + h // 2), text, fill=(0, 0, 0), font=font, anchor="lm")
    return image, [_label("LICENSE_PLATE", box, size, None)]


def negative(seed: int) -> tuple[Image.Image, list[dict]]:
    """A page with typed text only: nothing to find."""
    rng = random.Random(seed)
    image = Image.new("RGB", PAGE, "white")
    _text_lines(ImageDraw.Draw(image), rng, 120, 1000)
    return image, []


TEXT_PHOTOS = 12
LABEL_LINES = {
    "BSN": "Burgerservicenummer: {}",
    "EMAIL": "E-mail: {}",
    "PHONE_NUMBER": "Telefoon: {}",
    "IBAN": "Rekeningnummer: {}",
}


def fictitious_bsn(rng: random.Random) -> str:
    """Nine digits that pass the eleven test; drawn at random, no one's number."""
    while True:
        digits = [rng.randint(1, 9)] + [rng.randint(0, 9) for _ in range(7)]
        total = sum((9 - i) * d for i, d in enumerate(digits))
        last = total % 11
        if last <= 9:
            return "".join(map(str, digits + [last]))


def fictitious_iban(rng: random.Random) -> str:
    """A Dutch IBAN with valid check digits on a random account number."""
    bank = rng.choice(("ABNA", "INGB", "RABO", "TRIO"))
    account = f"{rng.randint(0, 9_999_999_999):010d}"
    digits = "".join(str(int(c, 36)) for c in bank + account + "NL00")
    return f"NL{98 - int(digits) % 97:02d}{bank}{account}"


def fictitious_value(entity_type: str, rng: random.Random) -> str:
    """A made-up value of the type."""
    if entity_type == "BSN":
        return fictitious_bsn(rng)
    if entity_type == "EMAIL":
        name = rng.choice(("j.devries", "s.bakker", "info", "a.jansen", "m.smit"))
        return f"{name}{rng.randint(1, 99)}@voorbeeld.nl"
    if entity_type == "PHONE_NUMBER":
        return f"06-{rng.randint(10_000_000, 99_999_999)}"
    return fictitious_iban(rng)


def text_photo(seed: int) -> tuple[Image.Image, list[dict]]:
    """A photographed form: tinted, noisy, slightly rotated and soft, with two printed values."""
    rng = random.Random(seed)
    size = (1200, 800)
    tint = (rng.randint(215, 240), rng.randint(208, 232), rng.randint(190, 220))
    image = Image.new("RGB", size, tint)
    draw = ImageDraw.Draw(image)
    for _ in range(4000):
        x, y = rng.randrange(size[0]), rng.randrange(size[1])
        shade = rng.randint(-25, 10)
        draw.point((x, y), fill=tuple(max(0, min(255, c + shade)) for c in tint))
    font = ImageFont.load_default(size=rng.randint(30, 38))
    types = rng.sample(list(LABEL_LINES), 2)
    masks = []
    y = rng.randint(90, 160)
    draw.text((70, y), rng.choice(FILLER), fill=(35, 35, 35), font=font)
    for entity_type in types:
        y += rng.randint(110, 150)
        value = fictitious_value(entity_type, rng)
        prefix = LABEL_LINES[entity_type].format("")
        draw.text((70, y), prefix + value, fill=(25, 25, 30), font=font)
        mask = Image.new("L", size, 0)
        start = 70 + draw.textlength(prefix, font=font)
        ImageDraw.Draw(mask).text((start, y), value, fill=255, font=font)
        masks.append((entity_type, mask))
    angle = rng.uniform(-2.0, 2.0)
    image = image.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=tint)
    image = image.filter(ImageFilter.GaussianBlur(0.6))
    labels = []
    for entity_type, mask in masks:
        box = mask.rotate(angle, resample=Image.Resampling.BICUBIC).getbbox()
        if box is not None:
            labels.append(_label(entity_type, box, size, None))
    return image, labels


def _label(
    entity_type: str,
    box: tuple[int, int, int, int],
    size: tuple[int, int],
    page: int | None,
) -> dict:
    """A label with the box relative to the image."""
    w, h = size
    return {
        "entityType": entity_type,
        "page": page,
        "box": {
            "x": round(box[0] / w, 5),
            "y": round(box[1] / h, 5),
            "w": round((box[2] - box[0]) / w, 5),
            "h": round((box[3] - box[1]) / h, 5),
        },
    }


def main() -> None:
    """Write the images and labels.json."""
    corpus = OUT / "corpus"
    corpus.mkdir(parents=True, exist_ok=True)
    items: dict[str, tuple[Image.Image, list[dict]]] = {}
    items["signed-letter-p2.png"] = signed_letter(2, 2)
    for n in range(1, SIGNED_LETTERS + 1):
        items[f"signed-letter-{n:02d}.png"] = signed_letter(100 + n, 1)
    for n in range(1, 6):
        items[f"plate-{n:02d}.png"] = plate(200 + n)
    for n in range(1, 4):
        items[f"text-only-{n:02d}.png"] = negative(300 + n)
    for n in range(1, TEXT_PHOTOS + 1):
        items[f"text-photo-{n:02d}.png"] = text_photo(400 + n)
    labels = {}
    for name, (image, image_labels) in items.items():
        image.convert("L" if name.startswith(("signed", "text")) else "RGB").save(
            corpus / name, optimize=True
        )
        labels[name] = {"size": list(image.size), "labels": image_labels}
    (OUT / "labels.json").write_text(
        json.dumps({"corpusVersion": CORPUS_VERSION, "images": labels}, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
