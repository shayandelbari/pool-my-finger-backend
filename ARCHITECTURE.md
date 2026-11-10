# Architecture

How the backend's parts fit together: the API, the scraper and the LLM worker.
This file is mirrored in the claude.ai project "Pool My Finger" as `backend/ARCHITECTURE.md`.
When either copy changes, update the other so they stay identical.

## Components

| Component | What it does | Where it runs |
|---|---|---|
| **API** (`app/`) | Serves pools and schedules to the iOS app (read-only), plus user-owned data and plan requests | Render free web service (tentative) |
| **Scraper** (`app/scraper/`) | Fetches the pool pages on montreal.ca, parses them, queues LLM jobs for the free text, imports the results into the catalog tables | GitHub Actions, on a schedule |
| **LLM worker** (`app/llm/`) | Takes queued jobs from `llm_job`, calls the model within quota, writes the result back to the row | GitHub Actions (batch) and inside the API (interactive) |
| **Database** | Supabase Postgres. Holds the data *and* the job queue: components never call each other directly, they only read and write tables | Supabase free plan |

The LLM worker knows nothing about pools or plans. The scraper and the plan feature are
**producers**: they create jobs and later consume the results. The worker is the only
**consumer** of the queue. This is what lets one worker serve both features.

## Data goals

The catalog must be **raw, valid and up to date**:

- **Facts, not interpretations.** Store what the page says, and compute anything that
  depends on today's date ("open now", "current period", "closed for the season") at read
  time. A stored `is_current` goes stale the day after it's written.
- **Traceable.** Every catalog row points to the `page_snapshot` it came from, and the
  snapshot keeps the raw HTML, so any value can be checked and re-parsed later.
- **Dates and times come only from machine-readable fields** (JSON-LD, `<time datetime>`,
  table cells), never from the model.
- **Model output is kept apart and labeled** (`source = llm`), with the original text next
  to it.
- **Unknown is not none.** "No schedule published" and "closed" are different facts;
  "access unknown" is not "free".
- **Freshness is visible.** `pool.last_verified_at` lets the app say "verified 2 days ago"
  and link to montreal.ca.

## Data source: montreal.ca

Scope: indoor (`PISI`) and outdoor (`PIEX`) pools only, 103 pages as of November 2026
(a fitness app: wading pools and splash pads are out of scope).

### robots.txt rules

montreal.ca's robots.txt applies to every bot (`User-Agent: *`). The rule that matters:

```
Disallow: /*?*mtl_*
```

It blocks any URL with `mtl_` in its query, which includes the filtered listing
(`/en/places?mtl_content.lieux.type.code=PISI,PIEX`). **The scraper never fetches the
listing.** Pool pages (`/en/places/<slug>`) have no query and are allowed. There is no
sitemap yet (robots.txt says one is pending).

- The HTTP client checks robots.txt before every request, so a future rule change stops the
  scraper on its own. Python's `urllib.robotparser` doesn't support `*` wildcards; use a
  parser that does (e.g. `protego`).
- Honest User-Agent: `PoolMyFinger/<version> (+https://github.com/shayandelbari/pool-my-finger-backend)`.
- Polite pace: one request every few seconds, conditional requests (ETag / Last-Modified).

### Discovery: a seed list

The pool list lives in the repo as `app/scraper/seeds/pools.json` (slug, URL, name).
It was built once from listing pages saved by a person in a browser (robots.txt governs
bots, not people) with a one-off extraction script. Discovery loads the seed file into
`scrape_target`.

- **A pool stops operating**: its page returns 404/410 (target marked inactive), or the
  page shows a closure notice, or it's removed from the seed list.
- **New pools** (rare): add them to the seed list in a reviewed commit. Later, an optional
  check against the city's open data ("Piscines municipales", CC-BY 4.0) can flag
  possible new pools.

## Anatomy of a pool page

Each page holds its data in three places:

| Source | What it gives | Reliability |
|---|---|---|
| **JSON-LD** (`<script type="application/ld+json">`, schema.org `LocalBusiness`) | Name, address, coordinates, phone, image, **building opening hours** with `validFrom` / `validThrough` | Structured; the most reliable source for dates |
| **Analytics script** (`var id`, `sections`, `emitter`) | Page ID, type code (`PISI` / `PIEX`), borough code and name (`RDPPAT`, `LSL`, ...) | Structured |
| **HTML** | Activity schedules ("Open swim" cards), status line and alerts, description, fees, rules | Semi-structured tables plus free text |

### Activity schedules (the swim times)

- One `div.wrapper-complex` per **period**, all present in the HTML. The Previous / Next
  buttons only toggle `d-none` between siblings, so no JavaScript is needed to read them.
- Period dates are machine-readable: `<time datetime="2026-08-31T00:00:00-0400">`.
  Labels vary ("Schedule for the period", "Regular schedule", "Summer schedule") and are
  display text only.
- Each period has **audience groups** (`h3`): "For everyone", "For families",
  "For adults (Ages 16 and over)", "For children (Ages 9 and under)",
  "For lane swimming". Each group is a table of weekday → one or more time ranges.
