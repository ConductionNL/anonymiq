FROM python:3.12.16-bookworm

# Pick up Debian security fixes published after the base image was built:
# the image scan fails the build on any CRITICAL finding that has a fix.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

# OCR for text printed inside page images (text-entities-in-page-images):
# Tesseract (Apache-2.0) with the Dutch and English models, run as a binary.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       tesseract-ocr tesseract-ocr-nld tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

# use the latest version of uv from the official repository
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

RUN groupadd -r presidio && useradd --no-log-init -r -g presidio presidio

WORKDIR /app

# Create necessary directories and set permissions
RUN mkdir -p /home/presidio/.cache/uv && \
    chown -R presidio:presidio /home/presidio/.cache && \
    chown -R presidio:presidio /app

COPY --chown=presidio:presidio pyproject.toml uv.lock ./

USER presidio

# Disable UV cache for runtime (read-only filesystem in K8s)
ENV UV_NO_CACHE=1

# resolve from uv.lock only, no dev dependencies
RUN uv sync --frozen --no-dev --no-cache
 
# Pre-install Dutch SpaCy model used in production/staging (pin to SpaCy 3.8 series).
# Use pip inside the venv and verify; force layer rebuild with ARG.
ARG FORCE_REBUILD_MAIN="2026-01-13T12:05Z"
RUN set -eux; echo "$FORCE_REBUILD_MAIN" >/dev/null; \
    .venv/bin/python -m ensurepip --upgrade; \
    .venv/bin/pip install -q \
      "nl_core_news_md @ https://github.com/explosion/spacy-models/releases/download/nl_core_news_md-3.8.0/nl_core_news_md-3.8.0-py3-none-any.whl" \
    || .venv/bin/python -m spacy download nl_core_news_md; \
    .venv/bin/python -c "import spacy; spacy.load('nl_core_news_md'); print('nl_core_news_md installed')"

# Pre-download transformers models during build to avoid runtime download
ENV TRANSFORMERS_CACHE=/home/presidio/.cache/transformers
ENV HF_HOME=/home/presidio/.cache/huggingface

# Create cache directories first in a separate layer
RUN mkdir -p /home/presidio/.cache/transformers /home/presidio/.cache/huggingface && \
    chown -R presidio:presidio /home/presidio/.cache

# Download a Dutch NER model for transformers in a separate layer
# Using a model with a token-classification head (NER)
RUN MODEL_NAME="wietsedv/bert-base-dutch-cased-finetuned-conll2002-ner" && \
    echo "Downloading ${MODEL_NAME}..." && \
    .venv/bin/python -c "from transformers import AutoTokenizer, AutoModelForTokenClassification; \
    tokenizer = AutoTokenizer.from_pretrained('${MODEL_NAME}', cache_dir='${TRANSFORMERS_CACHE}'); \
    model = AutoModelForTokenClassification.from_pretrained('${MODEL_NAME}', cache_dir='${TRANSFORMERS_CACHE}'); \
    print('Model downloaded successfully!')"


# Image-region models (object-detection-in-page-images 1.2), pinned by sha256:
# the build fails when the downloaded weights differ. FACE: YuNet 2023mar, MIT.
ARG YUNET_URL="https://huggingface.co/opencv/face_detection_yunet/resolve/main/face_detection_yunet_2023mar.onnx"
ARG YUNET_SHA256="8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
# LICENSE_PLATE: LPD_YuNet 2023mar, Apache-2.0.
ARG LPD_YUNET_URL="https://huggingface.co/opencv/license_plate_detection_yunet/resolve/main/license_plate_detection_lpd_yunet_2023mar.onnx"
ARG LPD_YUNET_SHA256="6d4978a7b6d25514d5e24811b82bfb511d166bdd8ca3b03aa63c1623d4d039c7"
# SIGNATURE: tech4humans conditional-detr-50-signature-detector, Apache-2.0,
# pinned to one Hugging Face revision; every file is checked.
ARG SIGNATURE_REPO="https://huggingface.co/tech4humans/conditional-detr-50-signature-detector/resolve/9582471a229a9cbbe721e56dcd4e95e1fef7cb8b"
ARG SIGNATURE_MODEL_SHA256="d76af422bc714de4e13e585e25ed5cf64f2934c795f70450f642a3769c363bde"
ARG SIGNATURE_CONFIG_SHA256="7824c75d76c3c73daf0411d2e6da3d66ddab9e9a0ff545b948d9e2d62fcac3e7"
ARG SIGNATURE_PREPROCESSOR_SHA256="191f9d2429a42bc4d3a0f0a67e3e2d8e38436d733ffd68679e7202c3767b8e4f"
ENV IMAGE_REGIONS_MODEL_DIR=/app/models
RUN set -eux; mkdir -p /app/models; \
    curl -fsSL "$YUNET_URL" -o /app/models/face_detection_yunet_2023mar.onnx; \
    echo "$YUNET_SHA256  /app/models/face_detection_yunet_2023mar.onnx" | sha256sum -c -; \
    curl -fsSL "$LPD_YUNET_URL" -o /app/models/license_plate_detection_lpd_yunet_2023mar.onnx; \
    echo "$LPD_YUNET_SHA256  /app/models/license_plate_detection_lpd_yunet_2023mar.onnx" | sha256sum -c -; \
    SIG=/app/models/signature_conditional_detr_50; mkdir -p "$SIG"; \
    curl -fsSL "$SIGNATURE_REPO/model.safetensors" -o "$SIG/model.safetensors"; \
    curl -fsSL "$SIGNATURE_REPO/config.json" -o "$SIG/config.json"; \
    curl -fsSL "$SIGNATURE_REPO/preprocessor_config.json" -o "$SIG/preprocessor_config.json"; \
    printf '%s  %s\n' "$SIGNATURE_MODEL_SHA256" "$SIG/model.safetensors" \
      "$SIGNATURE_CONFIG_SHA256" "$SIG/config.json" \
      "$SIGNATURE_PREPROCESSOR_SHA256" "$SIG/preprocessor_config.json" | sha256sum -c -


COPY --chown=presidio:presidio src/api ./src/api
COPY --chown=presidio:presidio api.py ./
COPY --chown=presidio:presidio scripts/healthcheck.py ./scripts/


EXPOSE 8080

# Add Docker healthcheck
HEALTHCHECK \
    --interval=60s \
    --timeout=5s \
    --start-period=25s \
    --retries=5 \
  CMD [".venv/bin/python", "scripts/healthcheck.py", "--port", "8080"]

CMD [".venv/bin/python", "api.py", "--host", "0.0.0.0", "--workers", "2", "--env", "production", "--port", "8080"]