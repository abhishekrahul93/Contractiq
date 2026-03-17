FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    libgl1 \
    libglib2.0-0 \
    poppler-utils \
    gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY . .

RUN pip install --no-cache-dir \
    fastapi>=0.110.0 \
    "uvicorn[standard]>=0.27.0" \
    "pydantic>=2.6.0" \
    pydantic-settings>=2.1.0 \
    python-multipart>=0.0.9 \
    "sqlalchemy[asyncio]>=2.0.25" \
    asyncpg>=0.29.0 \
    alembic>=1.13.0 \
    pymupdf>=1.23.0 \
    python-docx>=1.1.0 \
    pytesseract>=0.3.10 \
    anthropic>=0.18.0 \
    pandas>=2.2.0 \
    numpy>=1.26.0 \
    "rapidfuzz>=3.6.0" \
    structlog>=24.1.0 \
    redis>=5.0.0 \
    httpx>=0.26.0 \
    tenacity>=8.2.0 \
    "python-jose[cryptography]>=3.3.0" \
    scikit-learn>=1.4.0 \
    xgboost>=2.0.3

EXPOSE 8000

CMD ["uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]