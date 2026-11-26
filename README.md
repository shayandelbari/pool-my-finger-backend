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

The scraper keeps the pool catalog in sync with montreal.ca. The pools to watch are listed in
`app/scraper/seeds/pools.json` (103 indoor and outdoor pools): montreal.ca's robots.txt doesn't
allow bots on the pool listing, so the list is built from listing pages saved in a browser.

```bash
uv run python -m app.scraper discover          # make the scraper's targets match the seed list
uv run python -m app.scraper check --limit 5   # fetch and parse due pages (slowly: ~3s per page)
uv run python -m app.scraper import            # copy changed pages into the pool and schedule tables
```

`check` only stores what it saw (a `page_snapshot`); `import` validates it and updates the catalog.
A page that looks wrong is held back with a reason instead of replacing good data.
`/health/scraper` reports pages that are overdue, failing or held.

### LLM worker

Free text on a page (closure notices, fees, lane times written as sentences) is read by a model.
The scraper queues a job when a page's text changes; a separate worker runs the jobs within a
daily quota:

```bash
uv run python -m app.llm work --minutes 8      # needs GEMINI_API_KEY_SCRAPER in .env
uv run python -m app.llm status
```

Run `import` again afterwards to apply the results. `/health/llm` shows the queue and quota use.
### Scheduled runs

On GitHub, `.github/workflows/` runs the tests on every push, the scraper every hour and
the LLM worker after each scraper run. They need the repository secrets `DB_HOST`,
`DB_USER`, `DB_PASSWORD` and `GEMINI_API_KEY_SCRAPER` (Settings > Secrets and variables >
Actions), and scheduled runs only start from `master`. Details in
[ARCHITECTURE.md](ARCHITECTURE.md#scheduled-runs-github-actions).

How the pieces fit together is in [ARCHITECTURE.md](ARCHITECTURE.md).

## Project layout

```
.github/workflows/ # CI, the hourly scraper and the LLM worker
app/
  main.py         # creates the FastAPI app and includes routers
  core/config.py  # settings from environment variables / .env
  routers/        # one file per area of the API (health, pools, schedules, ...)
  models/         # Pydantic and database models
    llm/          # the LLM job queue and quota tables
    scraper/      # the scraper's internal tables
  scraper/        # the scraper (seed list, HTTP client, page parser, check and import steps)
  llm/            # the LLM worker (job queue, quota, Gemini client)
migrations/       # Alembic database migrations
docs/             # model change log; contract/ (the UML as text, the API contract)
tests/            # pytest tests (saved montreal.ca pages in tests/fixtures/)
```
