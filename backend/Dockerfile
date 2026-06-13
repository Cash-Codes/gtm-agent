FROM python:3.13-slim

WORKDIR /app

# deps first for layer caching
COPY pyproject.toml ./
COPY app ./app
COPY eval ./eval
RUN pip install --no-cache-dir .

# Cloud Run injects $PORT (8080); bind to it, default 8080 locally
ENV PORT=8080
CMD ["sh", "-c", "python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
