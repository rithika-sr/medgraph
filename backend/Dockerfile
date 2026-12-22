# MedGraph read-only API image. Build from the REPOSITORY ROOT (the API reads
# ontology/ and snowflake/setup/ next to backend/):
#
#   docker build -f backend/Dockerfile -t medgraph-api .
#
# Snowflake and the LLM (Ollama by default) are EXTERNAL services: nothing here
# bundles them. Credentials are passed at run time as environment variables;
# no .env file is copied into the image (see .dockerignore).

FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1

WORKDIR /app/backend

# Dependencies first (cached layer), without the project itself.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

# Project source and the data files it resolves relative to the source tree.
# Keep the default editable install: the code finds ontology/ and snowflake/
# via paths relative to its own files, which a non-editable install would break.
COPY backend/src ./src
COPY ontology /app/ontology
COPY snowflake /app/snowflake
RUN uv sync --locked --no-dev

RUN useradd --create-home --uid 10001 medgraph
USER medgraph

ENV PATH="/app/backend/.venv/bin:$PATH"
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)"

CMD ["uvicorn", "medgraph.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
