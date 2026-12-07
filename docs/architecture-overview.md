# Architecture overview

Pool My Finger is an iOS app that finds free swim times at Montreal public pools.
This backend is a FastAPI service. The catalog comes from montreal.ca through a
scraper. The API serves it read-only. User-owned data (favorites, swims, and the
rest of `/v1`) is the only data the API writes.

Parts never call each other. They share one Supabase Postgres database: the
scraper and the LLM worker hand work off through tables, and the API reads those
tables. A write into Postgres is a handoff, so it stays a single arrow. A call
that gets something back is a pair: the request, then the return.

Catalog update, top to bottom. The scraper run finishes before the worker starts.

```mermaid
sequenceDiagram
  participant M as montreal.ca
  participant S as Scraper
  participant D as Postgres
  participant W as LLM worker
  participant G as Gemini

  S->>D: read due targets
  D-->>S: targets
  S->>M: fetch page
  M-->>S: HTML
  S->>D: snapshot, catalog rows, llm_job
  W->>D: claim job
  D-->>W: job
  W->>G: prompt
  G-->>W: JSON
  W->>D: result
```

An app request, top to bottom. The API checks the JWT locally with cached public
keys, so this request does not call Supabase Auth.

```mermaid
sequenceDiagram
  participant I as iOS app
  participant A as Supabase Auth
  participant F as FastAPI
  participant D as Postgres

  I->>A: sign in
  A-->>I: JWT
  I->>F: Bearer JWT, /v1
  F->>D: read catalog or write user data
  D-->>F: rows
  F-->>I: JSON
```

| Part | Role | Where it runs |
|---|---|---|
| **iOS app** | Signs in with Supabase Auth and calls the API | Separate Xcode repo |
| **FastAPI** (`app/`) | `/v1` JSON for the app, plus `/health`, `/health/db`, `/health/scraper`, `/health/llm` | Render web service (tentative) |
| **Supabase Auth** | Issues the JWT. The API checks it locally (ES256, JWKS). No passwords here | Supabase |
| **Postgres** | Catalog, user data, scrape bookkeeping, and the `llm_job` queue | Supabase |
| **Scraper** (`app/scraper/`) | `discover`, `check`, `import`: pages in, catalog and queued note jobs out | GitHub Actions, hourly |
| **LLM worker** (`app/llm/`) | Runs queued jobs inside the daily quota and writes the result back | GitHub Actions, after each scrape and daily |

A changed pool page then moves left to right. `check` queues the notes job.
`import` in that same run writes the structured rows. The worker runs next, and
a later `import` applies the notes once the job has succeeded.

```mermaid
flowchart LR
  page["Pool page"] --> check["check"]
  check --> importNow["import\nstructured rows"]
  importNow --> work["worker\nGemini"]
  work --> importNext["next import\napplies notes"]
  importNext --> api["FastAPI"]
  api --> ios["iOS app"]
```

`check` parses structured fields itself (JSON-LD, hours, timetables). Only free
text (closures, fees, lane notes) goes to the model. Dates and times never come
from the model. `import` reconciles the catalog, then applies a succeeded notes
job after checking its quotes against the page.

Detail lives in [`ARCHITECTURE.md`](../ARCHITECTURE.md). The shared API contract
is [`docs/contract/`](contract/).
