# Proposal: text-entities-in-page-images

## Summary

The image-regions route also reads the text printed inside a page image (a BSN on a photographed letter, an e-mail address in a screenshot) and answers each finding as a region, so OpenRegister burns it like a signature.

- Serves: filinq `image-redaction` task 3.1, scenario "Born-digital PDF with an embedded image is reached" (a printed BSN inside a born-digital PDF's photo is returned with origin image and a box on that page).
- Depends on: `object-detection-in-page-images` (the route, the recall floor, the evaluation) and OpenRegister REQ-AIS-005 (every PDF page image already reaches each region detector).
- Decision: live-a5, 10 Dec 2026 (COORDINATOR-QUEUE): built here, not in OpenRegister. OpenRegister's seam never runs OCR (callers pass OCR words, REQ-AIS-001), and a region's box must be relative to the embedded image the burn replaces (REQ-AIS-005), which is exactly the image this route receives.

Build rules: openspec/woo-build-rules.md (ruff, mypy, pytest).

## Why

A born-digital PDF has a text layer for its typed text, but a photo or scan pasted into it carries no text at all. OpenRegister hands that image to anonymiq for objects (signatures), yet a BSN printed in it is never read: the copy is called clean while the number is still visible.

## What changes

- A text leg in the image-region detector: Tesseract (Apache-2.0, run as the `tesseract` binary, `nld+eng`) reads the words of the image with their boxes; anonymiq's own pattern recognizers (BSN, e-mail, phone, IBAN, ...) run over the joined text; each finding becomes a region whose box is the union of the words it covers.
- The same gate as the object classes: a text class is offered (and listed in `detector.classes`) only when the corpus evaluation measures its recall at or above the floor. Without the `tesseract` binary the leg is not loaded and nothing is offered for it.
- Corpus: generated page images with printed Dutch text holding fictitious BSNs, e-mail addresses and phone numbers, labelled with the box of each value.
- `about` lists the OCR engine and its version.

## What does not change

No OpenRegister or filinq change: OpenRegister already passes every PDF page image to the detector and stores the regions with origin image; filinq shows them. Named entities (PERSON, LOCATION) are not read from images in this change: that needs the spaCy engine on OCR text and its own evaluation.
