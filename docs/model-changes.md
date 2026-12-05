# Model changes

Every change to a table or a model (new table, new or renamed column, type change,
removed column) is recorded here with its reasoning, in the same commit as the change.
Newest first. Also update `docs/contract/domain-model.md` when the change shows up in the
model.

Entry format: date, title, component and migration, then **What**, **Why** and anything
a reader of the data needs to know (**Effect**).

---

## 2026-12-04: lane swimming is a field on the slot (`swim_slot.lanes`)

Component: `db` · migration `7c1e4a9d2b60` · Table owner: Edward

**What:**
- `swim_slot.lanes`: `yes` / `no` / `unknown`, VARCHAR with the `ck_lanes` CHECK, not
  null, default `unknown`.
- `swim_slot.lanes_from_notes`: boolean, not null, default false. True when `lanes` = yes
  and `lane_count` came from lane times the model read in the page's description rather
  than from the timetable.
- `Audience.LANE_SWIMMING` is no longer written. The migration turns the remaining rows
  into `other` with lanes = yes. The value stays in the Python enum and in `ck_audience`
  for now (see Effect).
- Two kinds of duplicate rows are folded and marked removed, never deleted.

**Why:** the iOS app showed the same session twice. On flowt, 46 weekly slots existed twice
in one period at the same weekday and times:
- 42 were a timetable slot plus a lane slot the notes import wrote from the description
  (Bain Morgan, Monday 14:00–15:55: "For adults" from the page, and "Lane swimming (from
  the page's description)" from the model, 2 lanes);
- 4 were the page itself listing one time under two headings (Rosemont, Sat/Sun
  15:30–16:55: "For everyone" and "For lane swimming").

The contract decided on 2026-11-26 that lane swimming is the slot's `lanes` field (a
filter checkbox in the app), not an audience; the API had a stopgap that turned the
`lane_swimming` audience into `other` + lanes yes. This builds the decided version: lane
information goes on the slot it describes, so one session is one row.

`lanes_from_notes` exists because two writers set `lanes`, and each must clear only its
own: the structured import (from the timetable's headings) and the notes import (from the
description). The structured import runs on every page change, often before the new
reading of the description is done; without the flag it would wipe the description's
lanes until then, or never be able to clear its own.

**Effect:**
- Folding, in the migration and in every import from now on:
  - A model-read lane time that matches a timetable slot (same period, weekday and
    times) sets lanes = yes and `lane_count` on that slot; no row is written for it.
  - A model-read lane time with no matching slot stays its own slot (`source = llm`),
    with audience `other`, lanes = yes and the label "Lane swimming (from the page's
    description)". Decided so: the city still says lanes run then.
  - A timetable row under a lane heading, at the same time as another row, is folded
    into it, but only when it adds nothing else: the same cancelled state, and no ages of
    its own (or the same ones). Otherwise both stay, as two sessions at one time. Two
    cases do so on the saved pages: Père-Marquette, Monday 19:30 (the family swim
    cancelled, lane swimming not), and "For families" with "For lane swimming (Ages 18
    and over)" (one on flowt, one on the development database).
  - A lane-heading row alone at its time stays, with audience `other` and lanes = yes.
- The rows folded away get `removed_at`. A planned swim part, series part or swim group
  that points at one is moved to the slot it was folded into, unless that would plan the
  same session twice (it then keeps pointing at the removed row, which shows as
  "removed"). Checked on 2026-12-04: none point at one, on either database.
- `lanes` is cleared back the same way it's set: the structured import resets lanes it
  set from a heading the page no longer shows, and each new reading of the description
  clears the lanes and lane counts the previous reading set before applying its own.
- **Add before remove:** for a few seconds of a deploy, and until GitHub Actions picks up
  the new code, the previous version may still write `lane_swimming`. So that value stays
  allowed in `ck_audience`, and the API reads it as `other`. A later migration removes
  it, once a full scraper run has happened on the new code.
- `PARSER_VERSION` is 3, so every page is parsed again at its next check.
- **Downgrade** turns lane-only rows back into `lane_swimming`. Folded rows stay removed;
  the previous import revives them on its next run, since it matches rows by their key.

