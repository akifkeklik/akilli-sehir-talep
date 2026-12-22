FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
COPY scripts ./scripts
COPY frontend ./frontend

# Root olmayan kullanıcıyla çalış (en az yetki ilkesi)
RUN useradd --create-home --uid 10001 appuser \
    && mkdir -p /app/data /app/app/ml/artifacts \
    && chown -R appuser:appuser /app
USER appuser

# Model imaj oluşturulurken eğitilir; konteyner açılışı hızlı olur.
RUN python -m scripts.train_model

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status == 200 else 1)"

# Seed idempotenttir: ilk açılışta demo veriyi yükler, sonrakilerde atlar.
CMD ["sh", "-c", "python -m scripts.seed && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
