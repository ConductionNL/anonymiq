"""Generate the synthetic image-region corpus (object-detection-in-page-images 2.1).

Deterministic (fixed seeds): letters with a drawn signature, number plates on a
drawn car, and blank or text-only pages as negatives. No real personal data:
the text is placeholder lines, the signatures are random pen strokes, the
plates carry made-up registrations. Run from the repository root:

    uv run python scripts/make_image_region_corpus.py

It rewrites tests/fixtures/image-regions/corpus/ and labels.json.
"""

import json
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path("tests/fixtures/image-regions")
CORPUS_VERSION = "1"
PAGE = (850, 1100)


def _text_lines(
    draw: ImageDraw.ImageDraw, rng: random.Random, top: int, bottom: int
) -> None:
    """Grey bars standing in for lines of typed text."""
    y = top
    while y < bottom:
        width = rng.randint(380, 700)
        draw.rectangle([80, y, 80 + width, y + 9], fill=(70, 70, 70))
        y += rng.randint(22, 30)


def _signature(
    draw: ImageDraw.ImageDraw, rng: random.Random, box: tuple[int, int, int, int]
) -> None:
    """Random connected pen strokes inside the box."""
    x0, y0, x1, y1 = box
    for _ in range(rng.randint(2, 3)):
        points = []
        x = rng.uniform(x0 + 5, x0 + (x1 - x0) * 0.3)
        phase = rng.uniform(0, math.pi)
        while x < x1 - 5:
            mid = (y0 + y1) / 2
            amp = (y1 - y0) * rng.uniform(0.2, 0.45)
            points.append((x, mid + amp * math.sin(phase + x / rng.uniform(6, 14))))
            x += rng.uniform(2, 5)
        draw.line(points, fill=(20, 30, 120), width=rng.randint(2, 3), joint="curve")


def signed_letter(seed: int, page: int) -> tuple[Image.Image, list[dict]]:
    """A letter page with one signature in the lower half."""
    rng = random.Random(seed)
    image = Image.new("RGB", PAGE, "white")
    draw = ImageDraw.Draw(image)
    _text_lines(draw, rng, 120, 640)
    x0 = rng.randint(80, 420)
    y0 = rng.randint(700, 880)
    box = (x0, y0, x0 + rng.randint(220, 320), y0 + rng.randint(70, 110))
    _signature(draw, rng, box)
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
    for n in range(1, 6):
        items[f"signed-letter-{n:02d}.png"] = signed_letter(100 + n, 1)
    for n in range(1, 6):
        items[f"plate-{n:02d}.png"] = plate(200 + n)
    for n in range(1, 4):
        items[f"text-only-{n:02d}.png"] = negative(300 + n)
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
