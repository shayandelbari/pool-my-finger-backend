# The API's image for Fly.io (fly.toml). Only the API runs here: the scraper and the LLM
# worker run on GitHub Actions (.github/workflows/).
FROM python:3.14-slim

# Install the locked dependencies (uv.lock) with uv, the same tool as local development.
# (pip install . can't be used: the project isn't a package, and pip would ignore uv.lock.)
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first, so a code-only change reuses this layer.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project

COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
RUN uv sync --locked --no-dev

# Don't run as root.
RUN useradd --system --no-create-home pmf
USER pmf

ENV PATH="/app/.venv/bin:$PATH"
# fastapi run = uvicorn on 0.0.0.0 with production settings. 8080 is fly.toml's internal_port.
CMD ["fastapi", "run", "app/main.py", "--port", "8080"]
