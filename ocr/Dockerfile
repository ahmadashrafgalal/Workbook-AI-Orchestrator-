# Bundled reading model for document projects (see docs/DOCUMENTS.md, "Local OCR").
# RapidOCR runs PaddleOCR PP-OCRv5 models on ONNX Runtime, on the CPU.
# The Arabic recogniser (8 MB) is downloaded once, here, and verified by RapidOCR against its SHA256
# list; the detector ships inside the rapidocr package. The running container never downloads anything.
FROM python:3.12-slim
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY requirements.txt ./
RUN pip install -r requirements.txt
COPY engine.py app.py ./
# Download and check the models now, at build time.
RUN python engine.py \
    && groupadd -r -g 1001 ocr && useradd -r -u 1001 -g ocr -d /app ocr
USER ocr
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
