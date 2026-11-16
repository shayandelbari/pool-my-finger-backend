# Model changes

Every change to a table or a model (new table, new or renamed column, type change,
removed column) is recorded here with its reasoning, in the same commit as the change.
Newest first. Also update `docs/uml.drawio` when the change shows up in the diagram.

Entry format: date, title, component and migration, then **What**, **Why** and anything
a reader of the data needs to know (**Effect**).

---

## 2026-11-11: catalog and account tables created

Component: `api` · Migration: `6c113802097f` · Author: Edward (logged after the merge;
this file didn't exist on his branch)

**What:** the catalog the API serves (`region`, `pool_type`, `pool`, `opening_hours`,
`swim_period`, `swim_slot`, `pool_note`) and the account tables (`profile`,
`user_schedule`).

**Why:** the catalog follows the design in ARCHITECTURE.md ("Catalog data model"): facts
from the page, the raw label next to each parsed value, and a pointer from every row to
the `page_snapshot` (or `llm_job`) it came from. Children are deleted with their pool;
regions, types, snapshots and jobs can't be deleted from under a row that uses them
(`RESTRICT`). `profile.id` is the Supabase Auth user id, with no foreign key because the
`auth` schema belongs to Supabase.

**Effect:** nothing seeds `region` or `pool_type`; the scraper's import creates those rows
from the codes on each page. Open points from review: `profile.avatar_url` is required
(a new user has none), `pool_note.llm_job_id` blocks deleting old jobs, and a pool can't
be marked as retired.

## 2026-11-09: `scrape_target.is_listed` renamed to `is_active`

Component: `scraper` · Migration: `f5b560f27f8e`

**What:** the column is renamed. It now means "the scraper keeps checking this page".

**Why:** `is_listed` was named for discovery by crawling the montreal.ca listing.
montreal.ca's robots.txt forbids bots on the filtered listing (`Disallow: /*?*mtl_*`), so
discovery uses a seed list kept in the repo instead (ARCHITECTURE.md, "Discovery").
A target now becomes inactive when its pool leaves the seed list, or (from the fetch step)
when its page returns 404/410. "Listed" no longer describes either.

**Effect:** existing values are kept (`alter_column` rename, not drop and add).
Inactive targets are never deleted, so their snapshots stay as history.

## 2026-11-08: `page_snapshot` and `scrape_target` created

Component: `scraper` · Migration: `b130dfd0a0e7`

**Why:** the scraper's own bookkeeping, kept out of the catalog so its internals can change
without touching what the iOS app reads. `page_snapshot.llm_job_id` points from the
producer to its job (never the reverse) so `llm_job` stays generic; `imported_at` marks
which results the import step has consumed.

## 2026-11-08: `llm_job` and `llm_quota_usage` created

Component: `llm` · Migration: `1ac153b3272e`

**Why:** a queue in Postgres lets model calls wait for quota instead of failing, shared by
every producer (scraper, plan generator). `kind` and `budget` are plain text so the table
never has to know which producers exist; `input` is self-contained so the worker never
reads producer tables, and can be cleared after delivery for privacy.