## 2026-12-03: leaderboards and the Apple Health import

Component: `db` · migration `c0a1user0019`.

### `profile`: leaderboard opt-ins (`c0a1user0019`)

**What:** two new columns, `on_leaderboards` and `on_public_leaderboard`, booleans, not
null, default false. **Why:** Phase 2 has two weekly boards, Swim Buddies and public,
each with its own opt-in (decided 2026-12-03; the domain model already had
`onLeaderboards` and `onPublicLeaderboard`). **Effect:** existing profiles get both
switches off.

### `swim_session`: `healthkit_uuid` (`c0a1user0019`)

**What:** a nullable UUID column, HealthKit's own id for the workout an Apple Health swim
was imported from, with a unique `(profile_id, healthkit_uuid)`. Only the import route
sets it. **Why:** the app can send the same workout more than once (a retry, two
devices, a reinstall, the 90-day import), and a second copy would double that person's
distance on the leaderboards and in their goals. A column on the swim was chosen over a
separate `health_kit_workout` table (decided 2026-12-03, for the first demo): it blocks
duplicates with nothing extra to maintain. **Trade-off:** the id goes with a deleted
swim, so re-reading old workouts (a reinstall, the 90-day import) can bring a deleted
Apple Health swim back. The iOS CLAUDE.md's "deleted marker" (section 8, item 4) is
postponed. **Effect:** existing swims get null.

### `swim_session`: partial index for the boards (`c0a1user0019`)

**What:** `ix_swim_session_health_started` on `started_at`, only where `is_health_kit`.
**Why:** the public board adds up every opted-in profile's Apple Health swims for the
week; the existing index starts with `profile_id`. **Effect:** none on data.

---

## 2026-11-30: a planned swim can cover more than one session

Component: `db` · migration `c0a1user0018`.

### `scheduled_swim_part` and `scheduled_swim_series_part` created (`c0a1user0018`)

**What:** `scheduled_swim` loses `slot_id` and `group_id`. A new child table
`scheduled_swim_part` has the swim, a position, the slot, copies of the profile and
the Montréal date, and the swim group for that session. Primary key (swim, position).
Unique (profile, slot, date). A foreign key (swim, profile, date) back to the swim,
which gains unique (id, profile, date) for that. `scheduled_swim_series` loses
`slot_id`. `scheduled_swim_series_part` has the series, a position, the slot, and a
copy of the profile. RLS on, no policies. **Why:** one planned swim can cover
back-to-back sessions at the same pool. The swim the user sees stays one row, so its
calendar event, invites and log stay attached. The slot list is its own table so the
database can still enforce one swim per user per session, and can refuse to delete a
slot a swim points at. The 2026-11-29 `join_id` draft is dropped. **Effect:** every
existing swim and series becomes one part at position 1. No row is deleted. A
downgrade stops if any swim or series already has a second part.

---

## 2026-11-30: review fixes to the user-owned tables

Component: `db` · Migrations: `c0a1user0015`, `c0a1user0016`, `c0a1user0017` (one change
each, so each can be reversed alone).

### `swim_group`: any number of groups per session (`c0a1user0015`)

**What:** the unique `(slot_id, on_date)` is dropped. **Why:** it allowed one group per
session in the whole app, so two groups of people who don't know each other, planning the
same session, would have had to share one, and each would see the others under "swimming
with". The contract gives a group a slot and a date, not uniqueness. **Effect:** none on
existing rows; the downgrade fails if a session already has two groups.

### Three foreign keys: `NO ACTION` instead of `RESTRICT` (`c0a1user0016`)

**What:** `fk_swim_session_scheduled_swim_same_user`, `fk_scheduled_swim_series_same_user`
and `cflo_goal_id_fkey` lose `ON DELETE RESTRICT` and take the default, `NO ACTION`.
**Why:** each joins two tables that both cascade from `profile`. `RESTRICT` is checked at
once, so deleting a profile (P7) failed whenever Postgres removed the referenced row
(the planned swim, the series, the goal) before the row pointing at it. `NO ACTION` is
checked at the end of the statement: the cascade goes through, and a direct delete of a
referenced row is still refused, so the API still clears a log's link before deleting a
planned swim. **Effect:** no data changes.

