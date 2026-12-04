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

**Read `ARCHITECTURE.md`** before working on the scraper or the LLM worker: it covers
the components, the `llm_job` contract, quota, the privacy stance and the build order.

## Workflow

- **One feature of one component at a time.** Each piece of work is one feature of one
  component (`db`, `llm`, `scraper`, `api`), reviewed and committed on its own. Work that
  spans components is split into one commit per component, in dependency order. The owner reviews every change with `git diff` before committing, so keep
  the diff limited to the current feature: no unrelated edits, refactors or formatting.
- **Every feature ships with tests**, in the same commit.
- **Every model change is documented and reasoned** in `docs/model-changes.md`, in the
  same commit as the change: what changed, why, the migration ID, and what it means for
  existing data. Update `docs/contract/domain-model.md` when the model is affected (it's
  the only UML; the draw.io copies are retired).
- **The shared API contract is `docs/contract/`**: `domain-model.md` (entities),
  `api-contract.md` (conventions, every route, its request and response DTOs, error codes)
  and, once route stubs exist, `openapi.json` (generated from the code, never hand-edited).
  Read `api-contract.md` before adding or changing a route or a request/response model, and
  update it in the same commit. It changes only through a pull request reviewed by both
  teams; the iOS repo keeps no copy and reads it here. Status: **draft, not reviewed yet**.
- Don't commit; leave changes in the working tree for review.
- **Do not create or edit gitignored files (such as `.env`) without asking first.**
  They don't show up in `git diff`, so changes there can't be reviewed.

## Stack

- Python 3.14, managed with **uv** (never use `pip` or create venvs by hand)
- FastAPI (`fastapi[standard]`), Pydantic, pydantic-settings
- SQLModel (SQLAlchemy) + psycopg 3, connecting directly to Supabase Postgres
- Alembic for database migrations
- httpx for outgoing HTTP (montreal.ca, the Gemini REST API), beautifulsoup4 for HTML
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

