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
| SIGNATURE | not chosen yet | | | | | |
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
