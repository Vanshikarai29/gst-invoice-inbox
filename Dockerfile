FROM python:3.12-slim
WORKDIR /srv
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir --default-timeout=60 --retries=5 -r requirements.txt
COPY . .
CMD ["sh", "-c", "python -m tools.seed && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
