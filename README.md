# Pool My Finger Backend

FastAPI backend for Pool My Finger, which helps people find free swim times at Montreal's public pools. It serves JSON to the iOS app.

## Requirements

- [uv](https://docs.astral.sh/uv/) (it installs the right Python version for you)

## Getting started

```bash
uv sync                    # creates .venv and installs everything from uv.lock
cp .env.example .env       # local settings
uv run fastapi dev app/main.py
```

Then open:

- http://127.0.0.1:8000/health for a quick check
- http://127.0.0.1:8000/docs for the interactive API docs

## Development

```bash
uv run pytest              # run tests
uv run ruff check .        # lint
uv run ruff format .       # format
uv add <package>           # add a dependency
uv add --dev <package>     # add a dev-only dependency
```

## Project layout

```
app/
  main.py         # creates the FastAPI app and includes routers
  core/config.py  # settings from environment variables / .env
  routers/        # one file per area of the API (health, pools, schedules, ...)
  models/         # Pydantic and database models
tests/            # pytest tests
```