### CHECKs on every enum column (`c0a1user0017`)

**What:** `string_enum` now creates a CHECK named after its enum (`ck_buddy_status`,
`ck_goal_type`, ...) listing the allowed values, and the migration adds them to the 14
existing enum columns: `llm_job.status`, `calendar_connection.status`,
`calendar_outbox.action`, `scheduled_swim_invite.status`, `scheduled_swim.calendar_state`,
`swim_buddy.status`, `goal.type`, `swim_slot.weekday` / `audience` / `source`,
`opening_hours.weekday`, `pool_note.kind`, `pool.access`, `pool.closure_source`.
**Why:** decided 2026-11-27 (contract section 7, row 3). Python validated these columns
but the database didn't, so a script or a hand-written fix could store a value the API
then fails to read. `notification.kind` stays free text on purpose. **Effect:** the
migration fails if an existing row already holds a value outside its enum (none should:
every row was written through the enums). Adding an enum value now needs a migration
that replaces that column's CHECK; renaming or removing one was already ruled out by the
contract. Alembic's autogenerate doesn't compare CHECKs, so write that migration by hand.

## 2026-11-30: idempotency keys for retried POSTs

Component: `db` · migration `c0a1user0014`.

### `idempotency_key` created (`c0a1user0014`)

**What:** one row per profile and `Idempotency-Key`: the status and JSON body of the first
answer. RLS on, no policies. **Why:** a retried buddy request, invite, or accept must
return the first answer instead of creating another row. **Effect:** new table. The key
is not a domain entity and is not in the domain model.

---

## 2026-11-30: user-owned tables match the agreed contract

Component: `db`. Nineteen migrations, chained from `5dfdaecf02ef` (head after them:
`c0a1user0013`). Hand-written, one table each, so one table can be reversed with
`alembic downgrade -1`. The API has never written these tables. Each file that replaces
a key, or drops a table, counts rows and stops if the count is not zero, so nothing is
copied and nothing is thrown away by surprise. `profile` is the exception: its id does
not change. Joined-swim columns (`join_id` and the rest) stay out; that design is still
a draft. Nothing computes a C.Flo score.

Two tables need two files, because Postgres will not change a primary key while another
table still points at it. Each file still touches only its own table. A reshape's
downgrade restores that table as it was after its foreign keys were dropped, and the
earlier file's downgrade puts those keys back once both sides are bigints again.

### `user_schedule` dropped (`c0a1user0001`)

**What:** the table is gone. **Why:** nothing has pointed at it since planned swims
belong to the profile. **Effect:** the table was empty, so no rows were copied.

### `scheduled_swim_invite` foreign keys dropped (`c0a1user0002`)

**What:** the foreign keys to `scheduled_swim` and `swim_buddy` come off. The columns
stay bigints until `c0a1user000b`. **Why:** both parents change their primary key.
**Effect:** none; the table was empty.

### `swim_session.scheduled_swim_id` foreign key dropped (`c0a1user0003`)

**What:** the foreign key comes off. The column stays a bigint until `c0a1user000c`.
**Why:** `scheduled_swim.id` becomes a UUID. **Effect:** none; the table was empty.

### `scheduled_swim` foreign keys dropped (`c0a1user0004`)

**What:** the foreign keys on `series_id`, `invited_from_id` and `group_root_id` come
off. **Why:** the series id and this table's own id become UUIDs. `group_root_id` does
not come back. **Effect:** none; the table was empty.

### `swim_buddy` reshaped (`c0a1user0005`)

**What:** UUID `id`. `requester_id` / `addressee_id` become `user_low_id`, `user_high_id`
(`user_low_id` < `user_high_id`, unique pair), `requested_by`, and nullable `blocked_by`.
Status, `declined_count` and the three timestamps stay. **Why:** one row per pair in a
fixed order, so a new request cannot swap who is who. This removes `uq_swim_buddy_pair`,
the least/greatest index that existed only in the migration and made `alembic check`
fail. SQLite can enforce the new check. **Effect:** the table was empty, so no rows were
copied.

