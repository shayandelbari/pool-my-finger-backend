# Architecture

How the backend's parts fit together: the API, the scraper and the LLM worker.
This file is mirrored in the claude.ai project "Pool My Finger" as `backend/ARCHITECTURE.md`.
When either copy changes, update the other so they stay identical.

## Components

| Component | What it does | Where it runs |
|---|---|---|
| **API** (`app/`) | Serves pools and schedules to the iOS app (read-only), plus user-owned data | Render free web service (tentative) |
| **Scraper** (`app/scraper/`) | Fetches the pool pages on montreal.ca, parses them, queues LLM jobs for the free text, imports the results into the catalog tables | GitHub Actions, on a schedule |
| **LLM worker** (`app/llm/`) | Takes queued jobs from `llm_job`, calls the model within quota, writes the result back to the row | GitHub Actions, after each scraper run |
| **Database** | Supabase Postgres. Holds the data *and* the job queue: components never call each other directly, they only read and write tables | Supabase free plan |

The LLM worker knows nothing about pools. The scraper is a **producer**: it creates jobs
and later consumes the results. The worker is the only **consumer** of the queue, so
another feature that needs a model can add its own job kind without changing the worker.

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
  scraper on its own. Python's `urllib.robotparser` doesn't support `*` wildcards, so
  `app/scraper/robots.py` is a small matcher that does (RFC 9309: longest rule wins),
  tested against the site's real robots.txt.
- A robots.txt refusal, an unreadable robots.txt or a 429 stops the whole run with a
  non-zero exit code. Redirects are reported, not followed: a moved page means the seed
  list needs a person to update it.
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
  (`page_snapshot.llm_job_id`). `llm_job` has no foreign keys to producer tables.
- **Consumed results** are tracked on the producer's side (`page_snapshot.imported_at`).
- **Status lifecycle**: `queued → running → succeeded`, or back to `queued` with a later
  `not_before` on a retryable failure, or `dead` after `max_attempts`.
- **Claiming**: `SELECT ... FOR UPDATE SKIP LOCKED`, so any number of workers can run at
  once without taking the same job. A worker that dies leaves `locked_until` behind,
  and the job becomes claimable again when it expires.

### Job kinds

The worker is generic, but each kind needs its own prompt, response schema and
(optionally) model chain. A registry (`app/llm/kinds.py`) maps
`kind → (prompt builder, response model, models to try)`. Producers register their kinds
when their module is imported; `app/kinds.py` lists those modules, so `app/llm` never
imports a producer.

