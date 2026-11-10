# Pool My Finger Backend

FastAPI backend for Pool My Finger, which helps people find free swim times at Montreal's public pools. It serves JSON to the iOS app.

## Requirements

- [uv](https://docs.astral.sh/uv/) (it installs the right Python version for you)

## Getting started

```bash
uv sync                    # creates .venv and installs everything from uv.lock
cp .env.example .env       # local settings
uv run alembic upgrade head  # create or update the database tables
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

### Database migrations

Tables are managed with [Alembic](https://alembic.sqlalchemy.org/). After changing a model:

```bash
uv run alembic revision --autogenerate -m "describe the change"  # writes migrations/versions/...
uv run alembic upgrade head                                      # applies it
uv run alembic check                                             # models and database match?
```

Read each generated migration before applying it; autogenerate can't detect everything (renames, for example).
Every model change is also recorded, with its reasoning, in [docs/model-changes.md](docs/model-changes.md).

### Scraper

The pools to watch are listed in `app/scraper/seeds/pools.json` (103 indoor and outdoor pools).
montreal.ca's robots.txt doesn't allow bots on the pool listing, so the list is built from listing
pages saved in a browser (`tests/fixtures/montreal/listing/`).

```bash
uv run python -m app.scraper discover   # make the scraper's targets match the seed list
```

## Project layout

```
app/
  main.py         # creates the FastAPI app and includes routers
  core/config.py  # settings from environment variables / .env
  routers/        # one file per area of the API (health, pools, schedules, ...)
  models/         # Pydantic and database models
    llm/          # the LLM job queue and quota tables
    scraper/      # the scraper's internal tables
  scraper/        # the scraper (seed list, discovery, health)
migrations/       # Alembic database migrations
docs/             # model change log, UML diagram
tests/            # pytest tests (saved montreal.ca pages in tests/fixtures/)
```