### `scheduled_swim_series` reshaped (`c0a1user0006`)

**What:** UUID `id`, plus unique `(profile_id, id)`. **Why:** the app creates the id, and
a planned swim references a series owned by the same user. **Effect:** the table was
empty, so no rows were copied.

### `swim_group` created (`c0a1user0007`)

**What:** UUID `id`, `slot_id`, `on_date`, unique `(slot_id, on_date)`. RLS on, no
policies. **Why:** the people swimming together in one session. Nobody's swim holds the
group. **Effect:** new table.

### `goal` reshaped (`c0a1user0008`)

**What:** UUID `id`. Drops `week_start`, `value_achieved`, `updated_at` and
`uq_goal_profile_week`. Adds `effective_at`, `created_at` and the `no_goal` type.
`goal_value` is null only for `no_goal`, and greater than 0 otherwise. Index
`(profile_id, effective_at, created_at)`. **Why:** a goal change is a new row. The goal
for a week is the latest `effective_at` on or before that Monday. **Effect:** the table
was empty, so no rows were copied.

### `cflo` reshaped (`c0a1user0009`)

**What:** UUID `id`. `score` is nullable. Adds `goal_id` (restrict on delete) and
`value_achieved`. Unique `(profile_id, week_start)` stays. **Why:** the score waits until
a formula exists, and the row keeps the goal in effect that week. **Effect:** the table
was empty, so no rows were copied. Nothing writes `score`.

### `scheduled_swim` reshaped (`c0a1user000a`)

**What:** UUID `id`, `on_date`, `calendar_state` (`none` / `pending` / `synced` /
`removed_by_user` / `moved_by_user`). Drops `status`, `reminder_minutes_before` and
`group_root_id`. `series_id` and `invited_from_id` become UUIDs. Adds `group_id`. Unique
`(profile_id, slot_id, on_date)` and `(profile_id, id)`. Index `(profile_id, starts_at)`.
`google_event_id` stays. The series foreign key is `(profile_id, series_id)` and is
`ON DELETE RESTRICT`. **Why:** one swim per user per slot per date. The City's status is
computed. `calendar_state` tracks the Google event. The series must belong to the same
user. **Effect:** the table was empty, so no rows were copied. `join_id` is not a column.

### `scheduled_swim_invite` reshaped (`c0a1user000b`)

**What:** UUID `id`, and UUID foreign keys back to the swim and the buddy. The same
unique pair and statuses. **Why:** both parents are UUIDs now. **Effect:** the table was
empty, so no rows were copied.

### `swim_session` reshaped (`c0a1user000c`)

**What:** `workout` JSONB, default `{"version": 1, "items": []}`. `total_meters` and
`total_seconds`, default 0. `scheduled_swim_id` is a UUID. Unique `(profile_id, id)` and
on `scheduled_swim_id`. The foreign key is `(profile_id, scheduled_swim_id)` to
`scheduled_swim (profile_id, id)`, `ON DELETE RESTRICT`. Index
`(profile_id, started_at DESC)`. **Why:** the workout is one document. A log can complete
only the owner's planned swim. A composite foreign key cannot null the swim id alone
while `profile_id` stays, so the API clears `scheduled_swim_id` before it deletes a
planned swim. A null swim id skips the check. **Effect:** the table was empty, so no rows
were copied. `updated_at` is still set by the ORM on update, not by a database trigger.

### `swim_set_rest` dropped (`c0a1user000d`)

**What:** the table is gone. **Why:** a rest is an item in `swim_session.workout`.
**Effect:** the table was empty, so no rows were copied.

### `swim_exercise` dropped (`c0a1user000e`)

**What:** the table is gone. **Why:** an exercise is an item in `swim_session.workout`.
**Effect:** the table was empty, so no rows were copied.

### `swim_set` dropped (`c0a1user000f`)

**What:** the table is gone. **Why:** a set is an item in `swim_session.workout`.
**Effect:** the table was empty, so no rows were copied.

### `notification` created (`c0a1user0010`)

