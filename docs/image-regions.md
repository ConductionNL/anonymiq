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
| LICENSE_PLATE | not chosen yet | | | | | |

The Docker build downloads the weights to `/app/models` (`IMAGE_REGIONS_MODEL_DIR`)
and fails when the sha256 differs. Decoding follows OpenCV's `FaceDetectorYN`
for the 2023mar model (strides 8/16/32, score `sqrt(cls * obj)`, threshold
0.9, non-maximum suppression at IoU 0.3) on a 640 x 640 letterboxed input.
