# Architecture

How the backend's parts fit together: the API, the scraper and the LLM worker.
This file is mirrored in the claude.ai project "Pool My Finger" as `backend/ARCHITECTURE.md`.
When either copy changes, update the other so they stay identical.

## Components

| Component | What it does | Where it runs |
|---|---|---|
| **API** (`app/`) | Serves pools and schedules to the iOS app (read-only), plus user-owned data and plan requests | Render free web service (tentative) |
| **Scraper** | Finds pool pages on montreal.ca, detects changes, creates LLM jobs, imports their results into the pool and schedule tables | GitHub Actions, on a schedule |
| **LLM worker** | Takes queued jobs from `llm_job`, calls the model within quota, writes the result back to the row | GitHub Actions (batch) and inside the API (interactive) |
| **Database** | Supabase Postgres. Holds the data *and* the job queue: components never call each other directly, they only read and write tables | Supabase free plan |

The LLM worker knows nothing about pools or plans. The scraper and the plan feature are
**producers**: they create jobs and later consume the results. The worker is the only
**consumer** of the queue. This is what lets one worker serve both features.

## The `llm_job` contract

The `llm_job` table is the only thing producers and the worker share.

- **Producers write**: `kind`, `budget`, `input` (everything the model needs, so the
  worker never reads a producer's tables), `priority`, `not_before`.
- **The worker writes**: `status`, `attempts`, `locked_until`, `model`, token counts,
  `result`, `last_error`, timestamps.
- **Dependency direction**: producers point to jobs, never the reverse
  (`page_snapshot.llm_job_id`, later `plan_request.llm_job_id`). `llm_job` has no
  foreign keys to producer tables.
- **Consumed results** are tracked on the producer's side (e.g. `page_snapshot.imported_at`).
- **Status lifecycle**: `queued → running → succeeded`, or back to `queued` with a later
  `not_before` on a retryable failure, or `dead` after `max_attempts`.
- **Claiming**: `SELECT ... FOR UPDATE SKIP LOCKED`, so any number of workers can run at
  once without taking the same job. A worker that dies leaves `locked_until` behind,
  and the job becomes claimable again when it expires.

### Job kinds

The worker is generic, but each kind needs its own prompt, model chain and response
schema. A registry in code maps `kind → (prompt builder, models to try, response schema)`.
Each producer registers its kinds; the worker looks them up.

The same prompt builder renders the prompt for the worker and for the user-facing
preview (see Privacy), so what the user sees is exactly what gets sent.

### Validation is split

- **The worker checks shape**: valid JSON matching the kind's schema. On failure it
  retries (cheap, invisible to producers).
- **The producer checks meaning**: e.g. sessions end after they start, a schedule didn't
  lose half its slots. On failure the producer can queue a new job asking for a
  stronger model, or flag it for review.

## Quota

`llm_quota_usage` has one row per `(budget, model, day)`. `day` is the date in
America/Los_Angeles because Gemini's daily limits reset at midnight Pacific time.

- Before each call, the worker reserves one request atomically
  (`UPDATE ... SET requests = requests + 1 WHERE requests < :limit RETURNING ...`).
  No row back means the budget is spent: the job waits in the queue.
- A rate-limit error (429) sets `blocked_until`, and the job is re-queued with a later
  `not_before`. Nothing is lost; it runs when quota is back.
- Limits live in settings, not code, because Google changes them.
- Each budget maps to its own Google project and API key (`scraper`, `plans`), since
  Gemini rate limits apply per project.

## Flows

### Scraper (batch, hourly)

1. **Discover** (weekly): crawl the montreal.ca places listing (swimming filter) and upsert a
   `scrape_target` per pool page. Pages that disappear get `is_listed = false`.
2. **Schedule**: select targets whose `next_check_at` has passed.
3. **Fetch and clean**: polite requests (rate-limited, honest User-Agent, robots.txt,
   conditional requests with ETag / Last-Modified), keep only the main content as text.
4. **Change check**: sha256 of the cleaned text. Same hash as last time means no model
   call: update `last_checked_at` and move `next_check_at` forward. A new hash creates a
   `page_snapshot` (or reuses an earlier identical one) and a job with
   `kind = extract_schedule`, `budget = scraper`.
5. **Import** (next run, or a step after the worker): for snapshots whose job succeeded
   and that aren't imported yet, validate the meaning, then replace that pool's schedule
   in one transaction and set `next_check_at`.

GitHub Actions: the scraper workflow runs on a cron schedule; the worker workflow uses
the `workflow_run` trigger so it starts as soon as a scraper run finishes. The repo is
public, so Actions minutes are free. Each run has a time budget, a `concurrency` group
so runs never overlap, and `workflow_dispatch` for manual runs. The regular database
activity also keeps the Supabase free project from being paused for inactivity.

### Plan generator (interactive)

1. The app asks for a **preview**: the API renders the exact prompt from the user's
   de-identified data and returns it, with the free-tier notice.
2. The user confirms. The API creates a job (`kind = generate_plan`, `budget = plans`)
   and records the consent.
3. The API runs the worker function on that job right away as a background task (a cron
   worker would make the user wait minutes). The app polls until the plan is ready.
4. If the call has to wait for quota, the job stays queued and the batch worker picks it
   up later; the app shows "your plan will be ready soon".

## Re-check policy (`next_check_at`)

Fetching is cheap and only changed pages cost model quota, so every listed pool gets at
least a weekly change check. On top of that:

- Known `valid_until`: check daily in the last few days before it (new seasons are often
  posted just before).
- No validity on the page: weekly.
- Outdoor pools, wading pools and splash pads off-season: monthly, then every 2-3 days
  from mid-May until a summer schedule appears.
- Repeated fetch failures back off using `consecutive_failures`.

Scope is every pool type on the listing: indoor, outdoor, wading pools and splash pads.
Pages may also say "schedule not specified" (link to another site), closed, or
paid/resident-only access; the import keeps these as a status and an access note
instead of failing.

## Privacy and the free tier

**Current stance (student project):** both budgets use Gemini's free tier. Google may use
free-tier prompts and responses to improve its products, and human reviewers may read
them. So:

- **Scraper**: sends only public montreal.ca pages. No concern.
- **Plans**: send only de-identified data: no name, email, user ID or exact location;
  only what the plan needs (e.g. swim history summaries, goals, availability).
- Before the first plan request, the app shows a notice explaining the above, and every
  request can show the exact prompt that will be sent (the preview step).
- Plan job `input` and `result` are cleared a few days after delivery, so the database
  doesn't keep health data longer than needed.

### Checklist: switching the plans budget to a paid tier

Keep this list current: when you build something that relies on the free-tier
assumption, add it here.

- [ ] Enable billing on the `plans` Google project; set its paid-tier limits in settings.
- [ ] Set a spending cap in Google Cloud for that project.
- [ ] Make sure the `plans` budget can never fall back to a free-tier key or project.
- [ ] Update the in-app notice and the privacy policy (paid usage isn't used to improve
      Google's products; check the current terms at switch time).
- [ ] Decide whether the per-request consent step stays (the prompt preview can stay as a
      transparency feature either way).
- [ ] Revisit the retention period for plan job `input` / `result`.
- [ ] Keep de-identification regardless of tier.

## Build order

Each step is one commit, and each commit is one feature of one component
(`db`, `llm`, `scraper`, `api`). Work that spans components is split into one commit per
component, in dependency order.

1. `db`: Alembic setup (no tables)
2. `llm`: `llm_job` and `llm_quota_usage` tables
3. `scraper`: `scrape_target` and `page_snapshot` tables
4. `scraper`: discovery crawler (listing → targets), tested against saved HTML
5. `scraper`: fetch, clean, hash, snapshot
6. `scraper`: `next_check_at` policy
7. `llm`: job queue (enqueue, claim, complete, retry), no model calls yet
8. `llm`: quota reservation
9. `llm`: kind registry and Gemini client with structured output (shape validation)
10. `scraper`: `extract_schedule` kind (prompt + schema) and job creation
11. `api`: pool and schedule tables (the contract with the iOS app)
12. `scraper`: import with meaning validation
13. `scraper` / `llm`: CLI entry points and GitHub Actions workflows (one commit each)
14. `scraper`: extraction eval set (saved pages + expected JSON)
15. `api`: admin status endpoint (queue depth, quota used, failures, stale pools)
16. `api` / `llm`: plan generator (preview, consent, job, background run)
