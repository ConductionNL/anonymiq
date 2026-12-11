# Image regions: models

`POST /api/v1/image/regions` finds objects in page images. Each class runs one
locally stored model; nothing is fetched at request time and nothing calls out.
A class is offered only when its weights load with the pinned sha256 and its
recall on the evaluation corpus reaches `IMAGE_REGIONS_RECALL_FLOOR` (default
0.9), measured into `src/api/image_regions/evaluation.json`. Until then the
model is listed by `GET /api/v1/image/regions/about` but the class is not
offered, and with no class offered the route answers 503.

| class | model | version | licence | source | sha256 | runtime |
|---|---|---|---|---|---|---|
| FACE | YuNet `face_detection_yunet_2023mar.onnx` (232,589 bytes) | 2023mar | MIT (Shiqi Yu, OpenCV Zoo) | https://huggingface.co/opencv/face_detection_yunet (same bytes as opencv_zoo on GitHub) | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` | ONNX Runtime (MIT), CPU |
| SIGNATURE | tech4humans conditional-detr-50-signature-detector, directory `signature_conditional_detr_50` (`model.safetensors` 174,075,684 bytes, `config.json`, `preprocessor_config.json`) | revision `9582471a229a9cbbe721e56dcd4e95e1fef7cb8b` | Apache-2.0 (Tech4Humans) | https://huggingface.co/tech4humans/conditional-detr-50-signature-detector | `d76af422bc714de4e13e585e25ed5cf64f2934c795f70450f642a3769c363bde` (model; config `7824c75d76c3c73daf0411d2e6da3d66ddab9e9a0ff545b948d9e2d62fcac3e7`, preprocessor `191f9d2429a42bc4d3a0f0a67e3e2d8e38436d733ffd68679e7202c3767b8e4f`) | PyTorch (BSD-3) via transformers (Apache-2.0) and timm (Apache-2.0), CPU |
| LICENSE_PLATE | LPD_YuNet `license_plate_detection_lpd_yunet_2023mar.onnx` (4,146,213 bytes) | 2023mar | Apache-2.0 (Dong Xu, watrix.ai; OpenCV Zoo) | https://huggingface.co/opencv/license_plate_detection_yunet | `6d4978a7b6d25514d5e24811b82bfb511d166bdd8ca3b03aa63c1623d4d039c7` | ONNX Runtime (MIT), CPU |

The Docker build downloads the weights to `/app/models` (`IMAGE_REGIONS_MODEL_DIR`)
and fails when the sha256 differs. Decoding follows OpenCV's `FaceDetectorYN`
for the 2023mar model (strides 8/16/32, score `sqrt(cls * obj)`, threshold
0.9, non-maximum suppression at IoU 0.3) on a 640 x 640 letterboxed input.

LPD_YuNet is trained on Chinese plates. Measured 10 Dec 2026 on corpus v1
(5 synthetic Dutch-style plates): recall 0.2, precision 0.5, so LICENSE_PLATE
is loaded but not offered. It finds the plate on OpenCV Zoo's own example
image, so the decoding is right; the model does not transfer. A better plate
model, or fine-tuning on Dutch plates, is needed before the class is offered.
Decoding follows `lpd_yunet.py` (priors over strides 8/16/32/64, a quad per
prior, score `sqrt(cls * iou)`, threshold 0.8) on the image resized to 320 x 240.

The SIGNATURE model is Conditional DETR with a ResNet-50 backbone, fine-tuned
by Tech4Humans on document pages. It runs on PyTorch and transformers, which
the image already carries for the NER engine; timm builds the backbone. No
ONNX export: an export from PyTorch is not byte-reproducible, so it could not
be pinned the way the downloaded weights are. The backbone is built without
ImageNet weights (`use_pretrained_backbone = false`), so loading fetches
nothing; every weight comes from the pinned `model.safetensors`. Pre- and
post-processing follow its `preprocessor_config.json`: 640 x 640 bilinear,
ImageNet mean and std, sigmoid score, threshold 0.5, then the same
non-maximum suppression as FACE.

## Text printed in an image (OCR text leg)

The detector also reads text printed inside the image (text-entities-in-page-images,
REQ-ITE-001): a BSN on a photographed letter, an e-mail address in a screenshot.
Tesseract (Apache-2.0, the Debian `tesseract-ocr` package with `nld` and `eng`)
runs as a binary on the image piped in memory and answers its words with boxes;
an image under 2000 px on its long side is scaled up first. anonymiq's own
pattern recognizers (BSN, EMAIL, PHONE_NUMBER, IBAN; no NLP engine) run over the
words joined in reading order, and each finding is one region whose box is the
union of the words it covers. Words Tesseract is unsure of are kept (a missed
digit leaks, a false box is only released by the reviewer), and two digit groups
on one line closer than 0.6 of the word height are read as one number, because
Tesseract splits numbers on kerning. Without the binary the leg is not loaded and
none of its types is offered. Each type is offered on its own evaluation entry,
like an object class. Names and places (PERSON, LOCATION) are not read from
images: that needs the NER engine on OCR text and its own measurement.

## Evaluation

`scripts/evaluate_image_regions.py` runs every model that loads with its pinned
hash over the corpus and writes `src/api/image_regions/evaluation.json`.
Measured 11 Dec 2026 on corpus version 3 (CPU, about 0.5 s per page for
SIGNATURE, about 4 s per page for the OCR text leg with Tesseract 5.3.4):

| class | labelled | found right | false | recall | precision | offered |
|---|---|---|---|---|---|---|
| SIGNATURE | 21 | 21 | 0 | 1.0 | 1.0 | yes |
| FACE | 0 | 0 | 0 | - | - | no: no face images in the corpus yet |
| LICENSE_PLATE | 5 | 1 | 1 | 0.2 | 0.5 | no: below the 0.9 floor |
| BSN | 6 | 6 | 0 | 1.0 | 1.0 | yes, where tesseract is installed |
| EMAIL | 6 | 6 | 0 | 1.0 | 1.0 | yes, where tesseract is installed |
| PHONE_NUMBER | 7 | 7 | 0 | 1.0 | 1.0 | yes, where tesseract is installed |
| IBAN | 5 | 5 | 0 | 1.0 | 1.0 | yes, where tesseract is installed |

Version 3 adds twelve photographed forms (tinted, speckled, rotated up to 2
degrees, softened) each printing two fictitious values; the text types are
measured over the whole corpus, so the letters, plates and blank pages count as
negatives too. Before the kerning join, Tesseract read one BSN as `668486`
`168` and BSN recall was 0.83; the floor was not lowered.

What this does and does not show: the corpus is synthetic. Its signatures are
generated cursive loops on a typed letter, which is an easier page than a
scanned, stamped or skewed one. Version 1's random zig-zag strokes did not
look like handwriting, and the model found 4 of 6 with loose boxes; version 2
draws connected slanted loops with an underline. Recall on real scans is not
measured here. With SIGNATURE offered and FACE and LICENSE_PLATE not, the
route answers 200 with `detector.classes = ["SIGNATURE"]`: a caller must read
that list and not take an absent face or plate as a clean page.

