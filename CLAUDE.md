# CLAUDE.md

Guidance for Claude (and other AI assistants) working in this repository.
This file is mirrored in the claude.ai project "Pool My Finger" as `backend/CLAUDE.md`.
When either copy changes, update the other so they stay identical.

## Project

Pool My Finger (PMF) helps people in Montreal find free swim times at public pools.
This repo is the **backend API**: a FastAPI service that serves JSON to the iOS app
(a separate Xcode repo). Data lives in a **Supabase Postgres** database; users sign in
with **Supabase Auth** on the iOS side.

**Who writes what:** pool details and schedules come only from the scraper, which
imports them from montreal.ca. The API serves them **read-only**: no create, update or
delete routes for pools or schedules. Only user-owned data (e.g. favorites) gets write
routes.

**Read `ARCHITECTURE.md`** before working on the scraper, the LLM worker or plan
generation: it covers the components, the `llm_job` contract, quota, the privacy stance
and the build order.

## Workflow

- **One feature of one component at a time.** Each piece of work is one feature of one
  component (`db`, `llm`, `scraper`, `api`), reviewed and committed on its own. Work that
  spans components is split into one commit per component, in dependency order. The owner reviews every change with `git diff` before committing, so keep
  the diff limited to the current feature: no unrelated edits, refactors or formatting.
- Don't commit; leave changes in the working tree for review.
- **Do not create or edit gitignored files (such as `.env`) without asking first.**
  They don't show up in `git diff`, so changes there can't be reviewed.

## Stack

- Python 3.14, managed with **uv** (never use `pip` or create venvs by hand)
- FastAPI (`fastapi[standard]`), Pydantic, pydantic-settings
- SQLModel (SQLAlchemy) + psycopg 3, connecting directly to Supabase Postgres
- Alembic for database migrations
- pytest for tests, ruff for linting and formatting

## Commands

```bash
uv sync                          # install deps from uv.lock (run after pulling or editing pyproject.toml)
uv run fastapi dev app/main.py   # dev server: http://127.0.0.1:8000, docs at /docs
uv run pytest -v                 # tests
uv run ruff check .              # lint
uv run ruff format .             # format
uv add <pkg> / uv add --dev <pkg>

uv run alembic upgrade head                          # apply migrations to the database in .env
uv run alembic revision --autogenerate -m "add pool" # new migration from model changes
uv run alembic check                                 # fails if models and database differ
uv run alembic upgrade head --sql                    # print the SQL only (no database needed)
```

Run lint, format and tests before considering a change done.

## Layout

```
app/
  main.py          # creates the FastAPI app, includes routers
  core/config.py   # Settings (pydantic-settings), read from env / .env
  core/db.py       # engine + per-request session (SessionDep)
  routers/         # one file per API area (health.py, pools.py, ...)
  models/          # SQLModel tables and Pydantic schemas, one file per table
    _columns.py    # shared column helpers: utc_now(), string_enum()
    llm/           # the LLM job queue and quota tables (shared by producers and the worker)
    scraper/       # the scraper's internal tables (never served by the API)
migrations/        # Alembic: env.py, script.py.mako, versions/ (one file per migration)
alembic.ini        # Alembic settings (the DB URL comes from app settings, not here)
tests/             # pytest tests, mirror the app structure
```

Flat `app/` layout, not a `src/` package: imports are `from app.x import y`.
pytest finds `app` via `pythonpath = ["."]` in pyproject.toml.

## Conventions

- **Settings**: add new config as fields on `Settings` in `app/core/config.py`, read via
  `get_settings()`. Never read `os.environ` directly. Add every new variable to
  `.env.example` with a placeholder value. Secrets are `SecretStr`.
- **Database**: get a session in routes with a `session: SessionDep` parameter.
  The engine is created lazily in `get_engine()`, so importing the app never needs a DB.
- **DB settings** are `DB_HOST`, `DB_PORT`, `DB_DATABASE`, `DB_USER`, `DB_PASSWORD`
  (Supabase "Connect > Session pooler" values). Keep the `DB_` prefix: plain `USER`
  clashes with the shell's `USER` variable.
- **Routers**: create an `APIRouter` per area in `app/routers/`, include it in `app/main.py`.
- **Models**: one file per table in `app/models/`: a `XBase` with shared fields, the
  `X` table (`table=True`), and `XPublic` for responses. Add `XCreate` / `XUpdate`
  request models only for user-editable data. Scraper-owned tables get an `XImport`
  model instead and a `source_id` (the montreal.ca ID) so imports update existing rows.
  Import every new model module in `app/models/__init__.py`, or Alembic won't see it.
- **Internal tables** (`app/models/llm/`, `app/models/scraper/`): bookkeeping tables
  (the LLM job queue, quota usage, scrape targets, page snapshots) are a single table
  class each, with no `XPublic`. They are never exposed by the API; only the pool and
  schedule tables are.
- **Column types**: timestamps are `datetime` fields with UTC values from `utc_now()`
  (SQLModel stores them as timestamptz and rejects naive datetimes). Enums are
  `StrEnum`s stored as VARCHAR with `sa_type=string_enum(X)`, not native Postgres enums.
- **Migrations**: tables are created and changed only by Alembic migrations in
  `migrations/versions/`, never `SQLModel.metadata.create_all`. After changing a model,
  autogenerate a migration and read it before applying it: autogenerate misses some
  changes (e.g. renames). Every migration that creates a table also runs
  `ALTER TABLE <name> ENABLE ROW LEVEL SECURITY` (see Security below).
- **Tests**: tests that need a real database use the `requires_db` skip marker
  in `tests/test_db.py`, so the suite passes without DB credentials.
- Type hints on all functions; ruff config is in pyproject.toml (line length 100).

## Security and data access

- The backend connects to Postgres as the `postgres` role, which **bypasses Supabase
  Row Level Security**. Authorization (e.g. "users can only edit their own data") must
  be enforced in FastAPI code.
- Tables in the `public` schema can also be reached through Supabase's Data API with the
  publishable key. Enable RLS on every table and add no policies, so only this backend
  can read or write them.
- Auth plan (not built yet): the iOS app signs in with Supabase and sends
  `Authorization: Bearer <jwt>`; the backend verifies the JWT against the project's JWKS
  (`SUPABASE_JWKS_URL`) with PyJWT. Do not implement passwords or sessions here.
- Never commit `.env` or print secret values. `.env` holds the Supabase keys and DB password.

## Gotchas

- `.venv` is built for macOS; don't recreate or modify it from another OS.
- After changing `pyproject.toml` by hand, run `uv sync` so `uv.lock` is updated, and
  commit both.
- Use the Session pooler connection, not the direct one: the direct host is IPv6-only
  on Supabase's free tier.
