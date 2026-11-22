# Model changes

Every change to a table or a model (new table, new or renamed column, type change,
removed column) is recorded here with its reasoning, in the same commit as the change.
Newest first. Also update `docs/domain-model.md` (and the Drive `uml.drawio`) when the
change shows up in the model.

Entry format: date, title, component and migration, then **What**, **Why** and anything
a reader of the data needs to know (**Effect**).

---

## 2026-11-21: periods and slots keep their ids across imports

Component: `api` · Migration: `5c7a2e9b4d18` · Table owner: Edward

**What:**
- `swim_period` and `swim_slot` gain `removed_at` (timestamptz, nullable).
- `swim_period` gets the unique key `uq_swim_period_key` (pool_id, activity, label,
  valid_from).
- `swim_slot` gets the unique key `uq_swim_slot_key` (period_id, weekday, start_time,
  end_time, audience_label, source).
- The migration merges period cards that share the new key before adding it: their
  slots move to the oldest row, and the other rows are deleted (11 groups in the live
  data on 2026-11-21, such as Bourbonnière's two "Open swim" cards with the same dates).

**Why:** planned swims will point at `swim_slot` by foreign key (decided with Shayan on
2026-11-21, over copying the slot's fields into the planned swim or adding a second key
column). Until now the import deleted and reinserted a pool's periods and slots on every
change, so their ids changed and a planned swim would lose its slot. The unique keys are
how the import finds "the same" row again, and `removed_at` lets a dropped slot stay
readable ("no longer on the schedule") instead of disappearing under a planned swim.
Two cards with the same activity, label and dates are one timetable split for display;
the audience is on each slot, so merging them loses nothing (no slot pair collided).

**Effect:**
- The import (`scraper` commit, same day) updates matched rows in place, inserts new
  ones, and sets `removed_at` on rows the page no longer lists; it clears `removed_at`
  if they come back. Ids stay the same while a row is listed.
- **Readers must filter `removed_at IS NULL`** to get the current timetable. A removed
  period's slots are removed too.
- A change to a slot's times or audience label is a new slot (the old one is marked
  removed), and a change to a period's start date is a new period. A change to its end
  date, a slot's audience, ages, cancelled flag or lane count updates the same row.
- Removed rows are kept for now: when they may be deleted (cleanup) isn't decided yet.

## 2026-11-18: `swim_slot.notice` and the `partial_closure` note kind

Component: `api` · Migration: `8e5b1f0c2d47` · Table owner: Edward

**What:** `swim_slot` gains `notice` (text, nullable). `pool_note.kind` gains
`partial_closure`.

**Why:** the review of the first full run found Pierrefonds-Roxboro announcing that its
main basin is closed and "there will be no lanes for lap swimming", while its page still
lists 16 lane-swimming slots. One closure column on `pool` can only say "the pool is
closed", which is false here (the recreational pool stays open), and saying nothing
hides the one fact lane swimmers care about. Decision with Shayan: keep the city's
sentence as a `partial_closure` note on the pool, and when it affects lane swimming
(or the model can't tell), flag each lane slot with a short notice rather than deleting
or cancelling it. The timetable stays what the page publishes ("raw data first"); the
flag says what else the page says about it.

**Effect:** `notice` holds the city's sentence, in its original language, or NULL. It is
written by the notes import and cleared and rewritten every time that import runs, so a
notice disappears when the city removes the announcement. `partial_closure` needs no
migration (`VARCHAR(20)`, no database constraint). Readers of `pool_note.kind` must
accept the new value.

## 2026-11-18: `swim_slot.audience` gains `seniors`

Component: `api` · Migration: none · Table owner: Edward

**What:** `Audience` has a new value, `seniors`, between `lane_swimming` and `other`.

**Why:** the review of the first full run found 36 slots whose heading names seniors
("For seniors", "For seniors (Ages 50 and over)", 55 and 65 too) stored as `other`, so a
Seniors filter in the app couldn't find them. The other groups in `other` (the
transgender community, girls and women, people with special needs: 12 slots) stay there
for now, with their heading kept in `audience_label`, until the app has a filter for them.

