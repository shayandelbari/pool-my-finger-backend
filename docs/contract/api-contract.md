# PMF API contract

**Status: DRAFT, not reviewed yet** (2026-11-25). Nothing here is agreed until the team has reviewed it; until then the routes and DTOs below are proposals. No user-data route exists yet; only `GET /health/*` and `GET /me` are built.

This file is part of the shared contract in `docs/contract/` of the backend repo:

- `domain-model.md`: the entities (the UML, as text).
- `api-contract.md` (this file): the conventions, every route, and each route's request and response DTOs, with the rules a type can't express.
- `openapi.json` (not yet): generated from the FastAPI code once the DTOs and route stubs exist; it will then be the exact reference for the shapes below.

The contract changes only through a pull request to the backend repo, reviewed by both sides. The iOS repo keeps no copy: its agents and people read this folder (in a checkout of this repo, or on GitHub).

## 1. Conventions

These rules apply to every route. Rows marked **agreed** are what both repos do since 23 Nov. Rows marked **proposed** aren't adopted yet.

| Topic | Rule | Status |
| --- | --- | --- |
| Keys and enum values | snake\_case keys; enum values are snake\_case strings. The app ignores values it doesn't know, so the backend may **add** values but never rename or remove one. | agreed |
| Field names | The table's column name and type, on both sides (`distance_meters`, `rest_after_seconds`, `is_health_kit`, `goal_value`). Units stay in the name. Spelling is **meters**, as in the columns. | agreed (`9a4ba4a`) |
| Ids | Integers, except profiles and logged swims (UUIDs, a logged swim's made by the app). The app turns integers into its own UUIDs with `WireID`; a random UUID can't collide with those, because their third group starts with `0000` and a random UUID's starts with `4`. A row owned by someone else answers 404, not 403. | agreed |
| Timestamps | RFC 3339 with an offset. The backend answers in UTC; Pydantic may add microseconds, which `JSONCoding` already reads. | agreed |
| Dates, times, weeks | Dates `"YYYY-MM-DD"`; catalog times `"HH:MM:SS"`, Montréal wall clock. A week starts on **Sunday** in the profile's `timezone`; the backend works out `week_start` and the app uses the one it receives. | proposed (problem 1) |
| Null vs missing | Every response field is always present, `null` when unknown. `PUT` sends the whole object, `PATCH` only what changes. | agreed in practice |
| Read-only fields | The backend fills them and ignores them on writes: `pool_name`, `week_start`, `value_achieved`, `swimming_with`, ids it assigns, swim totals, timestamps. | agreed |
| Lists | Small lists are bare arrays. Lists that grow with use (swims, planned swims, notifications) return `{"items": [...], "next_cursor": null}` and take `?limit` and `?cursor`, so paging can come later without breaking the app. | proposed |
| Writes | `PUT /{id}` creates or replaces (201 or 200) where the app makes the id (swims). `POST` creates where the server does (planned swims, buddies), with an optional `Idempotency-Key` header. `DELETE` answers 204, also when the row is already gone. | proposed (`Idempotency-Key` is new) |
| Errors | `{"code": "already_buddies", "detail": "You're already Swim Buddies."}`. 422 keeps FastAPI's validation shape; 429 sends `Retry-After`. | proposed (D6) |
| Auth | `Authorization: Bearer <Supabase access token>` on every `/me` route; catalog and `/health` are public. | agreed |
| Versioning | Mount the API under `/v1` and end the app's `API_BASE_URL` in `/v1`. A released app can't be forced to update. | proposed |

## 2. Endpoints

Phase 1 needs 32 routes. Only `GET /health/*` and `GET /me` exist. "Now" means the app already calls the route against fixtures; "S5" means Plan a swim needs it, and since the tables for planned swims, series and invites now exist, those routes can be fixed now too. Paths sit under `/v1` (proposed).

| Method and path | Auth | Request | Success | Errors | When |
| --- | --- | --- | --- | --- | --- |
| `GET /pools` · `GET /pools/{id}` | public | — | 200 `[Pool]` by name · `Pool` | 404 | now |
| `GET /me` | token | — | 200 `AuthUser`, unchanged | 401 | exists |
| `GET /me/profile` | token | — | 200 `Profile` | 404 `profile_missing` | now |
| `PUT /me/profile` | token | `ProfileCreate` | 201 `Profile` | 409 `username_taken` | sign-up (A2) |
| `PATCH /me/profile` | token | any of `username`, `display_name`, `timezone` | 200 `Profile` | 409 `username_taken` | Username and Password |
| `GET /usernames/{username}` | public, rate-limited | — | 200 `{"available": bool}` | 422 | sign-up (A2) |
| `DELETE /me` | token | — | 204 | — | P7 |
| `GET /me/swims` | token | `?limit`, `?cursor` | 200 page of `SwimSession`, newest first | — | now |
| `PUT /me/swims/{uuid}` | token | `SwimSession` | 201 or 200, whole workout replaced | 422, 409 `health_swim_locked` | now |
| `DELETE /me/swims/{uuid}` | token | — | 204 | — | now |
| `POST /me/swims/totals` | token | `{"items": [WorkoutItem]}` | 200 `WorkoutTotals`; saves nothing | 422 | Log Workout's Totals card |
| `GET /me/planned-swims` | token | `?from`, `?to`, `?cursor` | 200 page of `ScheduledSwim` | — | now |
| `POST /me/planned-swims` | token | `PlanSwim` | 201 `[ScheduledSwim]` (one per date when repeating) | 422 `slot_not_found`, `slot_ended` | S5 |
| `PATCH /me/planned-swims/{id}` | token | any of `starts_at`, `ends_at`, `status`, `reminder_minutes_before`, `google_event_id` | 200 `ScheduledSwim` | 422 | S5, H3 |
| `DELETE /me/planned-swims/{id}` | token | `?scope=this` (default) or `future` | 204 | — | H3, H5 |
| `POST /me/planned-swims/{id}/invites` | token | `{"swim_buddy_ids": [int]}` | 201 `[Invite]` | 404 `not_buddies` | H4 |
| `GET /me/invites` | token | — | 200 `[Invite]` sent to the user, still `invited` | — | notices |
| `POST /me/invites/{id}/accept` | token | — | 201 `ScheduledSwim` (the user's own copy) | 404 `invite_no_longer_available` | notices |
| `POST /me/invites/{id}/decline` | token | — | 204 | 404 `invite_no_longer_available` | notices |
| `GET /me/goal` | token | — | 200 `{"goal": Goal \| null}`, the goal in effect this week; null under no\_goal | — | now |
| `PUT /me/goal` | token | `{"type", "goal_value"}` | 200 `{"goal": Goal}` | 422 | now |
| `GET /me/goals` | token | `?weeks=12` | 200 `[GoalWeek]`, one per past week, from cflo, with `value_achieved` | — | H1 "Goal met N of the last 12 weeks" |
| `GET /me/cflo` | token | `?weeks=30` | 200 `[CFloWeek]`, oldest first | — | now |
| `GET /me/buddies` | token | — | 200 `[SwimBuddy]` (no rows the user declined) | — | now |
| `POST /me/buddies` | token | `{"username"}` | 201 `SwimBuddy` | buddy codes, section 3 | now |
| `POST /me/buddies/{id}/accept` · `/decline` · `/block` | token | — | 200 `SwimBuddy` (accept) or 204 | 404 `request_no_longer_available` | now |
| `DELETE /me/buddies/{id}` | token | — | 204 | — | now |
| `GET /me/notifications` · `POST /me/notifications/read` | token | `{"ids": [int]}` | page of `Notification` · 204 | — | later (no table yet) |

**Planned swims are created with `POST`, not `PUT /{id}`,** because their ids are now server integers. One `POST` can create a whole weekly series, so it returns every row it made. Leaving a group or deleting "this and all future" are both `DELETE` with a scope; the backend moves a group to a new root first when the root swim goes (backend's own open point).

**Buddy and invite actions stay as action routes** (`/accept`, `/decline`, `/block`): each has its own rules (a decline is kept and counted, a block hides the row from the other person), which a plain `PATCH {"status"}` would hide.

## 3. DTOs

Types below: `int`, `str`, `bool`, `uuid`, `date` ("YYYY-MM-DD"), `time` ("HH:MM:SS"), `timestamp` (RFC 3339), `T?` = may be null. *ro* = read-only. Changes from the app's DTOs as of commit 9a4ba4a are marked with ←.

### Catalog (public, scraper-owned)

This matches the backend's `PoolPublic`, `SwimPeriodPublic` and `SwimSlotPublic`, and the app's `PoolDTO` field for field. Only rows with `removed_at` null are sent.

```text
Pool          id int, source_id str, name str, source_url str,
              region { id int, code str, name str }          official name, never shortened
              pool_type { code "PISI"|"PIEX", name str }      one per pool
              street_address str, postal_code str?, latitude float, longitude float,
              phone str?, access "free"|"paid"|"unknown", fees_note str?,
              external_schedule_url str?,
              closure { notice str, source "page_alert"|"description" }?
              last_verified_at timestamp                     last successful check
              opening_hours [OpeningHours], periods [SwimPeriod], notes [PoolNote]
OpeningHours  weekday str?, opens time, closes time, valid_from date?, valid_until date?,
              is_closed bool
SwimPeriod    id int, activity str, label str, valid_from date, valid_until date?,
              slots [SwimSlot]                               future periods included
SwimSlot      id int (stable), weekday "sunday".."saturday", start_time time, end_time time,
              audience "everyone"|"adults"|"families"|"children"|"lane_swimming"|"seniors"|"other",
              audience_label str, min_age int?, max_age int?, lane_count int?,
              is_cancelled bool, cancelled_on date? (ro, computed),
              source "page"|"llm", notice str?
PoolNote      id int, kind "closure"|"partial_closure"|"lanes"|"access"|"hours"|"general",
              text str, language str, possibly_stale bool, needs_review bool
```

`cancelled_on` is the first occurrence after `last_verified_at` (ARCHITECTURE.md, "Reading the data"); null when that date has passed. `image_url` stays out of the response.

### Profile

```text
Profile        id uuid (ro), username str, email str (ro, from the token),
               display_name str?, timezone str (IANA), created_at timestamp (ro)
ProfileCreate  username str, display_name str?, timezone str
```

Matches the `profile` table since `5975d35` (no avatar, optional display name, usernames unique ignoring case). `home_region_id` stays off the wire until a screen uses it.

### My Swims

```text
SwimSession   id uuid (made by the app), started_at timestamp (not in the future),
              pool_id int?, pool_name str? (ro), other_pool_name str?,
              pool_length_meters int (25), notes str?,
              is_health_kit bool (ro)                                              ← read-only
              scheduled_swim_id int?, items [WorkoutItem] (order = position),
              total_meters int (ro), total_seconds int (ro)                        ← new
              updated_at timestamp (ro)                                            ← new
WorkoutItem   { type "exercise", id int?, stroke Stroke, distance_meters int?, duration_seconds int?,
                rest_after_seconds int?, repeat_count int 1..50 }
            | { type "set", id int?, rounds int 1..50, items [exercise | rest] }
            | { type "rest", id int?, seconds int > 0 }
WorkoutTotals total_meters int, total_seconds int                                  ← new
Stroke        "front_crawl"|"backstroke"|"breaststroke"|"butterfly"|"kick"|"pull"|"drill"|"mixed"
```

`is_health_kit` has to be read-only: if the app could send `false`, it could unlock an Apple Health swim and the lock would mean nothing. The stored value wins; only the Phase 2 import sets it. An item the app just added has no `id`; the backend gives it one.

The backend answers 422 for: an exercise with neither distance nor duration; `rest_after_seconds` inside a set; a `rest` outside a set; a set inside a set or with no exercise; `started_at` in the future; both `pool_id` and `other_pool_name`. It answers 409 `planned_swim_already_logged` when `scheduled_swim_id` already has a log (the column is unique).

**Totals are the backend's alone (decided 24 Nov).** The rule for a swim's meters and time, with "rest counts toward time", lives only in Python. Every swim comes back with read-only `total_meters` and `total_seconds`, and `cflo.value_achieved` uses the same function. The app shows and adds up these numbers (Home's ring, My Swims' cards and graphs, personal bests) but never works them out from a workout, so the two sides can't disagree, and no shared test file is needed.

One screen needs totals before anything is saved: Log Workout's **Totals** card, while the swim is still a draft. `POST /me/swims/totals` takes a workout and returns `WorkoutTotals` without saving anything. The card calls it as the workout changes and shows "—" when the phone is offline. Swims saved offline show their totals once they've synced.

### Planned swims and invites

```text
ScheduledSwim   id int (ro), slot_id int, pool_id int (ro), pool_name str (ro),
                starts_at timestamp, ends_at timestamp (inside the slot's window),
                status "planned"|"cancelled" (by the user),
                reminder_minutes_before 15|60|120?, series_id int? (ro),
                swimming_with [{ swim_buddy_id int?, username str, display_name str? }] (ro),
                schedule_status ScheduleStatus (ro),                                   ← new
                google_event_id str?                                                   ← new
ScheduleStatus  state "on"|"cancelled"|"removed"|"pool_closed"|"partial_closure",
                message str? (the City's sentence), checked_at timestamp (last_verified_at)
PlanSwim        slot_id int, starts_at timestamp, ends_at timestamp,                  ← new (POST body)
                reminder_minutes_before 15|60|120?, repeat_weekly bool
Invite          id int, swim { pool_name, starts_at, ends_at }, from { username,       ← new
                display_name? }, status "invited"|"accepted"|"declined", created_at timestamp
```

`schedule_status` is computed by the backend (both CLAUDE.md files say so), so the app shouldn't compute it a second time. `google_event_id` is written by whoever creates the Google event; if that is the app (open question), it sends it with `PATCH`. In `swimming_with`, a person who isn't the user's buddy has `swim_buddy_id: null` and is known only by username, which `PATCH /me/profile` can change: fine for a label, not as a key.

### Goal and C.Flo (decided 24 Nov)

Goals are stored as a history of changes, and each week's result lives in C.Flo's weekly row. This is Shayan's design of 24 Nov; it replaces the goal-per-week table of `5975d35`.

**Tables**

```text
goal   id bigint, profile_id uuid,
       type "frequency"|"distance_meters"|"time_mins"|"no_goal",
       goal_value int? (null for no_goal only, > 0 otherwise),
       effective_at date (the week_start it applies from), created_at timestamp
cflo   id bigint, profile_id uuid, week_start date, score int,
       goal_id bigint? → goal (the goal in effect that week),
       value_achieved int? (in that goal's unit)
       unique (profile_id, week_start)
```

**Rules**

- **Saving a goal inserts a row.** Goal rows are never updated or deleted (except with the profile). A change applies from the current week, so `effective_at` is this week's `week_start`, as the goal sheet does today.
- **The goal for week W** is the row with the latest `effective_at` on or before W; two changes in one week → the latest `created_at` wins. No row, or a `no_goal` row, means no goal.
- **"No goal right now"** (A6, or removing a goal) saves a `no_goal` row. The database checks: `goal_value` is null when `type = 'no_goal'` and greater than 0 otherwise.
- **`cflo` holds the weekly results**: one row per user per week, with `goal_id` set to the goal in effect that week and `value_achieved` (null under `no_goal` or with no goal).
- `value_achieved` is recomputed whenever a swim in that week is saved, edited or deleted, as the backend already planned.
- **"Goal met N of the last 12 weeks"** reads the last 12 `cflo` rows joined to their goal: met when `value_achieved >= goal_value`. Weeks under `no_goal` count as neither met nor missed.
- Reading never writes, and nothing is copied from week to week.

**Two consequences to settle with it**

- `cflo.score` must allow null. A week's row exists before its score does, and who calculates the score is still open (D4).
- `cflo.goal_id` should be `ON DELETE RESTRICT` (goal rows aren't deleted anyway). Add an index on `goal(profile_id, effective_at, created_at)` for the "goal in effect" query.

**On the wire**

```text
Goal      type "frequency"|"distance_meters"|"time_mins"|"no_goal", goal_value int?,
          effective_at date (ro), created_at timestamp (ro)
GoalWeek  week_start date, goal Goal?, value_achieved int?          GET /me/goals, from cflo
CFloWeek  week_start date, score int?
```

`GET /me/goal` answers `{"goal": null}` both when there is no goal row and under `no_goal`, so the app has one "no goal" case. `PUT /me/goal` takes `{"type", "goal_value"}`, `no_goal` with no value included.

**Migration.** On `goal`: drop `week_start`, `value_achieved`, `updated_at` and `uq_goal_profile_week`; add `effective_at`, `created_at` and the `no_goal` value; allow a null `goal_value` under the new check. On `cflo`: add `goal_id` and `value_achieved`; allow a null `score`. Both tables are empty, so no data moves. It goes in `model-changes.md` with its reasoning, and `domain-model.md` changes with it.

### Swim Buddies

```text
SwimBuddy  id int (the connection), username str, display_name str?,
           status "pending_incoming"|"pending_outgoing"|"accepted"|"blocked",
           since timestamp (ro)
```

`status` is from the caller's side; the table stores requester and addressee. `since` = `responded_at` once accepted, else `requested_at`. Rows the caller declined aren't sent. A request the other person declined keeps showing to the sender as `pending_outgoing`, the usual way to avoid telling someone they were turned down. That is a product choice to confirm.

### Error codes

| Code | Status | Route |
| --- | --- | --- |
| `profile_missing` | 404 | `GET /me/profile` |
| `username_taken` | 409 | `PUT` / `PATCH /me/profile` |
| `health_swim_locked` | 409 | `PUT /me/swims/{uuid}` |
| `planned_swim_already_logged` | 409 | `PUT /me/swims/{uuid}` |
| `slot_not_found` · `slot_ended` | 422 | `POST /me/planned-swims` |
| `not_buddies` | 404 | `POST /me/planned-swims/{id}/invites` |
| `invite_no_longer_available` | 404 | invite accept or decline |
| `user_not_found` | 404 | `POST /me/buddies` |
| `cannot_add_yourself` | 400 | `POST /me/buddies` |
| `already_buddies` · `request_already_sent` · `request_pending_from_them` | 409 | `POST /me/buddies` |
| `daily_limit_reached` · `asked_too_often` | 429 | `POST /me/buddies` (the second is the after-a-decline limit the app's doc leaves unnamed) |
| `request_no_longer_available` | 404 | buddy accept, decline, block, remove |

## 4. Catalog notes for the app

Answers to the catalog questions the iOS team raised on 22 Nov (numbered as they asked them).

| # | Ask | Answer from the backend's side |
| --- | --- | --- |
| 2.2 | Indoor and outdoor at one site? | Each montreal.ca page is one pool with one `pool_type` (`pool.pool_type_id`). A site with both comes as two pools. `domain-model.md` shows one type per pool. |
| 2.6 | Audiences | **D3.** |
| 2.7 | Dated changed hours | The page gives no dated change of hours, so there is nothing to send. **The app drops that notice.** |
| 2.9 | Reason on closed days | Closed rows come from the page's JSON-LD, which has no reason. **No.** A `pool_note` of kind `hours` may say why; the app can show it beside the closed day. |
| 2.10 | `closure.until` | Only if the page states a date in a structured field. The LLM can't supply it ("Dates never come from the model", ARCHITECTURE.md). **Not for now.** |
| 2.12 | Access | **Agreed:** the backend sends free, paid and unknown; the app filters. |
| 2.14, 2.15 | `image_url`, past periods, `open_now` | **Agreed:** not sent; the app computes open now. |
| 2.1, 2.3–2.5, 2.8, 2.11, 2.13, 2.16, 2.17 | App-side mapping | Nothing needed from the backend. |

## 5. Open decisions

| # | Decision | Status | What's left |
| --- | --- | --- | --- |
| D3 | `lane_swimming` slots | **Open:** the app files them under All-Ages | Lane swimmers are PMF's main audience. Give them their own type. |
| D4 | C.Flo | **Half decided:** one `score` per week is stored | Who calculates it. |
| D6 | Error shape | **Open:** the app reads codes from `detail` | Move codes to `code`; the app shows `detail` to users. |

Decided on 23 and 24 Nov: integer ids except profiles and logged swims (UUIDs); any number of people per swim, grouped by `group_root_id`; weekly repeats as `scheduled_swim_series`; goals as a history of changes with weekly results in `cflo`; totals computed by the backend only.

### Open questions

- [ ] Adopt or reject the proposed conventions: paged lists, `/v1`, `Idempotency-Key`.
- [ ] Google Calendar: does the app or the server write the events? If the app, Google tokens stay on the phone and `CalendarConnection` isn't a server table.
- [ ] **Log in with a username (A4):** a route that returns the email for a username would let anyone collect emails. Safer: the backend takes username and password, signs in with Supabase itself, and returns the session.
- [ ] How far ahead an open-ended series makes rows (12 weeks is a guess).
- [ ] Cancel or delete: both now exist (`status: cancelled`, `DELETE ?scope`). Which does H3's Cancel use, and does a cancelled swim stay in the user's list?
- [ ] Does a declined request keep showing to the sender as pending?
- [ ] The numbers: the daily buddy-request limit (fixtures use 10), the after-a-decline limit, and the app's cap on buddies per swim.
- [ ] When can removed slots be cleaned up, given that planned swims point at them with `RESTRICT`?

## 6. Known problems

Six problems, worst first. Each has what goes wrong, a concrete case, and the fix I'd pick, with the alternative. Problems 2–5 came out of reading the 23 Nov migrations line by line. Three earlier problems were closed on 24 Nov: the two about storing goals (no way back to "no goal", and reading the goal writing to the database), by the goal design in section 3; and the totals rule running in both Swift and Python, by moving it to the backend (section 3, "My Swims").

### 1. The two sides can disagree on which week it is

**What goes wrong.** The app works out weeks with the phone's calendar: Home's goal ring (`HomeRepository`, line 49), My Swims' weekly bars (`SwimStats`) and the fixture server's `thisWeekStart` all use `dateInterval(of: .weekOfYear)`. That starts on Sunday or Monday depending on the phone's region (Monday in France or the UK). The backend will set `week_start` itself, and its clock runs in UTC.

**Case 1, first day.** A phone set to France counts Monday to Sunday; the server counts Sunday to Saturday. A swim on Sunday counts toward this week's ring on the phone and last week's `value_achieved` on the server.

**Case 2, time zone.** A swim on Saturday at 21:00 in Montréal is Sunday 02:00 UTC. If the server uses UTC, it lands in the next week.

**Why it matters.** The ring says the goal is met while the history says it wasn't, and on a Sunday, `PUT /me/goal` can make a new goal take effect from a different week than the user meant.

**Fix.** Decide one rule (Sunday start, in the profile's `timezone`, matching the fixtures) and write it in the contract. The backend computes every week boundary from `profile.timezone`, never UTC. The app uses one shared `Calendar` with `firstWeekday = 1` and the profile's time zone for all week math, and treats `week_start` from the server as the truth.

### 2. A weekly repeat with no end date never ends

**What goes wrong.** `scheduled_swim_series.last_date` is null when the City's period has no end date, and the model makes one `scheduled_swim` row per date. A series with no end means no rule for how many rows to make.

**Case 1.** "Repeat weekly" on a slot whose period has no `valid_until`: the route either makes rows forever or picks an arbitrary number nobody wrote down.

**Case 2, a new period.** The City publishes the winter timetable. Slots in the new period get new ids, and the old ones get `removed_at`. Every future row of the series still points at the old slot, so they all show "no longer on the schedule". The app's CLAUDE.md 7.4 says such a swim should move to the new slot silently.

**Fix.** Make rows only up to a horizon, the earlier of the period's end and 12 weeks ahead. A daily job extends each series and, when a slot is removed, moves the series and its future rows to the new slot with the same weekday, times and audience. Rows already logged or edited stay where they are.

### 3. The app can mark any swim as "Apple Health"

**What goes wrong.** `SwimSessionDTO` is sent whole on `PUT /me/swims/{uuid}`, `is_health_kit` included. If the route copies the body into the row, the client decides the flag.

**Case 1, unlocking.** Anyone with their own token and `curl` sends `is_health_kit: false` for an imported swim, then changes its distance.

**Case 2, faking.** They log a 10 km manual swim with `is_health_kit: true`. Phase 2 leaderboards count only Apple Health swims, ranked by distance, so the fake swim tops the board.

**Why it matters.** The lock exists for leaderboard fairness. The app hiding fields isn't a security check (the app's CLAUDE.md 8, item 4 says so too).

**Fix.** The flag is read-only: ignored on `PUT`, kept from the stored row on a replace, `false` on a new swim. Only the Phase 2 import route sets it, after checking the HealthKit workout. Add a test for each case.

### 4. Deleting the organizer's swim breaks the group

**What goes wrong.** A group is held together by `group_root_id`, which points at the first organizer's `scheduled_swim` with `ON DELETE SET NULL`. The backend's own note says the API must move the group to a new root first, but some deletes never go through that code.

**Case.** The organizer deletes their account (P7). `profile` cascades to their `scheduled_swim` rows inside Postgres, the re-rooting code never runs, and every member's `group_root_id` becomes null. Each member's swim now looks like a solo swim with no "swimming with", and nobody is told.

**Why it matters.** A group exists independently of any one member, so it shouldn't depend on one member's row surviving.

**Fix.** A `swim_group` table (id, slot, date); each `scheduled_swim` gets a `group_id`. Leaving or deleting changes nothing for the others, and an empty group can be cleaned up by a job. `invited_from_id` stays, for who invited whom.

### 5. A retried request creates a second planned swim

**What goes wrong.** Planned swims now get server ids, so creating one is a `POST`. The phone can lose its connection after the server has committed but before the answer arrives. The app then retries.

**Case.** On a weak signal at the pool, a user plans a weekly swim. The first `POST` made 12 rows and the retry makes 12 more, so Home shows every swim twice.

**Fix.** A unique constraint on `scheduled_swim(profile_id, slot_id, starts_at)`: a user can't plan the same slot at the same start twice. On conflict the route returns the existing row with 200. An `Idempotency-Key` header is the general fallback for any `POST`. Buddy requests and invites already have unique keys.

### 6. Planned swims can't show the City's changes or find their calendar event

**What goes wrong.** `ScheduledSwimDTO` has neither the computed schedule status nor `google_event_id`, though the table has the latter.

**Case 1.** The City cancels Wednesday's session. The backend knows, but the planned swim has no field for it. Either the app copies the backend's cancelled-date rule into Swift (a second copy of a backend rule, which the team avoided for totals), or no badge shows and the user goes to a closed pool.

**Case 2.** The user reinstalls the app. Its link between swims and Google Calendar events is gone, so cancelling a swim leaves its event in the calendar, or the app adds a duplicate.

**Fix.** Add `schedule_status` (read-only, computed by the backend's status function) and `google_event_id` to the DTO, and let `PATCH` set the event id.

## 7. Database design notes

Eleven choices in the 23 Nov migrations differ from how Postgres apps usually do it. Most work as long as every write goes through the API's code, and that is the pattern behind the riskiest ones: the backend bypasses RLS, so the database is the last line of defense, and here it often isn't one. Sorted by risk.

| # | Decision here | Common practice | What can go wrong | Suggested change | Effort |
| --- | --- | --- | --- | --- | --- |
| 1 | References between a user's rows don't check that both rows belong to the same user: `swim_session.scheduled_swim_id`, `scheduled_swim.series_id`, and `swim_exercise.set_id` (the set can be in another session) | Composite foreign keys, e.g. `(profile_id, scheduled_swim_id)` → `scheduled_swim(profile_id, id)`, so the database refuses a link across users | One missed check in a route lets a user attach their log to someone else's planned swim, which then "counts as logged" for the other person. With RLS bypassed, nothing else stops it | Add a unique `(profile_id, id)` on the parent tables and composite FKs on the children; `(session_id, set_id)` for exercises in a set | Low: a migration, no API change |
| 2 | A group is held together by one member's row (`group_root_id`, `ON DELETE SET NULL`), and the code must re-root it first | A group table that members point at | Problem 4: a cascade (account deletion) skips the code, and the group falls apart silently | `swim_group` table and `scheduled_swim.group_id` | Medium |
| 3 | Status and type columns (`status`, `stroke`, `goal.type`, invite status) are `VARCHAR(20)` with no CHECK; only Python validates them | A CHECK listing the values (or a native enum / lookup table). `string_enum` makes VARCHAR, but SQLAlchemy only adds the CHECK when `create_constraint=True` | A SQL fix, a future admin panel or a script writes `'Accepted'` or `'cancelld'`, and the API then crashes reading the row | Set `create_constraint=True` in `string_enum` and add the CHECKs in a migration (catalog tables too) | Low |
| 4 | One workout spread over three tables whose `position` numbers share one sequence. Unique only on `swim_set(session_id, position)`; none on exercises or rests | One ordered table for every step (`workout_item`: parent, kind, position, unique on parent + position), or a validated JSONB column, since a workout is always read and written whole | Two items get the same position or a gap, and the workout reads back in a different order than it was saved. Reading one swim takes three queries plus a merge | One `workout_item` table, or JSONB. The three tables can stay if a unique index per parent covers all three (it can't across tables), so the API rule must be tested | Medium; JSONB is the simplest to read and write |
| 5 | `updated_at` set only on insert (`swim_session`): no `onupdate`, no trigger | A trigger, or the ORM's `onupdate` as `pool.updated_at` already has | `updated_at` always equals `created_at`, so any later "what changed since" sync is wrong from the start | `sa_column_kwargs={"onupdate": utc_now}` as on `pool`, or a `moddatetime` trigger | Low |
| 6 | The buddy pair is unique through an expression index that exists only in the migration, because the tests' SQLite has no `least`/`greatest`. Who blocked is encoded by which column they're in, and a new request swaps the columns | Store the pair in a fixed order (`user_low_id < user_high_id`, plain unique) plus explicit `requested_by` and `blocked_by` columns | The model and the database differ, so the unique rule is never tested. Swapping columns rewrites who asked first, and "the addressee blocked" breaks when the requester is the one who wants to block | Ordered pair columns with a CHECK, `blocked_by`, and buddy tests on the Postgres fixture | Medium |
| 7 | `profile.id` has no foreign key to `auth.users` | Supabase's own pattern: `profile.id references auth.users(id) on delete cascade` | A user deleted from the Supabase dashboard leaves a profile and all their data behind | Add the FK; a migration can reference `auth.users` without owning the `auth` schema | Low |
| 8 | Sequential `bigint` ids sent to the app for user rows | UUIDs (v7 sorts by time) for anything exposed in an API, or ids hidden behind them | Ids reveal how many swims and buddy rows exist, and invite guessing. Authorization still blocks access, so this is information leakage, not a breach | Accept for now; if ids change later, change them before launch | High to change now; low risk |
| 9 | Indexes on `profile_id` only | Composite indexes for the main queries | `GET /me/swims` newest first and planned swims by date sort in memory once a user has hundreds of rows | `(profile_id, started_at DESC)` on `swim_session`, `(profile_id, starts_at)` on `scheduled_swim` | Low |
| 10 | Rate-limit state kept in the buddy row (`declined_count`, an overwritten `requested_at`) | A small log of requests, or a rate limiter | Each re-request overwrites the last one, so "requests today" and "declines" can't be audited or adjusted | A `swim_buddy_request` log table, if the limits matter | Low |
| 11 | `user_schedule` kept with nothing pointing at it | Drop tables no code uses | The next person builds on it, thinking it's the calendar | Drop it in its own migration | Low |

Not listed because it's a deliberate, documented trade-off: RLS on with no policies, and all authorization in FastAPI. It's common for a backend that owns the connection. It's also why rows 1 and 4 matter more here than in a Supabase app that uses RLS policies.
