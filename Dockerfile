# API image (FastAPI). Railway builds this for the service whose root directory
# is the repo root. The web app is a separate service with root directory "web".
# Built from the repo root because the API reads sample_data/ and templates/.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY api/pyproject.toml api/
COPY api/app api/app
RUN pip install -e ./api

COPY api/alembic.ini api/
COPY api/alembic api/alembic
COPY sample_data sample_data
COPY templates templates
RUN mkdir -p data/uploads

WORKDIR /app/api
EXPOSE 8000

# Railway sets PORT. Migrations run on every start; they do nothing when up to date.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers --forwarded-allow-ips='*'"]