- A **cancelled slot** has class `text-danger-reversed` and the text "- Cancelled". The
  page gives the weekday only, not the date.
- Gaps between periods (e.g. Aug 24 to Sep 11) mean "no schedule published", not "closed".

### Building opening hours (JSON-LD)

- Indoor pools: one entry per weekday, usually with no validity dates.
- Outdoor pools: seasonal entries (pre-season, summer, end-of-season), each with dates.
  The visible HTML can be wrong (one "End-of-season" card had no dates); trust the JSON-LD.
- `opens: 00:00, closes: 00:00` over a date range is schema.org for **closed** during it.
- Missing hours ("Not specified") doesn't mean the pool isn't running: Pierre-Lorange has
  no hours but has swim schedules.

### Pool patterns seen in the samples

| Pattern | Example | What's on the page |
|---|---|---|
| Swim times published | Rivière-des-Prairies, Père-Marquette, Pierre-Lorange | Activity periods (+ usually hours) |
| The season is the swim time | Hans-Selye (outdoor) | Seasonal hours only; "open to everyone, free of charge" |
| Schedule published elsewhere | Aquadôme | No times; "Visit inscriptionsaquadome.ca"; a Fees section |
| Temporarily closed | Hartenstein | Alert box: "Closed for renovation" |
| Closed, only the text says so | Père-Marquette | Full schedule and "Opened today", but the description says it's closed for renovations |
| Off season, stale text | Natatorium | JSON-LD closed range; description still talks about "Summer 2020" |

### Free text the parser can't judge

Description, fees, alerts and notes need reading, not parsing:

- Closure notices hidden in the description (Père-Marquette).
- Access: "free of charge" vs a Fees section with resident (Accès-services card) and
  non-resident prices.
- Lane availability written as prose ("Three lanes ... Monday 10 to 11:55 a.m.").
  The source can contain errors (Pierre-Lorange lists Tuesday twice): keep the text and
  flag it, never silently "fix" it.
- Notes in French on English pages ("Fermeture à 22 h 30 lorsque l'aréna est fermé").
- Stale notes ("Summer 2020").

This is the LLM's job, and only this: a few hundred tokens of free text per pool.

## The `llm_job` contract

The `llm_job` table is the only thing producers and the worker share.