uv run python -m app.scraper discover                # make scrape targets match the seed list
uv run python -m app.scraper check --limit 5         # fetch + parse due pages (talks to montreal.ca)
uv run python -m app.scraper import                  # copy changed pages into the catalog tables
uv run python -m app.llm work --minutes 8            # run queued model jobs (needs a Gemini key)
uv run python -m app.llm status                      # queue depth and today's quota use
uv run python -m app.calendar retry                   # retry queued Google Calendar writes
uv run python -m app.calendar sync                    # read events users deleted or moved
uv run python -m app.scraper build-seeds tests/fixtures/montreal/listing/*.html  # rebuild seeds
```

Run lint, format and tests before considering a change done.

## Layout

```
app/
  main.py          # creates the FastAPI app, includes routers
  core/config.py   # Settings (pydantic-settings), read from env / .env
  core/db.py       # engine + per-request session (SessionDep)
  core/tokens.py   # verifies Supabase access tokens (pure: no FastAPI)
  core/auth.py     # current user from the Bearer token (CurrentUserDep)
  routers/         # one file per API area (health.py, me.py, pools.py, ...)
  models/          # SQLModel tables and Pydantic schemas, one file per table
    _columns.py    # shared column helpers: utc_now(), string_enum()
    llm/           # the LLM job queue and quota tables (shared by producers and the worker)
    scraper/       # the scraper's internal tables (never served by the API)
  kinds.py         # wiring: imports each producer so its LLM job kinds get registered
  scraper/         # the scraper component (module map in its __init__.py)
    seeds/pools.json  # the pool pages to watch (built from saved listing pages)
    parsing/       # pool page HTML -> ParsedPool (pure; one module per part of the page)
  llm/             # the LLM worker component (module map in its __init__.py)
migrations/        # Alembic: env.py, script.py.mako, versions/ (one file per migration)
alembic.ini        # Alembic settings (the DB URL comes from app settings, not here)
docs/              # model-changes.md (reasoned log of model changes)
  contract/        # the shared API contract: domain-model.md (the UML as text), api-contract.md
tests/             # pytest tests, mirror the app structure
  conftest.py      # session (in-memory SQLite) and db_session (Postgres, rolled back)
  fixtures/montreal/  # saved montreal.ca pages (listing/, pools/) and its robots.txt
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
  Routes stay thin: read input, call a service function, return its result.
- **Components** (`app/scraper/`, later `app/llm/`) are split so an admin panel can be
  added without refactoring:
  - `service.py`: the entry points. The CLI, API routes and a future admin panel all call
    these, never the internals. They take a session and don't commit; the caller does.
  - `store.py`: every database read and write of the component.
  - Pure modules (parsing, planning, status rules): no database or network imports, so
    they're unit-tested without a DB.
  - Health: each component has a status function returning a Pydantic report, served by
    `/health/<component>` (503 when degraded) and reusable by an admin panel.
  - The one exception to "services don't commit" is the LLM worker (`app/llm/worker.py`):
    a claim or quota reservation must be committed before the slow model call starts.
  - `app/llm` never imports a producer. A producer registers its job kind in its own
    module and gets one import line in `app/kinds.py`.
- **Models**: one file per table in `app/models/`: a `XBase` with shared fields, the
  `X` table (`table=True`), and `XPublic` for responses. Add `XCreate` / `XUpdate`
  request models only for user-editable data. Scraper-owned tables get an `XImport`
  model instead and a `source_id` (the montreal.ca ID) so imports update existing rows.
  Import every new model module in `app/models/__init__.py`, or Alembic won't see it.
- **Catalog rows keep their ids** (decided 2026-11-21; the import still replaces rows
  until the backlog row "Keep slot ids stable across imports" is built): users'
  scheduled swims point at `swim_slot` by foreign key, so the import reconciles instead
  of deleting and reinserting. Periods and slots are matched on their natural key (a
  unique constraint on the existing columns, not an extra id column), updated in place,
  inserted when new, and given `removed_at` when the page drops them. A row a scheduled
  swim points at is never deleted.
- **A scheduled swim's status is computed, never stored**: one pure function turns the
  slot's current state (cancelled for that date, removed, pool closed, partial closure)
  into the status the API returns. Only notifications are written, by a separate run.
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
- **Tests**: database logic is tested with the `session` fixture (`tests/conftest.py`): a
  fresh in-memory SQLite database with every table created, so these tests always run,
  with no credentials. Use `db_session` plus the `requires_db` marker (`tests/test_db.py`)
  only for what needs real Postgres (row locks, the migrations check); it runs in a
  transaction that's rolled back. Tests never use the network: pages come from
  `tests/fixtures/`, HTTP is faked with `httpx.MockTransport`, the model with `FakeClient`.
  Pass `now` (and `clock` / `sleep`) into code that depends on time instead of patching it.
- Type hints on all functions; ruff config is in pyproject.toml (line length 100).

## Security and data access

- The backend connects to Postgres as the `postgres` role, which **bypasses Supabase
  Row Level Security**. Authorization (e.g. "users can only edit their own data") must
  be enforced in FastAPI code.
- Tables in the `public` schema can also be reached through Supabase's Data API with the
  publishable key. Enable RLS on every table and add no policies, so only this backend
  can read or write them.
- **Auth**: the iOS app signs in with Supabase and sends `Authorization: Bearer <jwt>`.
  `app/core/tokens.py` verifies the token locally with PyJWT against the project's JWKS
  (ES256 only, never HS256; checks `exp`, `iss` = `SUPABASE_URL/auth/v1`,
  `aud` = `authenticated`). Protected routes take `user: CurrentUserDep`
  (`app/core/auth.py`) and use `user.id` (the Supabase user ID, `sub`) to filter
  user-owned data. Tests override `get_token_verifier` with a key pair made in the test
  (`tests/jwt_helpers.py`), so they never fetch the real JWKS. Do not implement passwords
  or sessions here.
- Never commit `.env` or print secret values. `.env` holds the Supabase keys and DB password.

## Gotchas

- `.venv` is built for macOS; don't recreate or modify it from another OS.
- After changing `pyproject.toml` by hand, run `uv sync` so `uv.lock` is updated, and
  commit both.
- Use the Session pooler connection, not the direct one: the direct host is IPv6-only
  on Supabase's free tier.
