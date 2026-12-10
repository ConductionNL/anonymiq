# Tasks: text-entities-in-page-images

## 1. The text leg

- [x] 1.1 `src/api/image_regions/text.py`: OCR words with boxes from the `tesseract` binary (TSV, `nld+eng`), join in reading order with character offsets, run the pattern recognizers, map each finding to the union box of its words; `load()` answers None without the binary.
  - Test: `tests/unit/test_image_regions_text.py::test_a_value_split_over_words_keeps_one_box`, `::test_no_tesseract_loads_nothing`.
- [x] 1.2 The detector offers a multi-class model's classes (`entity_types`) after the object classes, each gated by its own evaluation entry.
  - Test: `tests/unit/test_image_regions.py::test_a_text_class_is_offered_only_when_measured`.

  - 11 Dec 2026 (live-a5): built; the pattern recognizers run without an NLP engine through `analyzer.pattern_findings()` (public surface), types BSN, EMAIL, PHONE_NUMBER, IBAN. Unit 295 passed; `::test_a_bsn_printed_in_a_photo_is_found` runs the real Tesseract 5.3.4 (nld+eng) where the binary is (skipped in CI) and passed in the lane sandbox at IoU >= 0.5. The unit conftest hides the host's tesseract from every other test.

## 2. Corpus and evaluation

- [ ] 2.1 Corpus version 3: generated page images with printed fictitious BSN, e-mail and phone values (one embedded as a photo on a page, one rotated a few degrees), labels per value; README updated.
  - Test: `tests/unit/test_image_regions_corpus.py::test_every_image_has_labels_and_no_label_points_outside_its_image`.
- [ ] 2.2 Measure the text classes with `scripts/evaluate_image_regions.py`; `evaluation.json` updated.
  - Test: `tests/unit/test_image_regions_evaluation.py::test_every_offered_class_meets_the_recall_floor`.

## 3. Image and docs

- [ ] 3.1 Dockerfile installs `tesseract-ocr`, `tesseract-ocr-nld`, `tesseract-ocr-eng`; `docs/image-regions.md` and `about` name the OCR engine and its version.
- [ ] 3.2 Live: OpenRegister main + filinq development + anonymiq as external OpenAnonymiser: a born-digital PDF with a photo holding a printed BSN gives a `BSN` region with origin image on that page, and the anonymised copy burns it (filinq image-redaction 3.1).