- **Producers write**: `kind`, `budget`, `input` (everything the model needs, so the
  worker never reads a producer's tables), `priority`, `not_before`.
- **The worker writes**: `status`, `attempts`, `locked_until`, `model`, token counts,
  `result`, `last_error`, timestamps.
- **Dependency direction**: producers point to jobs, never the reverse
  (`page_snapshot.llm_job_id`, later `plan_request.llm_job_id`). `llm_job` has no
  foreign keys to producer tables.
- **Consumed results** are tracked on the producer's side (`page_snapshot.imported_at`).
- **Status lifecycle**: `queued → running → succeeded`, or back to `queued` with a later
  `not_before` on a retryable failure, or `dead` after `max_attempts`.
- **Claiming**: `SELECT ... FOR UPDATE SKIP LOCKED`, so any number of workers can run at
  once without taking the same job. A worker that dies leaves `locked_until` behind,
  and the job becomes claimable again when it expires.

### Job kinds

The worker is generic, but each kind needs its own prompt, model chain and response
schema. A registry in code maps `kind → (prompt builder, models to try, response schema)`.
Producers define their kinds; a small wiring module (`app/kinds.py`) imports them so the
worker can find them, and `app/llm` never imports a producer.

- `extract_pool_notes` (scraper): free-text sections → closure notice, access and fees,
  external schedule URL, lane availability, flagged notes.
- `generate_plan` (plan feature, later).

The same prompt builder renders the prompt for the worker and for the user-facing
preview (see Privacy), so what the user sees is exactly what gets sent.

### Validation is split

- **The worker checks shape**: valid JSON matching the kind's schema. On failure it
  retries (cheap, invisible to producers).
- **The producer checks meaning**: e.g. lane times fall inside the pool's swim periods,
  a closure notice quotes the source text. On failure the producer can queue a new job
  asking for a stronger model, or flag it for review.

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

1. **Seed**: load `seeds/pools.json` into `scrape_target` (new targets are due right away).
2. **Schedule**: select active targets whose `next_check_at` has passed.
3. **Fetch**: polite request (robots.txt, User-Agent, rate limit, conditional request).
   404/410 marks the target inactive.
4. **Parse**: the page parser turns the HTML into a typed `ParsedPool` (JSON-LD details,
   opening hours, activity periods and slots, status alert, free-text sections). Pure
   code, no model.
5. **Two fingerprints** (sha256), so nothing changes because the page said "Opened today":
   - **data fingerprint** over the parsed structured data. Changed → import again.
   - **notes fingerprint** over the free-text sections. Changed → queue an
     `extract_pool_notes` job (`budget = scraper`).
   A new combination creates a `page_snapshot` (with the raw HTML); an identical one only
   updates `last_seen_at`.
6. **Import**: replace that pool's catalog rows in one transaction from the newest
   snapshot (structured data right away; notes once their job has succeeded), validate
   meaning, set `pool.last_verified_at` and `next_check_at`.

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

Fetching is cheap (103 pages, conditional requests) and only changed free text costs
model quota, so checks are frequent enough to keep cancellations current:

- Pools with published schedules or in season: **daily**.
- Known `valid_until`: also check on the day after it ends.
- Outdoor pools off-season: weekly, then daily from mid-May until summer hours appear.
- Repeated fetch failures back off using `consecutive_failures`.

## Catalog data model (draft)

Reviewed against the UML v5 catalog ("Original domain model" tab) and the sample pages.
The UML will be updated to match; until then this section is the reference.

| Table | Key fields | Notes |
|---|---|---|
| `region` | `code` «unique» (`RDPPAT`), `name` | Was `Borough` / `Region`. Code from the page. |
| `pool` | `source_id` «unique» (slug), `source_url`, `name`, `pool_type` (`PISI` / `PIEX`), `region_id`, `street_address`, `postal_code`, `latitude`, `longitude`, `phone`, `image_url`, `access` (`free` / `paid` / `unknown`), `fees_note`, `external_schedule_url`, `closure_notice`, `closure_source`, `last_verified_at`, `source_snapshot_id` | No scraping bookkeeping (that's `scrape_target`). No stored status: "open now" is computed. |
| `opening_hours` | `pool_id`, `weekday?`, `opens`, `closes`, `valid_from?`, `valid_until?`, `is_closed` | Building hours from JSON-LD. `is_closed` = the 00:00/00:00 marker. |
| `swim_period` | `pool_id`, `activity` ("Open swim"), `label` (raw), `valid_from`, `valid_until?`, `source_snapshot_id` | Was `Schedule`. No `is_current` / `end_date_known`: computed / `NULL`. |
| `swim_slot` | `period_id`, `weekday`, `start_time`, `end_time`, `audience_label` (raw), `audience` (`everyone` / `adults` / `families` / `children` / `lane_swimming` / `other`), `min_age?`, `max_age?`, `is_cancelled`, `lane_count?`, `source` (`page` / `llm`) | Was `TimeBlock` / `FreeSwimSlot`. Lane prose becomes `lane_swimming` slots with `source = llm`. |
| `pool_note` | `pool_id`, `kind` (`closure` / `lanes` / `access` / `hours` / `general`), `text` (original), `language`, `possibly_stale`, `needs_review`, `llm_job_id` | Model output, always with the original text. |

Times are Montreal wall-clock (`time` + `date`, no time zone); the API combines them with
`America/Montreal` when it needs instants. `ScheduleException` is left out until a page
shows a dated exception: cancellations are a slot flag, closed ranges are
`opening_hours.is_closed`, and holiday notes are `pool_note`s.

## Privacy and the free tier

**Current stance (student project):** both budgets use Gemini's free tier. Google may use
free-tier prompts and responses to improve its products, and human reviewers may read
them. So:

- **Scraper**: sends only public montreal.ca text. No concern.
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

**Done**

1. `db`: Alembic setup
2. `llm`: `llm_job` and `llm_quota_usage` tables
3. `scraper`: `scrape_target` and `page_snapshot` tables

**Phase A: real data, no AI**

4. `scraper`: seed list (`seeds/pools.json` + extraction script) and seed loader;
   rename `is_listed` to `is_active`
5. `scraper`: polite HTTP client (robots.txt with wildcards, User-Agent, rate limit,
   conditional requests)
6. `scraper`: page parser → `ParsedPool`, tested against saved pages in `tests/fixtures/`
7. `scraper`: snapshot step (fetch, parse, two fingerprints, raw HTML kept)
8. `api`: catalog tables (`region`, `pool`, `opening_hours`, `swim_period`, `swim_slot`,
   `pool_note`): the contract with the iOS app
9. `scraper`: import of structured data + `next_check_at` policy

*Milestone: real schedules for all 103 pools, without any model calls.*

**Phase B: LLM worker**

10. `llm`: kind registry + settings (API keys and limits per budget)
11. `llm`: queue operations (enqueue, claim, complete, retry), DB tests in rolled-back
    transactions
12. `llm`: quota reservation and 429 blocking
13. `llm`: client interface, `FakeClient`, `GeminiClient`
14. `llm`: `run_job` + `run_batch` + CLI

**Phase C: notes and automation**

15. `scraper`: `extract_pool_notes` kind (schema + prompt) and job creation on notes changes
16. `scraper`: import of notes (closure, access, lanes) with meaning validation
17. `scraper`: GitHub Actions workflow
18. `llm`: GitHub Actions workflow (`workflow_run` after the scraper)

**Phase D: polish**

19. `scraper`: evaluation set for notes extraction (saved pages + expected JSON + score)
20. `api`: admin status endpoint (queue depth, quota used, failures, stale pools)
21. `scraper`: optional new-pool check against the city's open data

**Later**: plan generator (`api` / `llm`: preview, consent, job, background run).