**What:** UUID `id`, profile, `kind` (a string, not an enum), optional swim, `on_date`,
`message`, `city_text`, `checked_at`, `data` JSON, `created_at`, `read_at`, `resolved_at`.
Partial unique index on `(swim_id, kind)` where the notice is unresolved and names a swim.
RLS on, no policies. **Why:** in-app notices, including the ones the calendar needs. A
new kind does not need a migration. **Effect:** new table.

### `calendar_connection` created (`c0a1user0011`)

**What:** one row per profile (`profile_id` is the primary key): Google account email,
Google `sub`, calendar id, encrypted refresh token, granted scopes, sync token, last
synced at, status (`active` / `needs_reconnect`), `connected_at`, `updated_at`. RLS on,
no policies. **Why:** the Google Calendar connection. Access tokens are not stored.
**Effect:** new table.

### `calendar_outbox` created (`c0a1user0012`)

**What:** UUID `id`, profile, swim id stored without a foreign key, event id, action
(`upsert` / `delete`), attempts, `next_attempt_at`, last error, `created_at`. RLS on, no
policies. **Why:** a Google write that failed is tried again, including a delete after
the swim is gone. **Effect:** new table.

### `profile` references `auth.users` (`c0a1user0013`)

**What:** foreign key from `profile.id` to `auth.users(id)` on delete cascade, named
`fk_profile_auth_user`. **Why:** deleting the Supabase Auth user deletes the profile.
**Effect:** the migration does not create `auth.users`. The Supabase project already has
it. `profile` was empty. The model registers a one-column `auth.users` stub so the
foreign key can resolve; Alembic ignores that schema. Tests attach an `auth` database
before `create_all`.

---

## 2026-11-23: user data for the iOS app's Phase 1 screens

Component: `api` · 13 migrations, chained in this order from `5c7a2e9b4d18` (head after
them: `5dfdaecf02ef`). Decided by Brett and the head of backend on 2026-11-23, from
what the iOS app has built (iOS `docs/api-fixtures.md`). Hand-written, not autogenerated:
run `uv run alembic upgrade head` then `uv run alembic check`.

Shared choices:
- **Ids are `bigint`, except `profile` and `swim_session` (UUID).** A logged swim's id is
  made by the app, so a swim logged offline keeps it and a retried save doesn't create a
  copy.
- Everything a user owns goes with their profile (`ON DELETE CASCADE`). Nothing a user owns
  can delete a catalog row from under it: slots and pools are `RESTRICT`.
- Every new table enables RLS, like the others.
- `user_schedule` stays as it is, but planned swims belong to `profile` directly, so
  nothing points at it now. Whether to drop it is open.
- Not in this batch: notifications, the calendar connection, Phase 2 tables, and the catalog
  requests in the iOS discrepancies doc.

### `profile.avatar_url` dropped (`80f6239c9e46`)

**Why:** the app has no avatars, and the column was required (open point from the
2026-11-11 review). **Effect:** values are lost; a downgrade brings the column back
nullable and empty.

### `profile.display_name` optional (`d809587ecac0`)

**Why:** the app shows the username when there is no display name, so sign-up shouldn't
need one. **Effect:** none on existing rows. Downgrading fails while a profile has none.

### `profile.username` unique ignoring case (`46ff0c02a017`)

**What:** `ix_profile_username` (unique on `username`) becomes `uq_profile_username_lower`
(unique on `lower(username)`). **Why:** buddies add each other by exact username typed in
any case, so "Ada" and "ada" must not be two users. **Effect:** the migration fails if two
existing usernames differ only by case. Look-ups should compare `lower(username)`.

### `swim_buddy` created (`1bf624713690`)

**What:** requester, addressee, status (pending / accepted / declined / blocked),
`declined_count`, `created_at`, `requested_at`, `responded_at`. Unique on the pair in
either order (`uq_swim_buddy_pair`, an expression index on least/greatest that is only in
the migration, because SQLite has no least/greatest); a profile can't add itself.
**Why:** a Swim Buddy is a connection between two users (iOS 7.7). One row per pair:
a declined request is kept, and a new request reuses the row (it may swap requester and
addressee), so `declined_count` can limit asking again. The daily request limit counts
`requested_at` by requester. Blocking is the addressee's answer, so the addressee of a
blocked row is the one who blocked.

