FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-chi-sim tesseract-ocr-eng \
    libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . /app

RUN pip install --no-cache-dir -r /app/backend/requirements.txt pillow pymupdf rapidocr-onnxruntime

RUN chmod +x /app/run.sh && useradd -m -u 10001 runner
USER runner

ENTRYPOINT ["/app/run.sh"]
