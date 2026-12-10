# Image-region evaluation corpus

Corpus version 2 (10 Dec 2026). Synthetic only: no real person, signature,
face or registration appears in it.

- `corpus/signed-letter-*.png` (20, plus `signed-letter-p2.png`): a letter page
  with typed Dutch filler sentences, "Met vriendelijke groet," and one
  generated cursive signature (a capital loop, slanted trochoid loops of
  varying height, mostly an underline flourish), all from a fixed seed. The
  label is the bounding box of the ink. `signed-letter-p2.png` is labelled as
  page 2. Version 1 drew random zig-zag strokes and grey bars instead of text;
  they did not look like handwriting.
- `corpus/plate-*.png`: a drawn car rear with a yellow Dutch-style plate and a
  made-up registration.
- `corpus/text-only-*.png`: typed lines only; nothing to find (negatives).
- `labels.json`: per image its size and labels (`entityType`, `page`, `box`
  with x, y, w, h relative to the image).

Made by `scripts/make_image_region_corpus.py` (deterministic; rerun it to
regenerate). FACE has no images yet: it needs generated or licence-cleared
faces, which the generator cannot draw. Until FACE is in the corpus its recall
cannot be measured, and the class stays unoffered.

`openregister-contract.json` is not part of the corpus: it is the request and
response recorded from OpenRegister's contract test.
