# PMF API contract

**Status: reviewed** (Shayan, 2026-11-25 to 27). The conventions, routes, DTOs and models are agreed, except the items left in section 5 (C.Flo's calculation, the Swim Times UX session). Google Calendar was decided on 2026-11-29 (sections 2 and 3, and the domain model's section 4). Built so far: `GET /health/*`, `GET /v1/me`, the public catalog reads (`GET /v1/pools`, `GET /v1/pools/{id}`, `GET /v1/pools/{id}/slots/{slot_id}/dates`), the profile routes (`GET` / `PUT` / `PATCH /v1/me/profile`, `GET /v1/usernames/{username}`, `DELETE /v1/me`), logged swims (`GET` / `PUT` / `DELETE /v1/me/swims`, `POST /v1/me/swims/totals`), goals (`GET` / `PUT /v1/me/goal`, `GET /v1/me/goals`, `GET /v1/me/cflo`), and Swim Buddies (`GET` / `POST /v1/me/buddies`, accept, decline, block, unblock, and `DELETE /v1/me/buddies/{id}`), and planned swims (`GET` / `PUT` / `PATCH` / `DELETE /v1/me/planned-swims`, `PUT /v1/me/planned-series/{uuid}`), and invites (`POST /v1/me/planned-swims/{id}/invites`, `GET /v1/me/planned-swims/invites`, accept, and decline), and notifications (`GET /v1/me/notifications`, `POST /v1/me/notifications/read`), and Google Calendar (`POST` / `GET` / `DELETE /v1/me/calendar/connection`, `GET /v1/me/calendar/busy`, `POST /v1/me/calendar/sync`, restore, and dismiss). Proposed 2026-12-05 (not reviewed yet): the `swim_invite` and `buddy_request` notice kinds (section 3, "Calendar and notifications"). Phase 2, proposed on the `health-kit` branch (2026-12-03, not reviewed yet): the Apple Health import (`PUT /v1/me/health-workouts/{uuid}`) and the weekly leaderboards (`GET /v1/me/leaderboards/{board}`, with the two opt-ins on `PATCH /v1/me/profile`).
**Status: reviewed** (Shayan, 2026-11-25 to 27). The conventions, routes, DTOs and models are agreed, except the items left in section 5 (C.Flo's calculation, the Swim Times UX session). Google Calendar was decided on 2026-11-29 (sections 2 and 3, and the domain model's section 4). Built so far: `GET /health/*`, `GET /v1/me`, the public catalog reads (`GET /v1/pools`, `GET /v1/pools/{id}`, `GET /v1/pools/{id}/slots/{slot_id}/dates`), the profile routes (`GET` / `PUT` / `PATCH /v1/me/profile`, `GET /v1/usernames/{username}`, `DELETE /v1/me`), logged swims (`GET` / `PUT` / `DELETE /v1/me/swims`, `POST /v1/me/swims/totals`), goals (`GET` / `PUT /v1/me/goal`, `GET /v1/me/goals`, `GET /v1/me/cflo`), and Swim Buddies (`GET` / `POST /v1/me/buddies`, accept, decline, block, unblock, and `DELETE /v1/me/buddies/{id}`), and planned swims (`GET` / `PUT` / `PATCH` / `DELETE /v1/me/planned-swims`, `PUT /v1/me/planned-series/{uuid}`), and invites (`POST /v1/me/planned-swims/{id}/invites`, `GET /v1/me/planned-swims/invites`, accept, and decline), and notifications (`GET /v1/me/notifications`, `POST /v1/me/notifications/read`), and Google Calendar (`POST` / `GET` / `DELETE /v1/me/calendar/connection`, `GET /v1/me/calendar/busy`, `POST /v1/me/calendar/sync`, restore, and dismiss). Phase 2, proposed on the `health-kit` branch (2026-12-03, not reviewed yet): the Apple Health import (`PUT /v1/me/health-workouts/{uuid}`) and the weekly leaderboards (`GET /v1/me/leaderboards/{board}`, with the two opt-ins on `PATCH /v1/me/profile`).
**Status: reviewed** (Shayan, 2026-11-25 to 27). The conventions, routes, DTOs and models are agreed, except the items left in section 5 (the Swim Times UX session). C.Flo's calculation was decided on 2026-12-01 (section 3, "C.Flo"). Google Calendar was decided on 2026-11-29 (sections 2 and 3, and the domain model's section 4). Built so far: `GET /health/*`, `GET /v1/me`, the public catalog reads (`GET /v1/pools`, `GET /v1/pools/{id}`, `GET /v1/pools/{id}/slots/{slot_id}/dates`), the profile routes (`GET` / `PUT` / `PATCH /v1/me/profile`, `GET /v1/usernames/{username}`, `DELETE /v1/me`), logged swims (`GET` / `PUT` / `DELETE /v1/me/swims`, `POST /v1/me/swims/totals`), goals (`GET` / `PUT /v1/me/goal`, `GET /v1/me/goals`, `GET /v1/me/cflo`), and Swim Buddies (`GET` / `POST /v1/me/buddies`, accept, decline, block, unblock, and `DELETE /v1/me/buddies/{id}`), and planned swims (`GET` / `PUT` / `PATCH` / `DELETE /v1/me/planned-swims`, `PUT /v1/me/planned-series/{uuid}`), and invites (`POST /v1/me/planned-swims/{id}/invites`, `GET /v1/me/planned-swims/invites`, accept, and decline), and notifications (`GET /v1/me/notifications`, `POST /v1/me/notifications/read`), and Google Calendar (`POST` / `GET` / `DELETE /v1/me/calendar/connection`, `GET /v1/me/calendar/busy`, `POST /v1/me/calendar/sync`, restore, and dismiss).

This file is part of the shared contract in `docs/contract/` of the backend repo:

- `domain-model.md`: the entities (the UML, as text).
- `api-contract.md` (this file): the conventions, every route, and each route's request and response DTOs, with the rules a type can't express.
- `openapi.json`: generated from the FastAPI code, never hand-edited. It is the exact reference for the shapes below. A test fails when the file and the code disagree.

The contract changes only through a pull request to the backend repo, reviewed by both sides. The iOS repo keeps no copy: its agents and people read this folder (in a checkout of this repo, or on GitHub).

## 1. Conventions

These rules apply to every route. Rows marked **agreed** are what both repos do since 23 Nov. Rows marked **proposed** aren't adopted yet.