- `extract_pool_notes` (scraper, `app/scraper/notes.py`): free-text sections and alerts →
  whole-pool closure quote, partial closures (and whether each affects lane swimming:
  yes / no / unclear), access and fees, external schedule URL, lane times, other notes.
  `NOTES_VERSION` (kept in each job's input) goes up when the instructions or the answer
  change; a page read by older instructions is read again at its next check, and the
  catalog keeps the old reading until the new job has succeeded.

### How a job runs

`worker.run_job` takes a claimed job and:

1. builds the prompt (an unknown kind or unusable input buries the job);
2. reserves one request on the first model in the chain that has quota left today;
3. calls the model. The Gemini client uses the REST API directly with `httpx`: one
   endpoint, no SDK dependency, and every failure path is testable with a fake transport.
   The request asks for JSON; the schema itself is in the prompt;
4. validates the answer against the kind's response model and stores it in `result`.

What happens on failure depends on whose fault it is:

| Situation | What the worker does |
|---|---|
| Answer in the wrong shape, timeout, 5xx | Retry later (uses an attempt). Each retry starts one model further up the chain. |
| Bad request, blocked answer | Bury the job (`dead`). |
| 429 from the API | Block that model for this budget (until the daily reset, or the time the API gave) and try the next model. |
| No quota left, no API key, bad key or model name | Put the job back **without** using an attempt, and pause that budget for the rest of the batch. |

The worker commits as it goes (after a claim, after a reservation, after the outcome):
those must be visible to other workers before a slow model call starts.

### Validation is split

- **The worker checks shape**: valid JSON matching the kind's response model.
- **The producer checks meaning.** For pool notes, every claim comes with a quote copied
  from the page; `notes.check_meaning` drops any claim whose quote isn't in the page
  text, any schedule link that isn't on the page, and impossible or repeated lane slots.
  This is the defence against an invented fact. Dates never come from the model.

## Quota

`llm_quota_usage` has one row per `(budget, model, day)`. `day` is the date in
America/Los_Angeles because Gemini's daily limits reset at midnight Pacific time.

- Before each call, the worker reserves one request atomically
  (`UPDATE ... SET requests = requests + 1 WHERE requests < :limit RETURNING ...`).
  No row back means the budget is spent: the job waits in the queue.
- A rate-limit error (429) sets `blocked_until`, and the job is re-queued with a later
  `not_before`. Nothing is lost; it runs when quota is back.
- Limits and model names live in settings (`LLM_MODELS`, `LLM_DAILY_REQUESTS`), not code,
  because Google changes them. The defaults are guesses: check AI Studio for the real ones.
- Each budget maps to its own Google project and API key, since Gemini rate limits apply
  per project. The only budget is `scraper` (`GEMINI_API_KEY_SCRAPER`). A budget without
  a key keeps its jobs queued.

## Flows

### Scraper (batch)

Three commands, each safe to run again at any time (`python -m app.scraper ...`):

1. **`discover`**: load `seeds/pools.json` into `scrape_target` (new targets are due at once).
2. **`check`**: for every active target whose `next_check_at` has passed:
   - **Fetch** politely (robots.txt, User-Agent, pacing, conditional request). 404/410
     marks the target inactive; other failures are recorded and retried with a growing wait.
   - **Parse** the page into a typed `ParsedPool` (`app/scraper/parsing/`): JSON-LD
     details and hours, every timetable period and slot, alerts, free-text sections.
     Pure code, no model.
   - **Fingerprint**, so nothing changes because the page said "Opened today":
     `data_hash` over the structured data, `notes_hash` over the free text, and
     `content_hash` over both. A new `content_hash` creates a `page_snapshot` (raw HTML,
     parsed data, parser version); a known one only updates `last_seen_at`.
   - **Queue** an `extract_pool_notes` job if this version's free text hasn't been read
     yet. Versions with the same `notes_hash` share one job.
   - A page that is unchanged refreshes `pool.last_verified_at`.
3. **`import`**: for every pool whose catalog rows don't match its target's current
   snapshot: validate (`validate.py`), then reconcile that pool's rows with the page
   inside a savepoint (see "Who writes what" below).
   A page that fails validation, or lost more than half its timetable without announcing
   a closure, is **held**: the reason goes in `page_snapshot.import_error`, the old data
   stays, and health reports it. `import --force <source_id>` imports a held page after a
   person has looked at it. Then, for pools whose notes job has succeeded, the notes are
   checked against the page text and applied (access, fees, schedule link,
   description-based closure, `pool_note` rows, lane times as `lanes` = yes on the
   timetable slots they match, or as their own `swim_slot` with `source = llm`).

`PARSER_VERSION` goes up when parsing rules change. A snapshot parsed by an older version
is fetched in full once (no conditional request), so it gets parsed again.

### Scheduled runs (GitHub Actions)

Workflows in `.github/workflows/`:

| Workflow | When | What |
|---|---|---|
| `ci.yml` | Every push and pull request | `ruff format --check`, `ruff check`, `pytest`. No secrets, so database tests skip. |
| `scraper.yml` | Every hour at minute 17, and by hand | `discover`, `check --minutes 20`, then `import` (also after a check that stopped early, so fetched pages aren't wasted) |
| `llm-worker.yml` | After each scraper run (`workflow_run`), daily at 08:11 UTC (after Gemini's midnight-Pacific reset), and by hand | `work --minutes 12`, then `status` |
| `deploy.yml` | After `ci.yml` passes on a push to `master` (`workflow_run`), and by hand | `flyctl deploy --remote-only`; Fly's `release_command` migrates the production database before the new version goes live. Skipped when a newer commit is already on `master`. |

The notes of a changed page reach the catalog at the next scraper run's `import`, within
the hour. Each workflow has a `concurrency` group so two runs never overlap, a time
budget, and `workflow_dispatch` for manual runs. The hourly database activity also keeps
the Supabase free project from being paused for inactivity.

**The scheduled workflows check the database first.** They run `master`'s code, but the
production database is only migrated by the deploy, a few minutes later (or never, if
the deploy fails). Each one starts with `python -m app.core.schema`: while the database
isn't at the code's Alembic heads, the run skips its other steps and leaves a "Run
skipped" warning that says which revision each side is at. The overdue check in
`/health/scraper` shows skips that last. (On 2026-12-07 the import failed on the missing
`swim_slot.lanes`: nothing deployed `master` after the migrations merged.)

Things that come with GitHub's scheduler:

- Scheduled and `workflow_run` workflows run only from the **default branch** (`master`).
- Scheduled runs are free on public repositories. GitHub pauses them after 60 days
  without a commit to the repository; the overdue check in `/health/scraper` shows it.
- Start times drift by a few minutes when GitHub is busy, which is why the cron avoids
  minute 0, and why "overdue" allows three missed runs.
- Secrets (repository Settings > Secrets and variables > Actions): `DB_HOST`, `DB_USER`,
  `DB_PASSWORD` (the Supabase **session pooler**, the same values as `.env`; the direct
  host is IPv6-only and runners use IPv4), `GEMINI_API_KEY_SCRAPER` for the worker, and
  `FLY_API_TOKEN` for the deploy (`fly tokens create deploy -a flowt`).

## Re-check policy (`next_check_at`)

montreal.ca sends no `ETag` or `Last-Modified` (none of the 103 pages, checked on
2026-11-18), so every check downloads the whole page. That is still cheap: about 5
minutes for all 103 pages at one every 3 seconds, and only changed free text costs
model quota. Closures and cancellations can come and go within a day (Claude-Robillard
was closed for two and a half days), so checks are frequent (`app/scraper/policy.py`):

- **Every 6 hours** by default: indoor pools, and outdoor pools with a schedule that is
  running or upcoming. About 400 requests a day.
- Outdoor pools with nothing running or upcoming (no open hours or period that hasn't
  ended): **weekly**, except from May 10 to June 30, when summer hours get posted: daily.
- After a failed check: 6 hours, then 12, 24, 48, then every 3 days.

"Today" is the date in Montreal, not in UTC. The scheduled run (see "Scheduled runs")
starts every hour and checks whatever is due, so a page is checked at most an hour
after its time. `/health/scraper` reports a page as **overdue** once it is 3 hours past
its check time: that is three missed runs, so the schedule has stopped or can't keep up.

## Catalog data model

Built by Edward (`app/models/pool/`, migration `6c113802097f`) from the design below,
which was reviewed against the UML and the sample pages. The models are the reference
now; `docs/model-changes.md` has the reasoning for every change.

| Table | Key fields | Notes |
|---|---|---|
| `region` | `code` «unique» (`RDPPAT`), `name` | Was `Borough` / `Region`. Code from the page. |
| `pool` | `source_id` «unique» (slug), `source_url`, `name`, `pool_type` (`PISI` / `PIEX`), `region_id`, `street_address`, `postal_code`, `latitude`, `longitude`, `phone`, `image_url`, `access` (`free` / `paid` / `unknown`), `fees_note`, `external_schedule_url`, `closure_notice`, `closure_source`, `last_verified_at`, `source_snapshot_id` | No scraping bookkeeping (that's `scrape_target`). No stored status: "open now" is computed. |
| `opening_hours` | `pool_id`, `weekday?`, `opens`, `closes`, `valid_from?`, `valid_until?`, `is_closed` | Building hours from JSON-LD. `is_closed` = the 00:00/00:00 marker. |
| `swim_period` | `pool_id`, `activity` ("Open swim"), `label` (raw), `valid_from`, `valid_until?`, `source_snapshot_id`, `removed_at?` | Was `Schedule`. No `is_current` / `end_date_known`: computed / `NULL`. |
| `swim_slot` | `period_id`, `weekday`, `start_time`, `end_time`, `audience_label` (raw), `audience` (`everyone` / `adults` / `families` / `children` / `seniors` / `other`), `min_age?`, `max_age?`, `is_cancelled`, `lanes` (`yes` / `no` / `unknown`), `lane_count?`, `lanes_from_notes`, `source` (`page` / `llm`), `notice?`, `removed_at?` | Was `TimeBlock` / `FreeSwimSlot`. Lane swimming is `lanes`, not an audience: lane prose marks the slot it matches, or becomes its own slot with `source = llm`. |
| `pool_note` | `pool_id`, `kind` (`closure` / `partial_closure` / `lanes` / `access` / `hours` / `general`), `text` (original), `language`, `possibly_stale`, `needs_review`, `llm_job_id` | Model output, always with the original text. |

Times are Montreal wall-clock (`time` + `date`, no time zone); the API combines them with
`America/Montreal` when it needs instants. `ScheduleException` is left out until a page
shows a dated exception: cancellations are a slot flag, closed ranges are
`opening_hours.is_closed`, and holiday notes are `pool_note`s.

### Reading the data (rules for the API's read routes)

The catalog stores what the page says; these rules turn it into "can I swim there on
this date". They belong in the read routes, not in the import, so they can change
without re-scraping.

- **Only rows with `removed_at IS NULL` are the current timetable.** A removed slot is
  kept so a planned swim that points at it can say "no longer on the schedule".
- **Periods that have ended are kept** (the page still lists them). Filter by
  `valid_from <= date <= valid_until`.
- **A cancelled slot is cancelled for one occurrence: the first one after the pool's
  `last_verified_at`.** The page marks a weekly row " - Cancelled" without saying which
  week. From how the city uses the mark (Shayan, Nov 18): it means the next occurrence,
  and a mark that is still there after that occurrence has passed means the following
  one is cancelled too. Every check re-reads the page and every import rewrites each
  slot's flag from it, so a slot is flagged only if the latest check still saw the mark, and
  `last_verified_at` is when that check happened. Examples, for a Wednesday slot:
  - Checked Tuesday with the mark: Wednesday is cancelled.
  - Checked Thursday, mark still there: next Wednesday is cancelled (it is ongoing).
  - Checked Thursday, mark gone: the import clears it; nothing is cancelled.
  - No check since Tuesday (the scheduler stopped): only that Wednesday is shown as
    cancelled; once it has passed, the app claims nothing. Less known, less shown.

  If the city removes a mark a day late, a check in between briefly marks the next week
  too, until the next check (within 6 hours). Week-by-week periods (Claude-Robillard)
  date their cancellations exactly, and the rule gives the same answer for them.
- **`swim_slot.notice`** is shown as a small flag on the slot ("may be affected"), with
  the city's sentence one tap away. It never hides the slot.
- **"Open now"** is computed from `opening_hours` (with `is_closed` ranges) and the
  closure fields, never stored.

Who writes what in the catalog:

- **Structured import** (from the parser): everything except the fields below. It
  replaces a pool's `opening_hours`, and **reconciles** its `swim_period` and page
  `swim_slot` rows, because planned swims point at slots by id:
  - Timetable cards with the same activity, label and start date are one period
    (Bourbonnière splits one timetable over a card per audience).
  - A period is matched on (pool, activity, label, start date), a slot on (period,
    weekday, start, end, audience label, source): both are unique keys.
  - A matched row is updated in place (end date; audience, ages, cancelled flag, lane
    count), a new one is inserted, and one the page no longer lists gets `removed_at`
    (a removed period's slots too). A row that comes back has `removed_at` cleared and
    keeps its id.
  - So a changed time or audience label is a new slot, and the old one is removed.
  - Nothing is deleted. When removed rows may be cleaned up isn't decided yet.
- **Notes import** (from a model, checked against the page): `pool.access`, `fees_note`,
  `external_schedule_url`, a closure with `closure_source = description`, all
  `pool_note` rows, `swim_slot` rows with `source = llm`, `swim_slot.notice`, and
  `lanes` / `lane_count` on timetable slots (`lanes_from_notes`). The structured import
  leaves these alone. A lane time that matches a timetable slot (same period, weekday and
  times) marks that slot; one that matches none is its own slot, reconciled the same way
  as page slots on (period, weekday, start, end), so it keeps its id across readings.
- **Lane swimming is `lanes`, not an audience** (2026-12-04). A timetable row under a
  lane heading at the same time as another row is folded into it when it adds nothing
  else (same cancelled state, no ages of its own); otherwise both stay, as two sessions
  at one time (`catalog.fold_lane_rows`).
- Which closure counts, from strongest to weakest:
  1. The page's own alert box (`closure_source = page_alert`) always wins.
  2. A closure only the description states counts (`closure_source = description`)
     unless the page also lists swim times, not all cancelled, in a period running
     today. Then the page contradicts itself (Père-Marquette: "undergoing renovations"
     above a full timetable), so the timetable is shown and the sentence becomes a
     `pool_note` of kind `closure` with `needs_review`. The notes import runs again after
     every structured import, so this is decided against the current timetable.
  3. A partial closure (one basin, the diving pool) never closes the pool. It becomes a
     `pool_note` of kind `partial_closure`. When it affects lane swimming, or the model
     can't tell, every slot with `lanes` = yes gets the city's sentence in `notice`; the
     slots themselves stay as the page lists them (Pierrefonds-Roxboro: "no lanes for
     lap swimming" above 16 published lane slots). The notice is cleared and rewritten
     at every notes import, so it goes when the announcement does.

Open points: a pool that leaves the seed list stays in the catalog (there is no
"retired" marker yet), and `pool_note.llm_job_id` blocks deleting old jobs.

## Privacy and the free tier

The scraper uses Gemini's free tier. Google may use free-tier prompts and responses to
improve its products, and human reviewers may read them. That's fine for public
montreal.ca text, and it's the only thing a model ever sees: **no user data goes to a
model** (the same rule is in the iOS repo's CLAUDE.md).

The AI swim planner ("Finn") and the AI coach, which would have sent de-identified swim
history to a model, were dropped from scope on 2026-11-19. A future feature that needs
user data in a prompt would first need a paid tier, de-identified input, a notice to
users, and a team decision.

## Build order

Each step is one commit, and each commit is one feature of one component
(`db`, `llm`, `scraper`, `api`, `core`). Work that spans components is split into one
commit per component, in dependency order.

**Done**

- `db`: Alembic setup
- `llm`: job and quota tables · kind registry and settings · queue operations · quota
  reservation · model client (Gemini over REST, fake for tests) · worker, health, CLI
- `scraper`: target and snapshot tables · seed list and discovery · robots.txt matcher ·
  polite HTTP client · page parser · re-check policy · check step and snapshots ·
  validation · catalog import · `extract_pool_notes` kind · notes import · first full run
  (103 pages) and its review · 6-hour re-checks and the overdue health check
- `scraper` / `llm`: GitHub Actions workflows (CI, hourly scraper, worker)
- `api`: catalog and account tables (Edward) · `/health/scraper` · `/health/llm`

**Next**

1. `scraper`: evaluation set for notes extraction (saved pages + expected JSON + score),
   run against the real model. Until then the prompt is untested against a real model.
2. `api`: catalog read routes; admin status endpoint (stale pools, held imports, queue).
3. `scraper`: optional new-pool check against the city's open data.
