# image-regions Specification

## Purpose

What anonymiq finds in a page image that OpenRegister hands it: objects (signatures, faces, number plates) and text printed inside the image, each answered as a region OpenRegister burns.

## Requirements

### Requirement: Text printed in a page image is answered as regions (REQ-ITE-001)

When the `tesseract` binary is available, the image-region detector SHALL read the words of every posted image with their boxes, run anonymiq's pattern recognizers over the words joined in reading order, and answer each finding as a region with `entityType` the recognizer's type, `box` the union of the boxes of the words the finding covers (relative to the image), and `confidence` the recognizer's score. A text class SHALL be offered, and listed in `detector.classes`, only when the evaluation on the corpus shows its recall at or above the floor, as for the object classes (REQ-IOD-002).

#### Scenario: a BSN printed in a photo is found
- GIVEN the fixture `tests/fixtures/image-regions/text-bsn-photo.png`, a photographed letter with a printed fictitious BSN, labelled with its box
- WHEN it is posted to `POST /api/v1/image/regions`
- THEN the answer holds a region with `entityType` `BSN` whose box overlaps the label at IoU 0.5 or more
- AND `detector.classes` lists `BSN`

#### Scenario: without Tesseract no text class is offered
- GIVEN a host without the `tesseract` binary
- WHEN the detector is built
- THEN no text class is loaded or offered, and `about` does not list the OCR engine

#### Scenario: a value split over two words keeps one box
- GIVEN OCR words `123` `456` `782` on one line
- WHEN the recognizers find the BSN `123 456 782`
- THEN one region is answered whose box spans the three words
