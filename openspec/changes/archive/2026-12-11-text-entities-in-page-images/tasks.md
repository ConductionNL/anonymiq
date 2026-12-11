# Tasks: text-entities-in-page-images

## 1. The text leg

- [x] 1.1 `src/api/image_regions/text.py`: OCR words with boxes from the `tesseract` binary (TSV, `nld+eng`), join in reading order with character offsets, run the pattern recognizers, map each finding to the union box of its words; `load()` answers None without the binary.
  - Test: `tests/unit/test_image_regions_text.py::test_a_value_split_over_words_keeps_one_box`, `::test_no_tesseract_loads_nothing`.
- [x] 1.2 The detector offers a multi-class model's classes (`entity_types`) after the object classes, each gated by its own evaluation entry.
  - Test: `tests/unit/test_image_regions.py::test_a_text_class_is_offered_only_when_measured`.

  - 11 Dec 2026 (live-a5): built; the pattern recognizers run without an NLP engine through `analyzer.pattern_findings()` (public surface), types BSN, EMAIL, PHONE_NUMBER, IBAN. Unit 295 passed; `::test_a_bsn_printed_in_a_photo_is_found` runs the real Tesseract 5.3.4 (nld+eng) where the binary is (skipped in CI) and passed in the lane sandbox at IoU >= 0.5. The unit conftest hides the host's tesseract from every other test.

## 2. Corpus and evaluation

- [x] 2.1 Corpus version 3: generated page images with printed fictitious BSN, e-mail and phone values (one embedded as a photo on a page, one rotated a few degrees), labels per value; README updated.
  - Test: `tests/unit/test_image_regions_corpus.py::test_every_image_has_labels_and_no_label_points_outside_its_image`.
- [x] 2.2 Measure the text classes with `scripts/evaluate_image_regions.py`; `evaluation.json` updated.
  - Test: `tests/unit/test_image_regions_evaluation.py::test_every_offered_class_meets_the_recall_floor`.

  - 11 Dec 2026 (live-a5): corpus v3 = v2 byte-identical plus 12 photographed forms with two fictitious values each (BSN 6, EMAIL 6, PHONE_NUMBER 7, IBAN 5 labels). Measured with every pinned model and Tesseract 5.3.4: SIGNATURE 21/21 0 false (unchanged), LICENSE_PLATE 0.2 (not offered), FACE no images, BSN/EMAIL/PHONE_NUMBER/IBAN recall 1.0 precision 1.0. First run BSN 0.83: Tesseract split 668486168 into '668486' (conf 27, dropped by a confidence cut) and '168'; fixed by keeping unsure words and joining kerning-split digit groups (`::test_a_number_split_on_kerning_is_read_as_one`), floor not lowered. Unit 297 passed with the model dir set, 296 + 1 skipped without; coverage 91.7%; ruff and mypy clean.

## 3. Image and docs

- [x] 3.1 Dockerfile installs `tesseract-ocr`, `tesseract-ocr-nld`, `tesseract-ocr-eng`; `docs/image-regions.md` and `about` name the OCR engine and its version.
  - 11 Dec 2026 (live-a5): Dockerfile installs tesseract-ocr, -nld, -eng from Debian bookworm; `docs/image-regions.md` 'Text printed in an image' and the v3 table; `about` lists Tesseract per text type (licence Apache-2.0, version from `tesseract --version`). The image build itself was not run (no Docker daemon in the lane sandbox).
- [x] 3.2 Live: OpenRegister main + filinq development + anonymiq as external OpenAnonymiser: a born-digital PDF with a photo holding a printed BSN gives a `BSN` region with origin image on that page, and the anonymised copy burns it (filinq image-redaction 3.1).
  - 11 Dec 2026 (live-a5): LIVE on NC 34.0.6 (sqlite) + OpenRegister main + filinq development 9a11492, anonymiq development 22ad9f8 run locally (models pinned, Tesseract 5.3.4) as OpenRegister's external OpenAnonymiser. A born-digital PDF (reportlab, plain DCT JPEG photo of a form with a printed fictitious BSN): extract -> objectDetection ran, BSN region origin image page 1 (box 0.447,0.396,0.194,0.067, confidence 0.6), filinq shows 'Found in an image on page 1'; anonymised through the filinq UI: '2 entities replaced, 1 image region burned'; the copy shows a black box over the number, Tesseract on a 200 dpi render of the photo reads 'Burgerservicenummer: =i', the source JPEG bytes and any DCT stream are gone. Seen on the way: a PDF whose JPEG is ASCII85+DCT encoded (reportlab's default) is skipped by OpenRegister's burner with an honest reason (not_detected), so it is flagged, not silently passed.