**Effect:** no migration: enums are stored as `VARCHAR(20)` with no database constraint
(`string_enum`), and the model rejects unknown values. Existing rows change at their
pool's next import, when the scraper classifies the headings again (same day, `scraper`
commit). Readers of `audience` must accept the new value.

## 2026-11-17: `pool.postal_code` is optional

Component: `api` · Migration: `3923de3e89d7` · Table owner: Edward

**What:** `pool.postal_code` accepts NULL, and the model field is `str | None`.

**Why:** the first full run over all 103 pages held back 5 pools with "the page has no
postal code". Their pages really publish none: the schema.org block says
`"postalCode": null`, and no postal code appears anywhere in the HTML
(`parc-de-verdelles`, `parc-john-f-kennedy`, `parc-ladauversiere`,
`parc-saint-laurent-arr-saint-laurent`, `pool-centre-sportif-cote-des-neiges`). A required
column turned "the city didn't say" into "this pool can't be shown", for a field the app
doesn't need to find a pool: the coordinates are there. Storing NULL follows the data
goal "unknown is not none": an invented or empty-string postal code would look like data.

**Effect:** existing rows keep their postal codes. The app must handle a pool without
one (show the street address alone). The scraper's import no longer requires it (same
day, `scraper` commit).

## 2026-11-16: snapshots share notes jobs

Component: `scraper` · Migration: `f025de0781b9`

**What:** `page_snapshot.llm_job_id` loses its unique constraint (it keeps a plain index),
and `page_snapshot.notes_imported_at` is added.

**Why:** the constraint meant "one job per page version", from when a job read the whole
page. A job now reads only the free text, and most new versions of a page change the
timetable, not the text. Two versions with the same `notes_hash` must be able to point at
the same job, or every new cancellation would cost a model call for text that was already
read. "Never pay twice" is now enforced by looking up the `notes_hash` before queueing.

`notes_imported_at` is separate from `imported_at` because the two happen at different
times: the structured data is imported as soon as the page is parsed, the notes only
after the worker has run the job (minutes or, when quota is short, a day later).

**Effect:** none on existing rows (the table was empty). `tests/models` still checks that
the snapshot points to the job and survives the job's deletion.

## 2026-11-16: snapshot pipeline columns

Component: `scraper` · Migration: `4336dbd05bd7`

**What:** `page_snapshot` gains `raw_html`, `parsed`, `parser_version`, `data_hash`,
`notes_hash` and `import_error`. `scrape_target` gains `last_error`. The meaning of two
existing columns is narrowed: `content_hash` now identifies a version by its *parsed*
content, and `content` holds only the free text a model reads.

**Why:**

- `raw_html` (gzip): the data goal is "traceable". With the page itself stored, any
  catalog value can be checked against its source, and old pages can be parsed again
  when the parser improves, without fetching them again.
- `parsed` + `parser_version`: the import step reads the parser's output from here
  instead of parsing twice, and the version shows which rows older rules produced.
- `data_hash` / `notes_hash`: two fingerprints, because the two kinds of change cost
  different things. A new cancellation changes only the data (re-import, free). A
  reworded description changes only the notes (one model call).
- `content_hash` over parsed content, not page text: every page says "Opened today
  7:00 am" or "Closed today", so a hash of the text would call all 103 pages changed
  every single day.
- `import_error`: a version that fails validation is held instead of imported. Storing
  the reason lets health report it, and stops the import from retrying it every run.
- `scrape_target.last_error`: `consecutive_failures` says a page is failing; this says why.

**Effect:** the new `page_snapshot` columns are required with no default. That is safe
only because the table was empty (checked on the shared database before writing the
migration). `import_error` and `last_error` are optional and start empty.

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
