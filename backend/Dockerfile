FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:$PATH" FASTEMBED_CACHE_PATH=/models

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project

# Download the embedding model now, so the app needs no internet access to index documents.
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5')"

COPY botguard botguard
COPY migrations migrations
RUN uv sync --frozen --no-dev

RUN useradd --create-home app && mkdir /data && chown app /data && chmod -R a+rX /models
USER app
ENV HF_HUB_OFFLINE=1
CMD ["botguard", "api", "--host", "0.0.0.0"]