| Topic | Rule | Status |
| --- | --- | --- |
| Keys and enum values | snake\_case keys; enum values are snake\_case strings. The app ignores values it doesn't know, so the backend may **add** values but never rename or remove one. | agreed |
| Field names | The table's column name and type, on both sides (`distance_meters`, `rest_after_seconds`, `is_health_kit`, `goal_value`). Units stay in the name. Spelling is **meters**, as in the columns. | agreed (`9a4ba4a`) |
| Ids | **Catalog rows** (pools, slots, periods, regions, notes): integers made by the database. **Every user-owned row: a UUID** (decided 2026-11-25, replacing the 23 Nov integers; the migration isn't written yet). Whoever creates the row makes its id: the app for rows the user creates (logged swims and their workout steps, planned swims and series, goals), the backend for rows it creates itself (buddy connections, invites, the copy of a swim made when an invite is accepted, C.Flo weeks, notifications). Profiles use the Supabase user id. Version 7 UUIDs are preferred (they sort by time, which keeps indexes tidy); version 4 is accepted. The app keeps `WireID` only for the catalog's integers. A row owned by someone else answers 404, not 403. | agreed |
| Timestamps | RFC 3339 with an offset. The backend answers in UTC; Pydantic may add microseconds, which `JSONCoding` already reads. | agreed |
| Dates, times, weeks | Dates `"YYYY-MM-DD"`; catalog times `"HH:MM:SS"`, Montréal wall clock. **A week starts on Monday** (decided 2026-11-25). A user's own weeks (goals, C.Flo) run from Monday 00:00 in their profile's `timezone`. **Leaderboard weeks are the same for everyone:** they reset Monday 00:00 Montréal time (`America/Toronto`), set once in the backend's settings. Today every user is in Montréal, so the two match; the profile time zone is kept so another city wouldn't need a redesign. The backend works out every `week_start` and the app uses the one it receives. | agreed |
| Null vs missing | Every response field is always present, `null` when unknown. `PUT` sends the whole object, `PATCH` only what changes. | agreed in practice |
| Read-only fields | The backend fills them and ignores them on writes: `pool_name`, `week_start`, `value_achieved`, `swimming_with`, ids it assigns, swim totals, timestamps. | agreed |
| Lists | Small lists are bare arrays. Lists that grow with use (swims, planned swims, notifications) return `{"items": [...], "next_cursor": null}` and take `?limit` and `?cursor`. The backend may send everything in one page at first (`next_cursor: null`); paging can then be switched on without changing the shape. | agreed (2026-11-25) |
| Writes | Rows the app creates are written with `PUT /{uuid}`: 201 when created, 200 when replaced, so a retried request can't make a second row. Rows the backend creates come from `POST` (a buddy request, an invite, accepting one), with an optional `Idempotency-Key` header: a retried request with the same key returns the first answer instead of creating another row. `DELETE` answers 204, also when the row is already gone. | agreed |
| Errors | **One envelope for every error status** (decided 2026-11-27, in the spirit of RFC 9457): `{"code": "already_buddies", "detail": "You're already Swim Buddies.", "data": null, "fields": null}`. `code` drives the app's logic and **its own localized message**; `detail` is an English fallback for codes the app doesn't know yet. `data` holds machine-readable extras (e.g. `already_planned` sends the existing swim's id). FastAPI's validation errors are wrapped by one exception handler as `code: "validation_error"` with `fields: [{"path", "message"}]`. 429 sends `Retry-After`. | agreed (D6; envelope 2026-11-27) |
| Catalog caching | `GET /pools` and `GET /pools/{id}` send an `ETag` (a version tag computed from the response, so it changes when an import changes the catalog or a new day enters the window; each URL has its own). The app sends it back as `If-None-Match`; the backend answers 304 with no body if nothing changed. | agreed (2026-11-26) |
| Auth | `Authorization: Bearer <Supabase access token>` on every `/me` route; catalog and `/health` are public. | agreed |
| Schemas | The backend's Pydantic models are the source of truth for every request and response shape (the workout's in `app/models/user/workout.py`). FastAPI's OpenAPI document is exported to `docs/contract/openapi.json`, and a test fails when the export no longer matches the models. This file keeps the readable examples and the rules a schema can't express, and points to `openapi.json` for exact types. The iOS app writes its `Codable` types against it (or generates them). No schema check in the database. | agreed (2026-11-26; export and test built for the routes that exist) |
| Versioning | The API lives under `/v1`, and the app's `API_BASE_URL` ends in `/v1`. A released app can't be forced to update, so a breaking change later goes to `/v2` beside `/v1`. | agreed |

## 2. Endpoints

Phase 1 needs 39 routes. Built: `GET /health/*`, `GET /v1/me`, and the three public catalog reads. "Now" means the app already calls the route against fixtures; "S5" means Plan a swim needs it, and since the tables for planned swims, series and invites now exist, those routes can be fixed now too. Paths sit under `/v1`.

| Method and path | Auth | Request | Success | Errors | When |
| --- | --- | --- | --- | --- | --- |
| `GET /pools` | public | `?days` (0–7, default 0), `If-None-Match` (optional) | 200 `[Pool]` by name, each with `days` for the next `days` days (none at 0); `ETag`, or 304 with no body when unchanged | 422 when `days` is outside 0–7 | now |
| `GET /pools/{id}/slots/{slot_id}/dates` | public | `?from`, `?to` (dates; at most the slot's period) | 200 `[date]`: the dates this slot can be planned on (it runs that day, not cancelled, pool not closed, not past) | 404, 422 | S5 date picker |
| `GET /pools/{id}` | public | `If-None-Match` (optional) | 200 `PoolDetail`: the pool, its next 7 days and its periods; `ETag` or 304 | 404 | now |
| `GET /me` | token | — | 200 `AuthUser`, unchanged | 401 | exists |
| `GET /me/profile` | token | — | 200 `Profile` | 404 `profile_missing`: signed in but onboarding not finished (the app resumes it) | now |
| `PUT /me/profile` | token | `ProfileCreate` | 201 `Profile` | 409 `username_taken` | sign-up (A2) |
| `PATCH /me/profile` | token | any of `username`, `display_name`, `timezone`, `on_leaderboards`, `on_public_leaderboard` | 200 `Profile` | 409 `username_taken` | Username and Password; the leaderboard switches (Phase 2) |
| `GET /usernames/{username}` | public, rate-limited | — | 200 `{"available": bool}` | 422 | sign-up (A2) |
| `DELETE /me` | token | — | 204 (revokes the Google Calendar connection first) | — | P7 |
| `GET /me/swims` | token | `?limit`, `?cursor` | 200 page of `SwimSession`, newest first | — | now |
| `PUT /me/swims/{uuid}` | token | `SwimSession` | 201 or 200, whole workout replaced | 422, 409 `health_swim_locked` | now |
| `DELETE /me/swims/{uuid}` | token | — | 204 | — | now |
| `POST /me/swims/totals` | token | `Workout` | 200 `WorkoutTotals`; saves nothing | 422 | Log Workout's Totals card |
| `PUT /me/health-workouts/{healthkit_uuid}` | token | `HealthWorkoutIn` | 201 `HealthWorkout`: the swim log is created; 200 with its swim when this workout was already imported (nothing changes) | 422, 409 `id_conflict`, 404 `profile_missing` | Phase 2: Apple Health import |
| `GET /me/leaderboards/{board}` | token | `board`: `buddies` or `public` | 200 `Leaderboard` for this week | 409 `not_on_board`, 404 `profile_missing` | Phase 2: Leaderboards page |
| `GET /me/planned-swims` | token | `?from`, `?to`, `?cursor` | 200 page of `ScheduledSwim` | — | now |
| `PUT /me/planned-swims/{uuid}` | token | `PlanSwim` | 201 `ScheduledSwim`; 200 with the same swim when the same body is sent again | 422 `slot_not_found`, `slot_ended`, `slot_not_on_date`, `session_cancelled`, `starts_in_past`, `parts_not_joined`; 409 `already_planned`, `id_conflict` | S5 |
| `PUT /me/planned-series/{uuid}` | token | `PlanSeries` | 201 `[ScheduledSwim]`, one per date; 200 with the same rows when the same body is sent again | the same as above | S5 "Repeat weekly" |
| `PATCH /me/planned-swims/{id}` | token | any of `starts_at`, `ends_at` | 200 `ScheduledSwim` | 422 | S5, H3 |
| `DELETE /me/planned-swims/{id}` | token | `?scope=this` (default) or `future` (this date and every later one in its series) | 204 | — | H3, H5 |
| `POST /me/planned-swims/{id}/invites` | token | `{"swim_buddy_ids": [uuid]}` | 201 `[Invite]`; someone already invited to this swim gets the existing invite back | 404 `not_buddies` | H4 |
| `GET /me/planned-swims/invites` | token | — | 200 `[Invite]` sent to the user, still `invited` | — | notices |
| `POST /me/planned-swims/invites/{id}/accept` | token | — | 201 `ScheduledSwim` (the user's own copy), or 200 with the swim they already had, now covering the union of the sessions and in the group | 404 `invite_no_longer_available` | notices |
| `POST /me/planned-swims/invites/{id}/decline` | token | — | 204 | 404 `invite_no_longer_available` | notices |
| `GET /me/goal` | token | — | 200 `{"goal": Goal \| null, "next_goal": Goal \| null, "week_start": date, "value_achieved": int, "week_target": int \| null}`: the goal in effect this week (null under no\_goal), the change saved for next Monday if any, this week's progress from `cflo` (0 when there is no row yet), and this week's target (see "Week target") | — | now, Home's ring |
| `PUT /me/goal` | token | `{"id", "type", "goal_value"}` | 201 `Goal`; 200 with the same goal when the same body is sent again | 422, 409 `id_conflict` | now |
| `GET /me/goals` | token | `?weeks=12` | 200 `[GoalWeek]`, one per past week, from cflo, with `value_achieved` and `week_target` | — | H1 "Goal met N of the last 12 weeks" |
| `GET /me/cflo` | token | `?weeks=30` | 200 `[CFloWeek]`: the last `weeks` finished weeks since the first goal, oldest first, computed on request (section 3, "C.Flo"); `[]` before the first finished week with a goal | — | now |
| `GET /me/buddies` | token | — | 200 `[SwimBuddy]` (no rows the user declined) | — | now |
| `POST /me/buddies` | token | `{"username"}` | 201 `SwimBuddy` | buddy codes, section 3 | now |
| `POST /me/buddies/{id}/accept` · `/decline` · `/block` | token | — | 200 `SwimBuddy` (accept) or 204 | 404 `request_no_longer_available` | now |
| `DELETE /me/buddies/{id}/block` | token | — | 204 (unblocked: the row is gone and either person can ask again) | 404 | Swim Buddies |
| `DELETE /me/buddies/{id}` | token | — | 204 | — | now |
| `GET /me/notifications` · `POST /me/notifications/read` | token | `{"ids": [uuid]}` | page of `Notification`, newest first · 204 | — | calendar notices (Phase 1, 2026-11-29); other notices with their features |
| `POST /me/calendar/connection` | token | `{"code"}`: Google's one-time server auth code | 201 `CalendarConnection`; the PMF calendar is made and the user's future planned swims are added | 422 `invalid_auth_code`, `missing_scopes` | P6 |
| `GET /me/calendar/connection` | token | — | 200 `CalendarConnection` | 404 `calendar_not_connected` | P6, S5 |
| `DELETE /me/calendar/connection` | token | `?remove_calendar=true\|false` (default false) | 204 | — | P6 |
| `GET /me/calendar/busy` | token | `?from`, `?to` (timestamps, at most 12 weeks apart) | 200 `[BusyInterval]` from the user's primary calendar | 409 `calendar_not_connected`, `calendar_needs_reconnect`; 503 `calendar_unavailable` | S5 conflict warning |
| `POST /me/calendar/sync` | token | — | 204; what it finds arrives as notifications | 409 `calendar_not_connected`, `calendar_needs_reconnect` | the app opens |
| `POST /me/planned-swims/{id}/calendar/restore` | token | — | 200 `ScheduledSwim`: the event is written again at the swim's time | 409 `calendar_not_connected`, `calendar_needs_reconnect` | calendar notices |
| `POST /me/planned-swims/{id}/calendar/dismiss` | token | — | 200 `ScheduledSwim`: kept without an event (only after the user deleted it; changes nothing otherwise) | — | calendar notices |

**Planned swims are created with `PUT`**, like logged swims: the app makes the id, so a retry on a weak signal can't plan the same swim twice. One route per kind of resource (decided 2026-11-26): `PUT /me/planned-swims/{uuid}` creates one swim, and the uuid is that swim's id. `PUT /me/planned-series/{uuid}` creates a weekly repeat, and the uuid is the series' id; each date's swim gets an id derived from it (UUID version 5 of the series id and the date), so a retry always produces the same ids and every swim can then be read, changed or deleted at `/me/planned-swims/{id}`. A `PUT` only creates: the same body again answers 200 with the first result, and a different body on an existing id answers 409 `id_conflict`. Changes go through `PATCH`. Leaving a group or deleting "this and all future" are both `DELETE` with a scope.

**Google Calendar is the backend's job** (decided 2026-11-29; the domain model's section 4 has the rules). The app connects once: it shows Google's consent screen with GoogleSignIn, gets a one-time server auth code, and sends it to `POST /me/calendar/connection`. From then on the backend writes every planned swim's event in the same request that plans, changes or cancels the swim, so the app never calls Google and the plan routes take no calendar field. `POST /me/calendar/sync` is called when the app opens; calls closer together than the limit in `limits.py` answer 204 without asking Google. Reconnecting with another Google account replaces the connection and makes a new PMF calendar.

**A swim can cover back-to-back sessions** (decided 2026-11-30; replaces the `join_id` draft). `PlanSwim` and `PlanSeries` take `slot_ids`, one or more, in order. One id is an ordinary swim. Two or more must be the same pool and the same Montréal date, each next session starting 0 to 15 minutes after the previous one ends (`MAX_JOIN_GAP_MINUTES`). Otherwise 422 `parts_not_joined`. Overlapping sessions never join. Audiences may differ; each part comes back with its own audience. The start has to sit inside the first session and the end inside the last. `PATCH` changes only those overall times. There is no `join_id`, no `/me/planned-joins`, and no `scope=join`.

On a weekly repeat, a date gets the sessions that run that day. A date missing one is a shortened swim and writes `swim_shortened`. The daily series job, when it exists, does the same. One invite covers the whole swim. Accepting copies every session that still runs; a session that doesn't is skipped and the invitee gets `swim_shortened`. If the invitee already planned some of those sessions, those swims merge into one: it keeps their earliest swim's id, covers the union of the sessions, and takes the earlier start and the later end. The others are deleted, with their calendar events. A City cancellation in the next 48 hours writes `swim_shortened` and leaves the part in place. The Google event stays one per swim and ends with the last session still running.

**Impossible plans are refused** (decided 2026-11-26). One swim per user per session: a unique `(profile, slot, date)` answers 409 `already_planned` with the existing swim's id (a double tap or a second device). A date the slot doesn't run on (wrong weekday, outside its period) is 422 `slot_not_on_date`; a session the City already cancelled is 422 `session_cancelled`; a start in the past is 422 `starts_in_past`. Dates and times are compared in Montréal time. These checks are the backend's safety net: **the app never offers such a plan in the first place** (its date picker shows only dates the slot runs on, not cancelled, not past, and not already planned), so a user should never see these errors.

**Invites converge instead of duplicating** (decided 2026-11-26). Inviting someone already invited to the swim returns the existing invite (unique on swim and invitee). Accepting an invite for a session the invitee had already planned on their own joins that swim to the group instead of making a second copy.

**Each person owns their own swim; nobody owns the group** (decided 2026-11-26). When anyone in a group, the organizer included, cancels their swim or changes its time, only their own swim changes: they leave the group, and everyone still in it gets a notification ("Sam can't make it") and decides whether they still want to go. Their swims stay as they are. A group lives on while at least two people are in it; with one left, that person's swim becomes a solo swim. This needs the `swim_group` table (section 6, problem 4), so no member's row holds the group together.

**Cancelling a planned swim deletes it** (decided 2026-11-26): there is no cancelled state. `DELETE ?scope=this` removes one date; `?scope=future` removes that date and every later one in its series, and ends the series. Earlier dates and logged swims are never touched: a logged swim keeps its own date, time and pool, and only loses its link to the planned swim. A user's history is their logged swims and nothing else. (A swim the City cancels is different: it stays, with `schedule_status` saying so.)

**Invites live under planned swims** (decided 2026-11-26). In FastAPI, the fixed `/me/planned-swims/invites` routes are declared before `/me/planned-swims/{uuid}`, so "invites" is never read as a swim id.

**Buddy and invite actions stay as action routes** (`/accept`, `/decline`, `/block`): each has its own rules (a decline is kept and counted, a block hides the row from the other person), which a plain `PATCH {"status"}` would hide.

## 3. DTOs

Types below: `int`, `str`, `bool`, `uuid`, `date` ("YYYY-MM-DD"), `time` ("HH:MM:SS"), `timestamp` (RFC 3339), `T?` = may be null. *ro* = read-only. Changes from the app's DTOs as of commit 9a4ba4a are marked with ←.

### Catalog (public, scraper-owned)

Only rows with `removed_at` null are sent. **The schedule comes as dated days, worked out by the backend** (decided 2026-11-26): the app displays them and never works out weekdays, periods, cancellations or closures itself. The list carries as many days as it asks for; one pool's detail always carries 7, plus the periods that Plan a swim needs.

```text
Pool          id int, source_id str, name str, source_url str,
              region { id int, code str, name str }          official name, never shortened
              pool_type { code "PISI"|"PIEX", name str }      one per pool
              street_address str, postal_code str?, latitude float, longitude float,
              phone str?, access "free"|"paid"|"unknown", fees_note str?,
              external_schedule_url str?,
              closure { notice str, source "page_alert"|"description" }?
              last_verified_at timestamp                     last successful check
              days [PoolDay]                                 ← new: ?days days from today
PoolDetail    Pool, with days always the next 7, plus                              ← new
              opening_hours [OpeningHours], periods [SwimPeriod], notes [PoolNote],
              upcoming [{ date date, state SessionState, notice str }]          ← new
PoolDay       date date, weekday "monday".."sunday", closed bool,                   ← new
              notice str? (why it's closed or changed), sessions [Session]
Session       slot_id int (stable), start_time time, end_time time,                ← new
              audience "everyone"|"adults"|"families"|"children"|"seniors"|"other",
              lanes "yes"|"no"|"unknown", audience_label str, min_age int?, max_age int?,
              lane_count int?, state SessionState, notice str?,
              original_start_time time?, original_end_time time? (when changed),
              source "page"|"llm"
SessionState  "on"|"cancelled"|"pool_closed"|"partial_closure"|"changed"        ← new
OpeningHours  weekday str?, opens time, closes time, valid_from date?, valid_until date?,
              is_closed bool
SwimPeriod    id int, activity str, label str, valid_from date, valid_until date?,   ← changed
              slots [SwimSlot]                               periods covering the next 7 days
SwimSlot      id int (stable), weekday "monday".."sunday", start_time time,         ← changed
              end_time time, audience …, lanes …              the weekly rule, no dates
PoolNote      id int, kind "closure"|"partial_closure"|"lanes"|"access"|"hours"|"general",
              text str, language str, possibly_stale bool, needs_review bool
```

**`days` (decided 2026-11-26).** Each `PoolDay` is one date from today, in Montréal time, in order, with that date's weekday, and lists every free-swim session on it, cancelled ones included, so the app can show "Cancelled" rather than hiding it. Each session's `state` (decided 2026-11-27) uses the same words as a planned swim's `schedule_status`: `on`; `cancelled` (the City cancelled that session); `pool_closed`; `partial_closure` (the pool is closed for part of the session, e.g. 12:00–14:00 for a meet); `changed` (the City moved its times: `start_time` and `end_time` are the new ones and `original_start_time` / `original_end_time` the old). `notice` holds the City's sentence. Times are Montréal wall clock on that date. A day the pool is closed has `closed: true`, the reason in `notice`, and no sessions; a day with no free swim has `closed: false` and no sessions. The backend builds the days from the period covering each date (if two overlap, the one with the later `valid_from` wins), the slots on that weekday, the City's cancellations and the closures, with the same function that computes a planned swim's `schedule_status`, so the two can't disagree.

**How the app uses it.** For now the Swim Times list always asks `GET /pools?days=7` (decided 2026-11-27): one download and one cached copy serve every filter, and with about 50 pools it is a few KB compressed. Pool detail calls `GET /pools/{id}`. The app reloads when the date changes (back in the foreground on a new day, or at midnight while open), so "today" is never yesterday. The 7-day cap lives in `app/core/limits.py`.

**`periods` (detail only).** Plan a swim needs the weekly rule and when it ends: "Repeat weekly" repeats a slot until its period's `valid_until`. Only the periods covering the next 7 days are sent (usually one; two when the current one ends within the week and the next is already published); later timetables are never sent. A `SwimSlot` is the rule only: its dates and cancellations are in `days`. `cancelled_on` and `is_cancelled` leave the wire (one date per slot couldn't express two cancellations). `opening_hours` follow the same 7-day window.

**`upcoming` (detail only, decided 2026-11-27)** lists the closures and changes the City has already announced for dates after the 7 days (e.g. "Closed 15 December for maintenance"), soonest first, for pool detail's "Coming up" section. Only notices, never a timetable, so later schedules still aren't sent. Empty when nothing is announced.

**Plan a swim's date picker** (decided 2026-11-27) calls `GET /pools/{id}/slots/{slot_id}/dates`, which uses the same function that refuses impossible plans, so what the picker offers and what the backend accepts can't differ. When the user is signed in, the app also hides the dates they already planned. It covers dates beyond the 7 days in `days`.

`image_url` stays out of the response. `lanes` replaces the `lane_swimming` audience (decided 2026-11-26; built 2026-12-04: the value comes from the slot's own `lanes` column, and one time is one session).

### Profile

```text
Profile        id uuid (ro), username str, email str (ro, from the token),
               display_name str?, timezone str (IANA), created_at timestamp (ro),
               on_leaderboards bool (false), on_public_leaderboard bool (false)    ← Phase 2
ProfileCreate  username str, display_name str?, timezone str
```

The two leaderboard switches are changed with `PATCH /me/profile` (section 3, "Apple Health and leaderboards").

Matches the `profile` table since `5975d35` (no avatar, optional display name, usernames unique ignoring case). `home_region_id` stays off the wire until a screen uses it.

### My Swims

```text
SwimSession   id uuid (made by the app), started_at timestamp (not in the future),
              pool_id int?, pool_name str? (ro), other_pool_name str?,
              pool_length_meters int (25), notes str?,
              is_health_kit bool (ro)                                              ← read-only
              scheduled_swim_id uuid?, workout Workout,
              total_meters int (ro), total_seconds int (ro)                        ← new
              updated_at timestamp (ro)                                            ← new
Workout       { version int (1, ro), items [WorkoutItem] (order = array order) }  ← new (JSONB)
WorkoutItem   Exercise | Rest | Set                         (top level)
SetItem       SetExercise | Rest                            (inside a set)
Exercise      { type "exercise", id uuid, stroke Stroke, distance_meters int?, duration_seconds int?,
                repeat_count int (1), rest_after_seconds int? }   rest after each repeat
SetExercise   Exercise without rest_after_seconds
Rest          { type "rest", id uuid, seconds int }
Set           { type "set", id uuid, rounds int (1), items [SetItem] (at least one exercise) }
WorkoutTotals total_meters int, total_seconds int                                  ← new
Stroke        "front_crawl"|"backstroke"|"breaststroke"|"butterfly"|"kick"|"pull"|"drill"|"mixed"
```

`is_health_kit` has to be read-only: if the app could send `false`, it could unlock an Apple Health swim and the lock would mean nothing. The stored value wins; only the Phase 2 import sets it. **On an Apple Health swim every value read from Health is locked** (decided 2026-11-25): a changed `started_at` answers 409 `health_swim_locked`, and `total_meters` / `total_seconds` keep Health's figures whatever the workout adds up to. The pool, notes, workout (strokes and steps) and planned-swim link can be completed. Every workout item has a UUID the app makes, so a replace keeps each step's identity.

**Input and output are separate models (decided 26 Nov).** The route takes `SwimSessionIn` and returns `SwimSessionOut`. `SwimSessionIn` has no read-only fields at all (`pool_name`, `is_health_kit`, the totals, `updated_at`), so the route can't copy them into the row by mistake. If the app sends one anyway, the backend **ignores it** rather than answering 422, so the app can send back the object it received. The same split applies to every DTO with read-only fields.

**Input limits (decided 26 Nov).** Per exercise: distance 1–10,000 m, duration 1 s–4 h, rest 1 s–1 h. Over a limit is 422. Every hard-coded limit (these ranges, repeats and rounds up to 50, the goal wheel ranges, buddy request limits) lives in one place, `app/core/limits.py`, as named constants that the Pydantic models read. The database CHECKs only guard what can never change (above 0), so editing a limit is a one-file change with no migration.

**Ids the app makes are never trusted (decided 26 Nov).** Every lookup is filtered by the signed-in user. A `PUT` with another user's swim id answers 404, so nobody learns that the id exists. Item ids only need to be unique within their swim; duplicates in one request answer 422.

**A swim with no workout is allowed (decided 26 Nov).** It is saved and listed and adds 0 m and 0 time. **It doesn't count toward any goal** (changed 2026-12-01): it is under 15 minutes and 300 m (see "Which swims count" under Goals).

**Size caps (decided 26 Nov).** At most 100 top-level items and 30 items per set; over that is 422. The caps live in `app/core/limits.py` with the other limits, plus a request body size limit.

**The workout is one JSONB column on `swim_session` (decided 26 Nov),** replacing the `swim_set`, `swim_exercise` and `swim_set_rest` tables. It is always saved and read whole and nothing points at an item, so a document column fits, and order is simply the array order. Pydantic checks its shape on the way in. The format (decided 26 Nov) is the `Workout` shape above:

```json
{ "version": 1,
  "items": [
    { "type": "exercise", "id": "…", "stroke": "front_crawl", "distance_meters": 400,
      "duration_seconds": 480, "repeat_count": 1, "rest_after_seconds": 30 },
    { "type": "rest", "id": "…", "seconds": 120 },
    { "type": "set", "id": "…", "rounds": 4, "items": [
        { "type": "exercise", "id": "…", "stroke": "kick", "distance_meters": 50,
          "duration_seconds": null, "repeat_count": 2 },
        { "type": "rest", "id": "…", "seconds": 20 } ] } ] }
```

- `type` names the object (a discriminated union: Pydantic `Field(discriminator="type")`, a Swift `Codable` enum switching on `type`, matching the app's `WorkoutItem` and `SwimSetItem`).
- A `rest` can stand at the top level (a break between blocks, once) or inside a set (every round). An exercise's `rest_after_seconds` is different: it follows each of its repeats.
- Order is the array order. Units are in the key names; values are whole numbers.
- Optional keys may be left out when saving; the backend always sends every key back, `null` when empty.
- Unknown or misplaced keys inside the workout answer 422 (unlike the swim's read-only fields, which are ignored), because dropping them would silently lose data.
- `version` is stored with each workout so a later format change can upgrade old documents on read. The app sends back what it got (1 for a new swim).
- Each item has a UUID the app makes, unique within the swim, so lists keep their identity across a save.
- No workout is `{"version": 1, "items": []}`, never `null`.

**Totals are columns, not part of the JSON (decided 26 Nov).** `swim_session.total_meters` and `total_seconds` are integer columns that the backend computes from the workout in Python and writes in the same transaction on every save. Goals, C.Flo and leaderboards sum them by week in plain SQL, and the client can't send them because they aren't in the workout it writes. If the totals rule ever changes, a script recomputes the columns from the stored workouts. An Apple Health swim (Phase 2) stores Health's distance there, locked.

**Two devices editing one swim: later (decided 26 Nov).** The last save wins for now. If it becomes a problem, the fix is optimistic concurrency: the app sends the `updated_at` it read (or an `If-Match` header), and the backend answers 412 when the row changed since.

The backend answers 422 for: an exercise with neither distance nor duration; a set inside a set or with no exercise; any unknown or misplaced key inside the workout (such as `rest_after_seconds` inside a set); a number outside its limit; `started_at` in the future; both `pool_id` and `other_pool_name`. It answers 409 `planned_swim_already_logged` when `scheduled_swim_id` already has a log (the column is unique).

**Totals are the backend's alone (decided 24 Nov).** The rule for a swim's meters and time, with "rest counts toward time", lives only in Python. Every swim comes back with read-only `total_meters` and `total_seconds`, and `cflo.value_achieved` sums the same columns over the swims that count (see "Which swims count" under Goals). The app shows and adds up these numbers (Home's ring, My Swims' cards and graphs, personal bests) but never works them out from a workout, so the two sides can't disagree, and no shared test file is needed.

One screen needs totals before anything is saved: Log Workout's **Totals** card, while the swim is still a draft. `POST /me/swims/totals` takes a workout and returns `WorkoutTotals` without saving anything. The card calls it as the workout changes and shows "—" when the phone is offline. Swims saved offline show their totals once they've synced.

### Planned swims and invites

```text
ScheduledSwim   id uuid (made by the app),
                parts [{ slot_id int, position int, audience str, schedule_status }] (ro),
                pool_id int (ro), pool_name str (ro),
                starts_at timestamp, ends_at timestamp (start in the first session, end in the last),
                series_id uuid? (ro),
                swimming_with [{ swim_buddy_id uuid?, username str, display_name str? }] (ro),
                schedule_status ScheduleStatus (ro),
                calendar_state "none"|"pending"|"synced"|"removed_by_user"|"moved_by_user" (ro)
ScheduleStatus  state "on"|"cancelled"|"removed"|"pool_closed"|"partial_closure"|"changed"|"shortened",
                message str? (the City's sentence), checked_at timestamp (last_verified_at)
PlanSwim        slot_ids [int] (1+), starts_at timestamp, ends_at timestamp
PlanSeries      slot_ids [int] (1+), first_date date, start_time time, end_time time
Invite          id uuid, swim { pool_name, starts_at, ends_at }, from { username,
                display_name? }, status "invited"|"accepted"|"declined", created_at timestamp
```

`schedule_status` is computed by the backend (both CLAUDE.md files say so), so the app shouldn't compute it a second time. `calendar_state` (2026-11-29) is `none` without a calendar connection, `pending` while a Google write waits for a retry, `synced` once Google has the event, and `removed_by_user` or `moved_by_user` after a sync found the user deleted or moved it, until they answer the notice. The Google event id isn't sent: only the backend uses it. In `swimming_with`, a person who isn't the user's buddy has `swim_buddy_id: null` and is known only by username, which `PATCH /me/profile` can change: fine for a label, not as a key.

### Calendar and notifications (decided 29 Nov)

```text
CalendarConnection  google_account_email str, status "active"|"needs_reconnect",
                    connected_at timestamp, last_synced_at timestamp?
BusyInterval        start timestamp, end timestamp
Notification        id uuid, kind str, swim_id uuid?, on_date date?, message str,
                    city_text str?, checked_at timestamp?, data object?,
                    created_at timestamp, read_at timestamp?, resolved_at timestamp?
```

Group notice kind (2026-11-30):

| Kind | `data` | The app offers |
| --- | --- | --- |
| `swim_buddy_left` | `{"username", "display_name"}` | "Ana can't make it anymore." Information only (written already resolved): the user decides whether to go. Written for everyone still in a group when someone, the organizer included, cancels their swim or changes its time. |

Calendar notice kinds (other kinds come with their features; the app ignores kinds it doesn't know):

| Kind | `data` | The app offers |
| --- | --- | --- |
| `calendar_event_deleted` | — | "Cancel the swim too?": Cancel the swim (`DELETE /me/planned-swims/{id}`), Keep it off my calendar (`…/calendar/dismiss`), Put it back (`…/calendar/restore`) |
| `calendar_event_moved` | `{"moved_to": {"starts_at", "ends_at"}}` | "This event was moved": Put it back (`…/calendar/restore`), Plan another swim (`DELETE /me/planned-swims/{id}`, then Plan a swim) |
| `calendar_needs_reconnect` | — | Reconnect Google Calendar (P6) |

Shortened swim notice kind (2026-11-30):

| Kind | `data` | The app offers |
| --- | --- | --- |
| `swim_shortened` | `{"running": [{"slot_id", "starts_at", "ends_at"}], "dropped": [{"slot_id", "starts_at", "ends_at"}]}` | "Your swim on Dec 15 is shorter: the 2:10 pm session doesn't run." Read only; no answer needed. One per swim. Written when a repeat date or an accepted invite is missing a session, and when the City later cancels or removes one session of a swim in the next 48 hours. |

Swim invite and Swim Buddy request notice kinds (proposed 2026-12-05, Brett; not reviewed yet). They make invites and requests part of the one notice list on Home. `swim_id` is null on both (an invite is about the organizer's swim, which the invitee doesn't own); `data` names the invite or request. No migration: `kind` is free text and the open-notice index only covers rows with a `swim_id`.

| Kind | `data` | The app offers |
| --- | --- | --- |
| `swim_invite` | `{"invite_id", "username", "display_name", "pool_id", "pool_name", "starts_at", "ends_at"}` | "Ada invited you to swim at Piscine X on Dec 15 at 5:00 pm.": Accept (`POST /me/planned-swims/invites/{invite_id}/accept`), Decline (`…/decline`). `on_date` is the swim's date. Written once per invite, for the invitee, when it's sent. Resolved when it's accepted or declined, and when it goes away: the organizer deletes or replaces their swim, or the buddy connection is blocked or removed, or the swim is over (`GET /me/notifications` then marks the notice resolved and read, and `GET /me/planned-swims/invites` leaves the invite out; added 2026-12-05). `pool_id` lets the app show the pool's map and address. |
| `buddy_request` | `{"buddy_id", "username", "display_name"}` | "Ada wants to be your Swim Buddy.": Accept, Decline, Block (`POST /me/buddies/{buddy_id}/accept` · `/decline` · `/block`). Written for the person asked, when a request is sent (also a new request after they asked and were declined), never for a request to someone who blocked the sender. Resolved when it's accepted, declined or blocked, when they ask back (which accepts), and when the sender withdraws it. |

`GET /me/planned-swims/invites` and `GET /me/buddies` stay as they are. An invite or request can still vanish without its notice being resolved (an account deleted, an invited session the City stops running): answering it then returns 404 `invite_no_longer_available` or `request_no_longer_available`, and the app marks the notice read.

A notice that asks a question keeps `resolved_at: null` until the user answers through one of the routes it names; the backend then sets `resolved_at` itself. `POST /me/notifications/read` only sets `read_at`. Calendar notices are written for any future swim, with no 48-hour limit.

### Goal and C.Flo (decided 24 Nov)

Goals are stored as a history of changes, and each week's result lives in C.Flo's weekly row. This is Shayan's design of 24 Nov; it replaces the goal-per-week table of `5975d35`.

**Tables**

```text
goal   id uuid (made by the app), profile_id uuid,
       type "frequency"|"distance_meters"|"time_mins"|"no_goal",
       goal_value int? (null for no_goal only, > 0 otherwise),
       effective_at date (the week_start it applies from), created_at timestamp
cflo   id uuid (made by the backend), profile_id uuid, week_start date, score int,
       goal_id uuid? → goal (the goal in effect that week),
       value_achieved int? (in that goal's unit)
       unique (profile_id, week_start)
```

**Rules**

- **Saving a goal inserts a row.** Goal rows are never updated or deleted (except with the profile). **A change applies from next week** (decided 2026-11-27): `effective_at` is the next `week_start`, so a last-minute change can't affect the current week's result. **A first goal applies at once** (decided 2026-11-27): when the user has no goal in effect (no row, or `no_goal`), `effective_at` is the current `week_start`, since there is no week to game.
- **The goal for week W** is the row with the latest `effective_at` on or before W; two changes in one week → the latest `created_at` wins. No row, or a `no_goal` row, means no goal.
- **"No goal right now"** (A6, or removing a goal) saves a `no_goal` row. The database checks: `goal_value` is null when `type = 'no_goal'` and greater than 0 otherwise.
- **`cflo` holds the weekly results**: one row per user per week, with `goal_id` set to the goal in effect that week and `value_achieved` (null under `no_goal` or with no goal).
- **A weekly job writes the rows** (decided 2026-11-27). At Monday 00:00 in each profile's time zone it makes the new week's row (`value_achieved` 0, the goal in effect), so a week with no activity counts as **missed**. **After two missed weeks in a row it stops writing rows** for that user, so an inactive user's score doesn't keep going down; a swim saved later makes that week's row again and the job resumes. Weeks without a row count as neither met nor missed. C.Flo doesn't read these rows (it replays the goal history and the swims, 2026-12-01), so the job never needs rows for users with no goal.
- `value_achieved` is recomputed whenever a swim in that week is saved, edited or deleted, as the backend already planned.
- **Which swims count** (decided by Brett 2026-11-26; built 2026-12-01 in `app/swims/counting.py`, the one place the rule lives). Only these add to `value_achieved`, for every goal type, and C.Flo uses the same rule, so the ring and the score agree. A swim that doesn't count is still saved and listed; it adds nothing to the goal.
  - A swim counts when it lasts at least 15 minutes **or** covers at least 300 m, from its `total_seconds` and `total_meters`. A swim with only a distance or only a time is judged on that one value.
  - At most 2 swims count on one day, in the profile's time zone. A second one counts only when it starts at least 1 hour after the first counted swim ends (its start plus `total_seconds`). Swims are taken in start order.
- **Week target** (decided by Brett 2026-12-01; `app/goals/target.py`). Each week has a target in the goal's unit, worked out when read, never stored: the goal's value, except in the week a goal starts mid-week. A goal applies at once when none is in effect (a first goal, or one set again after `no_goal`), so it can start on any day; that week's target is `goal_value × days left ÷ 7`, days left counting the day it was created (profile time zone) through Sunday, rounded half up to the goal sheet's step (1 swim, 100 m, 15 minutes) and never below one step. From the next Monday it is the full goal. A change always starts on a Monday, so it's never shortened. Example: 5 swims set on a Saturday gives 1 swim that week. Null with no goal. The ring, "Goal met N" and C.Flo all use it.
- **"Goal met N of the last 12 weeks"** reads the `cflo` rows of the 12 **completed** weeks before the current `week_start` (decided 2026-11-27; the current week isn't over, so it is never counted as missed), joined to their goal: met when `value_achieved >= week_target`. Weeks under `no_goal` count as neither met nor missed.
- **Time goals compare in seconds** (decided 2026-11-27): a week is met when the week's `total_seconds >= week_target × 60`. `value_achieved` for a time goal is stored as whole minutes rounded down, so the ring never shows "60 / 60" on a week that isn't met.
- Reading never writes, and nothing is copied from week to week.

**Two consequences to settle with it**

- `cflo.score` allows null and is **left null** (2026-12-01): C.Flo is computed on request, not stored. Whether to store it instead is open (D4).
- `cflo.goal_id` should be `ON DELETE RESTRICT` (goal rows aren't deleted anyway). Add an index on `goal(profile_id, effective_at, created_at)` for the "goal in effect" query.

**On the wire**

```text
Goal      id uuid (made by the app), type "frequency"|"distance_meters"|"time_mins"|"no_goal", goal_value int?,
          effective_at date (ro), created_at timestamp (ro)
GoalWeek  week_start date, goal Goal?, value_achieved int?, week_target int?   GET /me/goals, from cflo
CFloWeek  week_start date, score int? (the whole number Home shows; set for every week returned)
```

`GET /me/goal` answers `"goal": null` both when there is no goal row and under `no_goal`, so the app has one "no goal" case. `next_goal` lets Profile and the goal sheet show a saved change before it applies ("6 swims a week from Monday"); how the app shows it is the app's call. **Home's ring reads `value_achieved` from it** (decided 2026-11-27): the backend already keeps this week's progress, so the app never adds up swims to draw the ring. `PUT /me/goal` takes `{"id", "type", "goal_value"}` (a retry with the same `id` changes nothing), `no_goal` with no value included.

**Migration.** On `goal`: drop `week_start`, `value_achieved`, `updated_at` and `uq_goal_profile_week`; add `effective_at`, `created_at` and the `no_goal` value; allow a null `goal_value` under the new check. On `cflo`: add `goal_id` and `value_achieved`; allow a null `score`. Both tables are empty, so no data moves. It goes in `model-changes.md` with its reasoning, and `domain-model.md` changes with it.

### C.Flo (decided 2026-12-01)

C.Flo is Home's weekly consistency score. Brett's rules (24 Nov to 1 Dec); the constants, and the reasoning behind each, are in `app/cflo/rules.py`, which is the reference for exact numbers.

**Computed on request, never stored.** `GET /me/cflo` replays every finished week from the first week with a goal (`app/cflo/replay.py`): the goal in effect (`goal_on`), that week's `week_target`, and what the swims that count added up to. A swim logged late, edited or deleted changes that week and every week after it, so **past scores can change** and the app must not cache them as final. The current week isn't over, so it is never scored: Home shows last week's rating until Monday. Missed weeks are found from the goal history, not from `cflo` rows.

**Each week**, against a goal of rating `D = max(900, 1000 + 120 × log2(target ÷ unit))` (unit: 1 swim, 1,000 m, 30 minutes; so 2 swims, 2 km and 1 hour all rate 1120):

- expected score `E = 1 / (1 + 10^((D − R) / 400))`;
- week score from `p = done ÷ week_target`: 0 for nothing, `0.15 + 0.85 × p^1.4` below the goal, up to 1.10 at 150% of it;
- `R += K × (S − E)` above expectation, `0.5 × K × (S − E)` below; `K = 20`, doubled in the first scored week and back to 20 after 8, × 1.5 for 4 weeks after a pause;
- meeting the goal earns at least +2; any swimming earns at least +1 while `E < 0.75`, and never loses once established; meeting the goal right after a missed week multiplies the gain by up to 1.5;
- the rating starts at 1000 and never drops below 800.

**Missed weeks in a row:** the 1st is a flex week if one is free (one every 8 weeks; nothing changes), the 2nd and 3rd are normal misses, and after the 3rd the rating **pauses**. A week with **no goal** works like a pause. A pause ends in the first week the user swims with a goal: that week takes a dip of 1 per 4 weeks away (at most 10) before it's scored.

**A goal that starts mid-week** is scored against that week's shortened `week_target`, and against that target's own rating.

**On the wire** `score` is the rating rounded half up to a whole number. The app shows it with no digit grouping (1154) and works out the weekly change from two returned scores.

### Swim Buddies

```text
SwimBuddy  id uuid (the connection, made by the backend), username str, display_name str?,
           status "pending_incoming"|"pending_outgoing"|"accepted"|"blocked",
           since timestamp (ro)
```

`status` is from the caller's side; the table stores requester and addressee. `since` = `responded_at` once accepted, else `requested_at`. Rows the caller declined aren't sent. A request the other person declined keeps showing to the sender as `pending_outgoing`, the usual way to avoid telling someone they were turned down (confirmed 2026-11-27); so does a block.

**Swim Buddy rules (decided 2026-11-27)**

- **Block works from any state**: a pending request, or an accepted buddy (removed first). `DELETE /me/buddies/{id}/block` unblocks.
- **A block is never shown to the blocked person** (made exact 2026-11-30). If their own request was still waiting, it keeps showing as `pending_outgoing`. Otherwise (an accepted buddy, or the blocker's request to them) the row disappears for them, exactly as after a removal; a new request from them then answers 201 `pending_outgoing` and never arrives. Every answer they get is one they could get without a block. Only the person who blocked sees `blocked`.
- **A request in the other direction accepts.** If B already asked A, A's `POST /me/buddies {"username": "b"}` accepts B's request and answers 200 with `accepted` (no more 409 `request_pending_from_them`).
- **Removing or blocking withdraws pending invites** sent over that connection, in either direction (they answer `invite_no_longer_available`). Swims already accepted stay, and their people stay in the group.
- **A declined request keeps showing to the sender as `pending_outgoing`** (confirmed), so nobody is told they were turned down. Asking again answers 409 `request_already_sent`, the same as for a request still waiting (decided 2026-11-30), so there is no separate after-a-decline limit: `asked_too_often` is gone. The person who declined can still ask them.
- The pair is stored in a fixed order with explicit `requested_by` and `blocked_by` (section 7, row 6), so a new request never rewrites who asked or who blocked.

### Apple Health and leaderboards (Phase 2, proposed 2026-12-03)

```text
HealthWorkoutIn  swim_id uuid (made by the app: the swim log's id), started_at timestamp,
                 ended_at timestamp (after started_at, at most 8 h later),
                 distance_meters int (0–50,000)
HealthWorkout    healthkit_uuid uuid, swim_id uuid, started_at timestamp,
                 ended_at timestamp, distance_meters int
Leaderboard      board "buddies"|"public", week_start date (Monday, Montréal time),
                 entries [LeaderboardRow], me LeaderboardRow?
LeaderboardRow   rank int, name str, distance_meters int, health_kit_meters int, is_me bool
```

**Apple Health import.** The path id is HealthKit's own workout UUID. The app sends only the four values Apple Health always has, and only for workouts a device recorded: a workout typed into the Health app by hand (`HKMetadataKeyWasUserEntered`) is never imported; the app offers it as an ordinary log instead, so it can't reach a leaderboard. The import creates the swim log at `swim_id` with `is_health_kit: true`, an empty workout, and Health's distance and duration as `total_meters` and `total_seconds`, which stay locked when the user completes the swim with `PUT /me/swims/{swim_id}` (section 3, "My Swims"). Each workout is imported once per user: HealthKit's id is stored on the swim (`swim_session.healthkit_uuid`, unique per user, never sent back in `SwimSession`), and the same id again answers 200 with that swim and changes nothing. Because the id goes with the swim, a swim the user deleted is imported again if the app sends its workout again (after a reinstall, or by the 90-day import); accepted for the first demo (2026-12-03). A `swim_id` that already exists answers 409 `id_conflict`. A start in the future, an end before the start or a workout over 8 hours answers 422.

**Leaderboards.** Two boards, both for the current week only, Monday 00:00 to Monday 00:00 Montréal time, the same for everyone (section 1). Each adds up the week's `total_meters`. The **public board counts Apple Health swims only** (`is_health_kit`). The **buddies board counts every logged swim**, hand-logged ones included (changed 2026-12-05, Brett; proposed, not reviewed yet). In a week that mixes the two, the public board shows only the Apple Health distance and the buddies board the whole total. `health_kit_meters` is the Apple Health part of `distance_meters`: always equal to it on the public board. On the buddies board the app marks a row verified only when the two are equal, so a mixed week isn't marked. Nothing is stored: each board is computed on request.

- **Opt-in:** `on_leaderboards` for the buddies board, `on_public_leaderboard` for the public one, separately. Asking for a board the user isn't on answers 409 `not_on_board`.
- **Buddies board:** the user and their accepted Swim Buddies who turned on `on_leaderboards`. `name` is the display name, or the username. Everyone who qualifies is listed, and `me` is always null.
- **Public board:** everyone who turned on `on_public_leaderboard`. `name` is the username. The first 20 rows (`PUBLIC_BOARD_SIZE`), cut at 20 rows even when a tie straddles the cut, and `me` holds the user's own row when it isn't among them.
- **Nobody at 0 m** is listed, the user included, so every board is empty on Monday morning (the app shows a message).
- **Ties share a rank** (1, 2, 2, 4); people with the same distance are listed alphabetically by the name shown.
- **Not in the first demo** (decided 2026-12-03): Report a problem and reporting a username on the public board. They come back together before the app is published.

### Error codes

**Generic codes**, which any route may return: `validation_error` (422, with `fields`), `not_found` (404: missing, removed, or owned by someone else), `unauthorized` (401: the app refreshes the token and retries once), `payload_too_large` (413: a body over `REQUEST_BODY_MAX_BYTES` in `limits.py`, 256 KB, refused from its `Content-Length` before it is read), `rate_limited` (429, `Retry-After`), `server_error` (500), `unavailable` (503). The specific codes below take their place where they exist.

**A shadow block shows in no error** (decided 2026-11-27): a blocked person gets exactly the answers any other sender would (`request_already_sent`, the same limits), never a code that exists only because of the block. A test compares the two.

| Code | Status | Route |
| --- | --- | --- |
| `profile_missing` | 404 | `GET /me/profile`: the account exists in Supabase but onboarding hasn't created the profile yet; also the Phase 2 import and leaderboard routes |
| `username_taken` | 409 | `PUT` / `PATCH /me/profile` |
| `health_swim_locked` | 409 | `PUT /me/swims/{uuid}` |
| `planned_swim_already_logged` | 409 | `PUT /me/swims/{uuid}` |
| `slot_not_found` · `slot_ended` · `slot_not_on_date` · `session_cancelled` · `starts_in_past` | 422 | `PUT /me/planned-swims/{uuid}`, `PUT /me/planned-series/{uuid}` (the app never offers these plans; the codes are a safety net) |
| `already_planned` | 409 | the same two routes: the user already has a swim for that session; `data: {"scheduled_swim_id": uuid}` |
| `id_conflict` | 409 | any create-only `PUT`: the id exists with a different body; `PUT /me/health-workouts/{uuid}`: the `swim_id` is already used |
| `not_buddies` | 404 | `POST /me/planned-swims/{id}/invites` |
| `invite_no_longer_available` | 404 | invite accept or decline |
| `parts_not_joined` | 422 | `PUT /me/planned-swims/{uuid}` and `PUT /me/planned-series/{uuid}`: the sessions are not the same pool and date, they overlap, or a gap is over 15 minutes |
| `user_not_found` | 404 | `POST /me/buddies` |
| `not_on_board` | 409 | `GET /me/leaderboards/{board}`: the user hasn't turned that board on |
| `cannot_add_yourself` | 422 | `POST /me/buddies` |
| `already_buddies` · `request_already_sent` | 409 | `POST /me/buddies` (a request to someone who already asked you accepts theirs instead) |
| `daily_limit_reached` | 429 | `POST /me/buddies` |
| `request_no_longer_available` | 404 | buddy accept, decline, block, remove, unblock |
| `invalid_auth_code` | 422 | `POST /me/calendar/connection`: Google refused the code (expired or already used) |
| `missing_scopes` | 422 | `POST /me/calendar/connection`: the user unticked a permission on Google's screen; `data: {"missing": [scope]}` |
| `calendar_not_connected` | 409 (404 on `GET /me/calendar/connection`) | calendar routes, when the user has no connection |
| `calendar_needs_reconnect` | 409 | calendar routes, after Google refused the token |
| `calendar_unavailable` | 503 | `GET /me/calendar/busy`: Google didn't answer; the app plans without a warning |

## 4. Catalog notes for the app

Answers to the catalog questions the iOS team raised on 22 Nov (numbered as they asked them).

| # | Ask | Answer from the backend's side |
| --- | --- | --- |
| 2.2 | Indoor and outdoor at one site? | Each montreal.ca page is one pool with one `pool_type` (`pool.pool_type_id`). A site with both comes as two pools. `domain-model.md` shows one type per pool. |
| 2.6 | Audiences | Lane swimming isn't an audience: it's the slot's `lanes` field, shown as a filter checkbox (decided 2026-11-26). |
| 2.7 | Dated changed hours | The page gives no dated change of hours today. The `changed` session state (2026-11-27) is ready for when a source states one; until then it never appears. |
| 2.9 | Reason on closed days | Closed rows come from the page's JSON-LD, which has no reason. When a `pool_note` of kind `hours` or `closure` says why, the backend puts it in that day's `PoolDay.notice` (2026-11-27). |
| 2.10 | `closure.until` | Only if the page states a date in a structured field. The LLM can't supply it ("Dates never come from the model", ARCHITECTURE.md). **Not for now.** |
| 2.12 | Access | **Agreed:** the backend sends free, paid and unknown; the app filters. |
| 2.14, 2.15 | `image_url`, past periods, `open_now` | **Agreed:** not sent; the app computes open now. |
| 2.1, 2.3–2.5, 2.8, 2.11, 2.13, 2.16, 2.17 | App-side mapping | Nothing needed from the backend. |

## 5. Open decisions

| # | Decision | Status | What's left |
| --- | --- | --- | --- |
| D4 | C.Flo | **Decided 2026-12-01 (Brett):** the formula (section 3, "C.Flo"), **computed by the backend on every `GET /me/cflo`** by replaying the goal history and the swims; nothing is stored | To confirm with Shayan: computing on request vs storing each week's score and recalculating from the changed week on every swim or goal change (the pattern `value_achieved` uses). Neither changes a response. |

Decided on 23 to 27 Nov: UUIDs for every user-owned row and integers for the catalog; paged lists for swims, planned swims and notifications; any number of people per swim, in a `swim_group` where each person owns their own swim; weekly repeats as `scheduled_swim_series` with their own route; one swim per user per session; goals as a history of changes applying from next Monday (a first goal at once), with weekly results in `cflo` written by a weekly job; totals computed by the backend only and stored as columns; the workout as one JSONB column; limits in `app/core/limits.py`; lane swimming as a slot field and a filter checkbox (D3); the catalog's schedule as dated days worked out by the backend, with an `ETag`; weeks start on Monday, with one leaderboard reset time for everyone; one error envelope with `code`, `detail`, `data` and `fields` (D6); `Idempotency-Key` on `POST`; the API under `/v1`.

### Open questions

- [x] `lanes` (2026-11-27): `yes` only when the page clearly says the slot is in lanes, otherwise `unknown`. It matters little: at indoor pools nearly every slot is at least half in lanes.
- [x] Google Calendar (2026-11-29): the server writes the events, from a refresh token the app hands over once as a one-time code; one dedicated PMF calendar; sync on app open and after each scraper run (section 2, and the domain model's section 4).
- [x] Swim reminders (2026-11-29): dropped, since the app has no push notifications. `reminder_minutes_before` is gone from `ScheduledSwim`, `PlanSwim`, `PlanSeries` and `PATCH`; the built column is dropped in a migration (not written yet).
- [ ] **Team UX session:** how Swim Times loads and filters schedules (always 7 days, or fewer for the list), and what pool detail shows around period changes.
- [x] Series horizon (2026-11-27): rows up to the earlier of the period's end and 12 weeks ahead (the 12 in `limits.py`); a daily job rolls them forward and moves future rows to the new slot when the City publishes a new timetable (section 6, problem 2).
- [x] Limit numbers (2026-11-27): set by the team in `app/core/limits.py`; changing them doesn't change the contract.
- [x] Removed slots (2026-11-27): a removed slot is deleted once its period has ended and no planned swim points at it. Logged swims point at the pool, not the slot, so history isn't affected.

## 6. Known problems

Five problems, worst first. Each has what goes wrong, a concrete case, and the fix I'd pick, with the alternative. Problems 2–4 came out of reading the 23 Nov migrations line by line. Three earlier problems were closed on 24 Nov: the two about storing goals (no way back to "no goal", and reading the goal writing to the database), by the goal design in section 3; and the totals rule running in both Swift and Python, by moving it to the backend (section 3, "My Swims"). On 25 Nov, app-made UUIDs for planned swims closed "a retried request creates a second planned swim".

### 1. The app doesn't follow the week rule yet

**Decided 2026-11-25:** weeks start on Monday; a user's own weeks run in their profile's time zone, and leaderboards reset for everyone at Monday 00:00 Montréal time (section 1). What's left is making both sides follow it.

**What goes wrong today.** The app works out weeks with the phone's calendar: Home's goal ring (`HomeRepository`, line 49), My Swims' weekly bars (`SwimStats`) and the fixture server's `thisWeekStart` all use `dateInterval(of: .weekOfYear)`. That starts on Sunday or Monday depending on the phone's region (Sunday in Canada and the US). The backend's clock runs in UTC.

**Case 1, first day.** A phone set to Canada counts Sunday to Saturday; the server counts Monday to Sunday. A swim on Sunday counts toward next week's ring on the phone and this week's `value_achieved` on the server.

**Case 2, time zone.** A swim on Sunday at 21:00 in Montréal is Monday 02:00 UTC. If the server uses UTC, it lands in the next week.

**Why it matters.** The ring says the goal is met while the history says it wasn't, and a leaderboard can count a swim in a different week than the swimmer expects.

**Fix.** The backend computes every week boundary from `profile.timezone` (leaderboards from the one fixed setting), never from UTC. The app uses one shared `Calendar` with `firstWeekday = 2` (Monday) and the profile's time zone for all week math, and treats `week_start` from the server as the truth.

### 2. A weekly repeat with no end date never ends (fix decided 2026-11-27)

**What goes wrong.** `scheduled_swim_series.last_date` is null when the City's period has no end date, and the model makes one `scheduled_swim` row per date. A series with no end means no rule for how many rows to make.

**Case 1.** "Repeat weekly" on a slot whose period has no `valid_until`: the route either makes rows forever or picks an arbitrary number nobody wrote down.

**Case 2, a new period.** The City publishes the winter timetable. Slots in the new period get new ids, and the old ones get `removed_at`. Every future row of the series still points at the old slot, so they all show "no longer on the schedule". The app's CLAUDE.md 7.4 says such a swim should move to the new slot silently.

**Fix.** Make rows only up to a horizon, the earlier of the period's end and 12 weeks ahead. A daily job extends each series and, when a slot is removed, moves the series and its future rows to the new slot with the same weekday, times and audience. Rows already logged or edited stay where they are.

### 3. The app can mark any swim as "Apple Health" (fix decided 2026-11-26: `SwimSessionIn` has no `is_health_kit`)

**What goes wrong.** `SwimSessionDTO` is sent whole on `PUT /me/swims/{uuid}`, `is_health_kit` included. If the route copies the body into the row, the client decides the flag.

**Case 1, unlocking.** Anyone with their own token and `curl` sends `is_health_kit: false` for an imported swim, then changes its distance.

**Case 2, faking.** They log a 10 km manual swim with `is_health_kit: true`. Phase 2 leaderboards count only Apple Health swims, ranked by distance, so the fake swim tops the board.

**Why it matters.** The lock exists for leaderboard fairness. The app hiding fields isn't a security check (the app's CLAUDE.md 8, item 4 says so too).

**Fix.** The flag is read-only: ignored on `PUT`, kept from the stored row on a replace, `false` on a new swim. Only the Phase 2 import route sets it, after checking the HealthKit workout. Add a test for each case.

### 4. Deleting the organizer's swim breaks the group (fix decided 2026-11-26)

**What goes wrong.** A group is held together by `group_root_id`, which points at the first organizer's `scheduled_swim` with `ON DELETE SET NULL`. The backend's own note says the API must move the group to a new root first, but some deletes never go through that code.

**Case.** The organizer deletes their account (P7). `profile` cascades to their `scheduled_swim` rows inside Postgres, the re-rooting code never runs, and every member's `group_root_id` becomes null. Each member's swim now looks like a solo swim with no "swimming with", and nobody is told.

**Why it matters.** A group exists independently of any one member, so it shouldn't depend on one member's row surviving.

**Fix (decided 2026-11-26, with "each person owns their own swim" in section 2).** A `swim_group` table (id, slot, date); each `scheduled_swim` gets a `group_id`. Leaving or deleting changes nothing for the others, and an empty group can be cleaned up by a job. `invited_from_id` stays, for who invited whom.

### 5. Planned swims can't show the City's changes or find their calendar event (fixed in the contract)

**What goes wrong.** `ScheduledSwimDTO` has neither the computed schedule status nor `google_event_id`, though the table has the latter.

**Case 1.** The City cancels Wednesday's session. The backend knows, but the planned swim has no field for it. Either the app copies the backend's cancelled-date rule into Swift (a second copy of a backend rule, which the team avoided for totals), or no badge shows and the user goes to a closed pool.

**Case 2.** The user reinstalls the app. Its link between swims and Google Calendar events is gone, so cancelling a swim leaves its event in the calendar, or the app adds a duplicate.

**Fix.** Add `schedule_status` (read-only, computed by the backend's status function) to the DTO. Case 2 can't happen since 2026-11-29: the backend makes the event id from the swim's id and keeps it, so the app holds no link to lose. `ScheduledSwim` sends `calendar_state` instead of `google_event_id`.

## 7. Database design notes

Eleven choices in the 23 Nov migrations differ from how Postgres apps usually do it. Most work as long as every write goes through the API's code, and that is the pattern behind the riskiest ones: the backend bypasses RLS, so the database is the last line of defense, and here it often isn't one. Sorted by risk.

| # | Decision here | Common practice | What can go wrong | Suggested change | Effort |
| --- | --- | --- | --- | --- | --- |
| 1 | References between a user's rows don't check that both rows belong to the same user: `swim_session.scheduled_swim_id`, `scheduled_swim.series_id`, and `swim_exercise.set_id` (the set can be in another session) | Composite foreign keys, e.g. `(profile_id, scheduled_swim_id)` → `scheduled_swim(profile_id, id)`, so the database refuses a link across users | One missed check in a route lets a user attach their log to someone else's planned swim, which then "counts as logged" for the other person. With RLS bypassed, nothing else stops it | Add a unique `(profile_id, id)` on the parent tables and composite FKs on the children; `(session_id, set_id)` for exercises in a set **Decided 2026-11-27.** | Low: a migration, no API change |
| 2 | A group is held together by one member's row (`group_root_id`, `ON DELETE SET NULL`), and the code must re-root it first | A group table that members point at | Problem 4: a cascade (account deletion) skips the code, and the group falls apart silently | `swim_group` table and `scheduled_swim.group_id`. **Decided 2026-11-26.** | Medium |
| 3 | Status and type columns (`status`, `stroke`, `goal.type`, invite status) are `VARCHAR(20)` with no CHECK; only Python validates them | A CHECK listing the values (or a native enum / lookup table). `string_enum` makes VARCHAR, but SQLAlchemy only adds the CHECK when `create_constraint=True` | A SQL fix, a future admin panel or a script writes `'Accepted'` or `'cancelld'`, and the API then crashes reading the row | Set `create_constraint=True` in `string_enum` and add the CHECKs in a migration (catalog tables too) **Decided 2026-11-27.** | Low |
| 4 | One workout spread over three tables whose `position` numbers share one sequence. Unique only on `swim_set(session_id, position)`; none on exercises or rests | One ordered table for every step (`workout_item`: parent, kind, position, unique on parent + position), or a validated JSONB column, since a workout is always read and written whole | Two items get the same position or a gap, and the workout reads back in a different order than it was saved. Reading one swim takes three queries plus a merge | One `workout_item` table, or JSONB. **Decided 2026-11-26: JSONB.** | Medium |
| 5 | `updated_at` set only on insert (`swim_session`): no `onupdate`, no trigger | A trigger, or the ORM's `onupdate` as `pool.updated_at` already has | `updated_at` always equals `created_at`, so any later "what changed since" sync is wrong from the start | `sa_column_kwargs={"onupdate": utc_now}` as on `pool`, or a `moddatetime` trigger **Decided 2026-11-27.** | Low |
| 6 | The buddy pair is unique through an expression index that exists only in the migration, because the tests' SQLite has no `least`/`greatest`. Who blocked is encoded by which column they're in, and a new request swaps the columns | Store the pair in a fixed order (`user_low_id < user_high_id`, plain unique) plus explicit `requested_by` and `blocked_by` columns | The model and the database differ, so the unique rule is never tested. Swapping columns rewrites who asked first, and "the addressee blocked" breaks when the requester is the one who wants to block | Ordered pair columns with a CHECK, `blocked_by`, and buddy tests on the Postgres fixture. **Decided 2026-11-27.** | Medium |
| 7 | `profile.id` has no foreign key to `auth.users` | Supabase's own pattern: `profile.id references auth.users(id) on delete cascade` | A user deleted from the Supabase dashboard leaves a profile and all their data behind | Add the FK; a migration can reference `auth.users` without owning the `auth` schema **Decided 2026-11-27.** | Low |
| 8 | Sequential `bigint` ids sent to the app for user rows | UUIDs (v7 sorts by time) for anything exposed in an API | Ids reveal how many swims and buddy rows exist | **Decided 2026-11-25:** every user-owned table switches to UUID primary keys (migration not written yet) | Medium: the key columns of the 23 Nov tables, while they are still empty |
| 9 | Indexes on `profile_id` only | Composite indexes for the main queries | `GET /me/swims` newest first and planned swims by date sort in memory once a user has hundreds of rows | `(profile_id, started_at DESC)` on `swim_session`, `(profile_id, starts_at)` on `scheduled_swim` **Decided 2026-11-27.** | Low |
| 10 | Rate-limit state kept in the buddy row (`declined_count`, an overwritten `requested_at`) | A small log of requests, or a rate limiter | Each re-request overwrites the last one, so "requests today" and "declines" can't be audited or adjusted | A `swim_buddy_request` log table, if the limits matter. **Not now** (2026-11-27). | Low |
| 11 | `user_schedule` kept with nothing pointing at it | Drop tables no code uses | The next person builds on it, thinking it's the calendar | Drop it in its own migration **Decided 2026-11-27.** | Low |

Not listed because it's a deliberate, documented trade-off: RLS on with no policies, and all authorization in FastAPI. It's common for a backend that owns the connection. It's also why rows 1 and 4 matter more here than in a Supabase app that uses RLS policies.
