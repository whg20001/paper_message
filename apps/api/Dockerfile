# syntax=docker/dockerfile:1.7
FROM python:3.12-slim@sha256:57cd7c3a7a273101a6485ba99423ee568157882804b1124b4dd04266317710de AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/workspace/apps/api/.venv \
    UV_LINK_MODE=copy \
    PATH=/workspace/apps/api/.venv/bin:$PATH

RUN groupadd --system --gid 10001 app && \
    useradd --system --uid 10001 --gid app --home-dir /nonexistent app && \
    pip install --no-cache-dir uv==0.11.28

WORKDIR /workspace/apps/api
COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev

COPY apps/api/app ./app
COPY apps/api/alembic ./alembic
COPY apps/api/alembic.ini ./alembic.ini

FROM base AS development
COPY apps/api/tests ./tests
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --all-groups
USER app
EXPOSE 8000
CMD ["sh", "-c", "python -m app.validate_config && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log"]

FROM base AS production
USER app
EXPOSE 8000
CMD ["sh", "-c", "python -m app.validate_config && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log"]