### `scheduled_swim_series` created (`2193a3bebec9`)

**What:** profile, slot, `first_date`, `last_date` (null when the period has no end).
**Why:** "Repeat weekly" (iOS 7.3) and "delete this and all future swims" (H5). Each date
is its own `scheduled_swim` pointing at the series, so one date can be paired, logged or
cancelled alone.

### `scheduled_swim` created (`78016b5b4cf2`)

**What:** profile, slot (`RESTRICT`), `starts_at`, `ends_at`, status (planned /
cancelled by the user), `reminder_minutes_before` (null, 15, 60 or 120),
`google_event_id`, `series_id`, `invited_from_id`, `group_root_id`, `created_at`.
**Why:** planned swims belong to the profile (not `user_schedule`). Any number of buddies
can be invited, and anyone in the swim can invite their own buddies: each person has their
own row; an accepted invite's row points at the swim it came from (`invited_from_id`) and
at the first organizer's swim (`group_root_id`, null on the organizer's own), so "swimming
with" is every row that shares the root. The schedule status (cancelled by the City,
removed, closed) is still computed, never stored. **Effect:** if a root swim is deleted,
its group's `group_root_id` becomes null; the API should move the group to another root
first.

### `scheduled_swim_invite` created (`4dff25c13042`)

**What:** the inviter's swim, the `swim_buddy` connection, status (invited / accepted /
declined), `created_at`, `responded_at`; one invite per swim and connection. **Why:** the
invitee is the other person on the connection, which also proves they are buddies.
Removing the connection removes its invites. No limit on invites in the database (the app
may set one).

### `swim_session` created (`a3f5b9057c3d`)

**What:** UUID id, profile, `started_at`, `pool_id` (`RESTRICT`) **or**
`other_pool_name` or neither, `pool_length_meters` (25), notes, `is_health_kit`,
`scheduled_swim_id` (unique, `SET NULL`), `created_at`, `updated_at`. **Why:** the manual
swim log (iOS 7.5). A log may have no pool; "another pool" without a name is not kept
(the app drops that case). `is_health_kit` replaces a link to a HealthKit workout for now:
it is what the app needs to lock an Apple Health swim (only strokes, pool and notes
change, enforced by the API). Totals are computed from the workout, never stored.

### `swim_set` created (`8ecc003abb4d`)

**What:** session, `position`, `rounds` (1–50). **Why:** the workout is one ordered list
of exercises and sets; a set plays its items in order for `rounds` rounds.

### `swim_exercise` created (`e9033ee5fe2c`)

**What:** session (always), `set_id` (when inside a set), `position`, stroke (default
mixed), `distance_meters`, `duration_seconds`, `rest_after_seconds` (not inside a set),
`repeat_count` (1–50). A distance or a time is required. **Why:** iOS F6. Positions
outside a set share one numbering with `swim_set`, and inside a set with `swim_set_rest`,
so they are unique by API rule, not by constraint. The API writes a whole workout at once.

### `swim_set_rest` created (`bada832b196c`)

**What:** set, `position`, `seconds` (> 0). **Why:** timed rests inside a set, played every
round (three tables chosen over one self-referencing workout table).

### `goal` created (`fbdf9c14e097`)

**What:** profile, `week_start`, type (frequency / distance_meters / time_mins),
`goal_value`, `value_achieved`, `updated_at`; one row per profile per week. **Why:** the app
has one goal at a time that carries over, and Home wants "goal met N of the last 12 weeks".
A row per week keeps what the goal was each week: when a week starts, the API copies the
current goal forward; saving a new goal replaces the current week's row.
`value_achieved` (in the goal's unit) is set when the week ends and updated if a swim from
that week is logged, edited or deleted later; it is an int, not a bool, so weeks compare.

### `cflo` created (`5dfdaecf02ef`)

**What:** profile, `week_start`, `score`; one per profile per week. **Why:** Home's weekly
C.Flo score. Where it's calculated is still open; this only stores the result.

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
