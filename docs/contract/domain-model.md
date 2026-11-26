# Domain model

The domain model of Pool My Finger in text form: the UML, for people and AI agents on both
teams. It is part of the shared contract in `docs/contract/`, with `api-contract.md` (routes
and DTOs) and, later, `openapi.json`.

- **This file is the only UML.** The Mermaid diagrams below show as pictures on GitHub. The
  draw.io files (Drive, the claude.ai project, the iOS repo's `Claude outputs/`) are retired;
  if the team wants a draw.io diagram again, keep it next to this file and redraw it from
  this file, never the other way round.
- **The tables** are the reference for what is built. Class names here are the UML's;
  the table each one maps to is listed with it. `docs/model-changes.md` has the reasoning
  for every table change.
- **Decided, not built** marks a design the team agreed on whose migration isn't written
  yet (the goal redesign of 2026-11-24).
- Changes go through a pull request to the backend repo; the iOS repo keeps no copy and
  reads this folder.
- Last updated 2026-11-25 (see "Decisions" at the end). **Not reviewed yet** with the rest
  of the contract.

Status: **built** (a table exists), **planned** (Phase 1, no table yet),
**Phase 2** (later), **derived** (computed, never stored), **value** (in memory only).

---

## 1. Catalog (Phase 1, scraper-owned, public read)

Written only by the scraper's import; the API serves it read-only.
`ARCHITECTURE.md` ("Catalog data model" and "Reading the data") has the column-level
details and the rules for reading it.

| Class | Table | Status | Key attributes |
|---|---|---|---|
| Region | `region` | built | code, name |
| PoolType | `pool_type` | built | code (`PISI` / `PIEX`), name |
| Pool | `pool` | built | name, sourceId, sourceUrl, streetAddress, postalCode?, latitude, longitude, phone?, access (free / paid / unknown), feesNote?, externalScheduleUrl?, closureNotice?, closureSource? (page_alert / description), lastVerifiedAt; one pool type |
| OpeningHours | `opening_hours` | built | weekday?, opens, closes, validFrom?, validUntil?, isClosed |
| SwimPeriod (was Schedule) | `swim_period` | built | activity, label, validFrom, validUntil?, removedAt? |
| SwimSlot (was TimeBlock / FreeSwimSlot) | `swim_slot` | built | weekday, startTime, endTime, audience, audienceLabel, minAge?, maxAge?, isCancelled, laneCount?, source (page / llm), notice?, removedAt? |
| PoolNote | `pool_note` | built | kind, text, language, possiblyStale, needsReview |

```mermaid
classDiagram
  Region "1" -- "0..*" Pool : contains
  Pool "0..*" -- "1" PoolType : classified as
  Pool "1" *-- "0..*" OpeningHours : owns
  Pool "1" *-- "0..*" SwimPeriod : owns timetable
  SwimPeriod "1" *-- "1..*" SwimSlot : owns
  Pool "1" -- "0..*" PoolNote : has notes
  class Pool {
    +periodsOn(date) SwimPeriod
    +slotsOn(date) SwimSlot
    +isOpenAt(time) Boolean
  }
  class SwimSlot {
    +occursOn(date) Boolean
  }
```

- Slots and periods **keep their ids** across imports; a dropped one gets `removedAt`
  instead of being deleted, because planned swims point at slots.

## 2. Scraper queue (internal, never served)

| Class | Table | Status | Key attributes |
|---|---|---|---|
| ScrapeTarget | `scrape_target` | built | sourceId, url, isActive, nextCheckAt, consecutiveFailures, lastError |
| PageSnapshot | `page_snapshot` | built | rawHtml, parsed, parserVersion, contentHash, dataHash, notesHash, importError |
| LlmJob | `llm_job` | built | kind, budget, status, input, result, attempts, notBefore |
| LlmQuotaUsage | `llm_quota_usage` | built | budget, model, day, requests, blockedUntil |

```mermaid
classDiagram
  Pool "1" -- "0..*" ScrapeTarget : watched as
  ScrapeTarget "1" -- "0..1" LlmJob : queues notes job
  LlmJob ..> PoolNote : result becomes
```

## 3. Planning, buddies and notices (Phase 1, user-owned)

| Class | Table | Status | Key attributes |
|---|---|---|---|
| Profile | `profile` | built | id (Supabase Auth user id), username (unique ignoring case), displayName?, timezone, homeRegion? |
| UserSchedule | `user_schedule` | built | one per profile. Nothing points at it since 2026-11-23 (planned swims belong to the profile); whether to drop it is open |
| ScheduledSwim | `scheduled_swim` | built | profile, slot (FK to `swim_slot`), startsAt, endsAt, status (planned / cancelled by the user), reminderMinutesBefore? (15 / 60 / 120), googleEventId?, series?, invitedFrom?, groupRoot? |
| ScheduledSwimSeries | `scheduled_swim_series` | built | profile, slot, firstDate, lastDate? (a weekly repeat; one ScheduledSwim per date) |
| SwimBuddy | `swim_buddy` | built | requester, addressee (Profile), status (pending / accepted / declined / blocked), declinedCount, createdAt, requestedAt, respondedAt?; one row per pair |
| ScheduledSwimInvite (was SwimInvite) | `scheduled_swim_invite` | built | swim (the inviter's own ScheduledSwim), swimBuddy (the connection to the invitee), status (invited / accepted / declined), createdAt, respondedAt? |
| Notification | — | planned | profile, kind, swim?, onDate?, message, cityText?, checkedAt?, readAt? |

```mermaid
classDiagram
  Profile "1" *-- "1" UserSchedule : owns
  Profile "1" *-- "0..*" ScheduledSwim : plans
  Profile "1" *-- "0..*" ScheduledSwimSeries : repeats
  ScheduledSwimSeries "0..1" -- "1..*" ScheduledSwim : one per date
  SwimSlot "1" -- "0..*" ScheduledSwim : commits
  ScheduledSwim "0..1" -- "0..*" ScheduledSwim : invitedFrom / groupRoot
  Profile "1" -- "0..*" SwimBuddy : requester or addressee
  ScheduledSwim "1" *-- "0..*" ScheduledSwimInvite : invites
  ScheduledSwimInvite "0..*" -- "1" SwimBuddy : sent over
  Profile "1" *-- "0..*" Notification : gets
  class ScheduledSwim {
    +slot() SwimSlot
    +pool() Pool
    +scheduleStatus(date) SwimStatus
    +invite(buddies) ScheduledSwimInvite
    +reschedule(start, end)
    +cancel()
  }
  class ScheduledSwimInvite {
    +accept() ScheduledSwim
    +decline()
  }
  class SwimBuddy {
    +accept()
    +decline()
    +block()
    +other(profile) Profile
  }
```

- **Users plan every swim by hand.** A swim is planned from a pool's slot and links to it
  by foreign key, with no copy of the slot's fields. The pool comes from the slot.
- **A swim's schedule status is derived, never stored**: on as planned, cancelled (that
  date only), no longer on the schedule (slot removed), pool closed, or partial closure.
  One pure function computes it from the catalog. Only notifications are written.
- **SwimBuddy is the two-person connection**, added by exact username and accepted by the
  other person, with a daily request limit. It matches the iOS app's `SwimBuddy`.
- **Planned swims belong to the profile** (2026-11-23). A weekly repeat is a
  ScheduledSwimSeries with one ScheduledSwim per date, so one date can be paired, logged
  or cancelled alone, and "this and all future" deletes the series' rows from a date on.
- **Anyone in a swim can invite any number of their accepted buddies** (one
  ScheduledSwimInvite per connection). Each one who accepts gets their own ScheduledSwim,
  pointing at the swim the invite came from (`invitedFrom`) and at the first organizer's
  swim (`groupRoot`, empty on the organizer's own), so "swimming with" is everyone whose
  swim shares the root.
- **One SwimBuddy row per pair.** A declined request is kept and counted
  (`declinedCount`), so the API can limit how often someone asks again; a new request
  reuses the row.
- **Notifications are in-app only** (no push until the team has a paid Apple Developer
  account), and schedule notices are written only for swims in the next 48 hours.

## 4. Calendar (Phase 1)

| Class | Table | Status | Key attributes |
|---|---|---|---|
| CalendarConnection | — | planned | profile, accountEmail, calendarId, connectedAt |
| GoogleCalendarPort | — | interface | readFreeBusy(from, to), upsertSwimEvent(swim), cancelSwimEvent(eventId) |
| BusyInterval | — | value | start, end |

```mermaid
classDiagram
  Profile "1" *-- "0..1" CalendarConnection : owns
  GoogleCalendarPort ..> CalendarConnection : uses credentials
  GoogleCalendarPort ..> BusyInterval : readFreeBusy
  GoogleCalendarPort ..> ScheduledSwim : upsertSwimEvent
```

- The provider is Google Calendar, connected on the phone with the Google Sign-In SDK.
- **Conflict check:** while a swim is being planned, the app asks Google's free/busy API for
  that window. Busy intervals that overlap show a warning; nothing is stored.
- `add()` stores the ScheduledSwim, then `upsertSwimEvent` writes the Google event and only
  `googleEventId` is kept. Our database is the plan; writes go app → Google.
- **Open:** calendar scopes need Google's OAuth verification before a public launch
  (unverified apps are capped at 100 users).

## 5. My Swims: log, goals, history and trends (Phase 1, user-owned)

Follows the app's decisions of 2026-11-21 (Brett): the iOS `SwimSession` model and the
`MySwimsRepository` / `GoalRepository` contracts are the reference for field details.

| Class | Table | Status | Key attributes |
|---|---|---|---|
| SwimSession | `swim_session` | built | id (UUID made by the app), profile, startedAt (not in the future), pool? **or** otherPoolName? (or neither), poolLengthMeters (25 default, not shown), notes?, isHealthKit, scheduledSwim? (the planned swim it logs, at most one log each) |
| SwimExercise | `swim_exercise` | built | session, set? (when inside a set), position, stroke (default mixed), distanceMeters?, durationSeconds? (one required), restAfterSeconds? (only outside a set), repeatCount (1–50) |
| SwimSet | `swim_set` | built | session, position, rounds (1–50); items are its exercises and rests in one order |
| SwimSetRest | `swim_set_rest` | built | set, position, seconds |
| Goal | `goal` | built; **redesign decided, not built** | profile, type (frequency / distance_meters / time_mins / no_goal), goalValue? (null only for no_goal), effectiveAt (the week it applies from), createdAt; one row per change, never updated |
| CFlo | `cflo` | built; **redesign decided, not built** | profile, weekStart, score?, goal? (the goal in effect that week), valueAchieved? (in that goal's unit); one per week |
| ProgressSummary | — | derived | rangeStart, rangeEnd, sessionCount, totalDistanceMeters, totalDurationSeconds |

```mermaid
classDiagram
  Profile "1" *-- "0..*" SwimSession : logs
  Profile "1" *-- "0..*" Goal : one per change
  Profile "1" *-- "0..*" CFlo : one per week
  CFlo "0..*" -- "0..1" Goal : goal in effect
  SwimSession "1" *-- "0..*" SwimExercise : workout
  SwimSession "1" *-- "0..*" SwimSet : workout
  SwimSet "0..1" *-- "1..*" SwimExercise : rounds of
  SwimSet "1" *-- "0..*" SwimSetRest : rests
  SwimSession "0..1" -- "0..1" ScheduledSwim : may fulfil
  SwimSession ..> ProgressSummary : derives
  class SwimSession {
    +workout() exercises and sets in order
    +totalMeters() Int
    +totalSeconds() Int
  }
```

- **The workout** is one ordered list of exercises and sets. An exercise needs a distance
  **or** a duration; it repeats itself `repeatCount` times. A set plays its exercises and
  rests in order for `rounds` rounds (exercises in a set can have their own repeats).
- **Distances are metres only**; durations are seconds. Strokes: front crawl, backstroke,
  breaststroke, butterfly, kick, pull, drill, mixed.
- **Rest counts toward time**: an exercise's rest follows each repeat; rest after the last
  repetition counts unless nothing comes after it in the swim. A swim's total time is
  exercise times plus counted rest; there is no typed total.
- A planned swim with a linked log counts as logged. History and trends come from all of a
  user's logs, manual or pre-filled from Apple Health.
- **Totals are computed by the backend only** (decided 2026-11-24): one function applies the
  rules above; the API sends each swim's totals and the app never computes them.
- **Goals are a history of changes** (decided 2026-11-24, not built): saving a goal inserts a
  row whose `effectiveAt` is this week's start. The goal for a week is the latest row on or
  before it (the latest `createdAt` wins within a week). "No goal right now" is a `no_goal`
  row. Nothing is copied from week to week.
- **C.Flo holds each week's results**: one row per user per week, with the score (null until
  calculated; where it's calculated is still open), the goal in effect that week, and
  `valueAchieved`, recomputed whenever a swim in that week changes.

## 6. Apple Health and leaderboards (Phase 2)

| Class | Table | Status | Key attributes |
|---|---|---|---|
| HealthKitWorkout (was WearableWorkout) | — | Phase 2 | profile, healthKitUuid (unique), startedAt, endedAt, distanceMeters, session? (the SwimSession it pre-filled) |
| LeaderboardEntry | — | derived | board (friends / public), weekStart, profile, totalDistanceMeters, rank |
| Profile (Phase 2 fields) | `profile` | Phase 2 | onLeaderboards, onPublicLeaderboard |

```mermaid
classDiagram
  Profile "1" *-- "0..*" HealthKitWorkout : owns
  HealthKitWorkout "0..1" -- "0..1" SwimSession : pre-fills
  HealthKitWorkout ..> LeaderboardEntry : counts distance
  Profile ..> LeaderboardEntry : appears on
```

- **Only four values sync** from Apple Health: the workout's id, start, end and distance.
  They come from any device that writes swims to HealthKit.
- **Heart rate isn't read at all** (decided 2026-11-21, after Brett's work on the app).
- A workout's start and end **pre-fill a SwimSession** that the user completes. The link
  to the workout is what marks a log as Apple Health, so leaderboards can tell it from a
  manual log.
- **Leaderboards rank total Apple Health distance for the week.** Logged swims don't count.
  The friends board is the user's accepted SwimBuddies; the public board is everyone who
  opted in. Joining is opt-in: `onLeaderboards` is the single switch to appear on and see
  the friends board (iOS CLAUDE.md §7.8), and `onPublicLeaderboard` opts in to the public
  board.

## Not in the model

- **Finn and the AI swim planner** (AiPlanRequest, SessionTarget): dropped 2026-11-19.
- **FreeWindow** (suggested openings): dropped 2026-11-21, since users plan every swim by
  hand.
- **Push device tokens**: not until push notifications are back in scope.
- **Raw HealthKit data**: stays on the phone. Heart rate isn't read.
- **How C.Flo is calculated**: still being decided (only the weekly score is stored).

## Open (TBD)

- **`user_schedule`**: planned swims belong to the profile since 2026-11-23, so nothing
  points at it. Don't drop it yet; decide later.
- **Where C.Flo is calculated**: only the weekly score is stored.
- **Limits**: how often someone can ask again after a decline (`declinedCount`), and the
  daily request limit's number. The backend has no limit on buddies per swim; the app may.
- **Deleting a group's root swim**: the API should move the group to another root first.
- **Notifications, CalendarConnection**: planned, no table yet.

## Decisions

- 2026-11-25 (Shayan): `docs/contract/` holds the shared contract (`domain-model.md`,
  `api-contract.md`, later `openapi.json`); this file moved there and is the only UML.
- 2026-11-24 (Shayan): goals become a history of changes with a `no_goal` type; each
  week's result (`valueAchieved`, the goal in effect) moves to `cflo`. Swim totals are
  computed by the backend only. Migration not written yet.
- 2026-11-23 (Brett and the head of backend): tables for what the iOS app has built.
  Planned swims belong to the profile, with weekly repeats (series) and reminders; anyone
  in a swim can invite any number of buddies (invite per connection, group root). One
  SwimBuddy row per pair, declines kept and counted. A logged swim's workout is three
  tables (exercises, sets, set rests); its id is a UUID, every other new id an int.
  `isHealthKit` flag instead of a workout link for now. Goals are stored per week with
  the value achieved; C.Flo is one score per week. Profile loses `avatar_url`, its display
  name is optional and usernames are unique ignoring case.
- 2026-11-21 (team meeting): users create swims by hand, so FreeWindow is gone and
  BusyInterval is only for a conflict warning. SwimBuddy is a two-person connection; a swim
  can invite any accepted buddies (SwimInvite). Apple Health syncs id, start, end and
  distance; heart rate isn't read. Leaderboards stay in Phase 2 and rank
  weekly Apple Health distance, with a friends board and an opt-in public board. Manual
  logging, goals and C.Flo stay in scope. Google OAuth verification for calendar access is
  still to be worked out.
- 2026-11-21 (Brett, app work): one goal at a time (swims, time or metres per week); a
  workout is an ordered list of exercises and sets with rests; metres only; a log may name
  an "other pool" in free text.
- 2026-11-21: a swim's schedule status is computed, never stored; slots keep their ids.
- 2026-11-19: Finn and the AI swim planner dropped.
