# syntax=docker/dockerfile:1
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    FASTEMBED_CACHE_PATH=/app/.cache/fastembed
WORKDIR /app

# Dépendances seules : couche réutilisée tant que uv.lock ne change pas
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

# Code du projet
COPY . .
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev

# Données de démo + index, construits une seule fois au build
#    (schéma AIRR et modèle d'embeddings téléchargés ici, puis gardés dans l'image)
RUN uv run python scripts/make_sample_data.py --n 2000 && \
    uv run airr-ingest data/raw/*.tsv && \
    uv run airr-index

EXPOSE 8501
CMD ["uv", "run", "streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501"]