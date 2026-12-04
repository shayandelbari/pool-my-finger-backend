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
  yet. The user-owned tables below are built as of 2026-11-30. Joined swims are still a
  draft.
- **Ids:** catalog rows are integers; every user-owned row is a UUID, made by whoever
  creates it (the app or the backend). Decided 2026-11-25, replacing the 2026-11-23
  integers. Built 2026-11-30.
- Changes go through a pull request to the backend repo; the iOS repo keeps no copy and
  reads this folder.
- Last updated 2026-11-30 (see "Decisions" at the end). **Reviewed** with the rest of the
  contract (2026-11-27); open items are under "Open (TBD)".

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
| SwimSlot (was TimeBlock / FreeSwimSlot) | `swim_slot` | built | weekday, startTime, endTime, audience, audienceLabel, minAge?, maxAge?, isCancelled, lanes (yes / no / unknown), laneCount?, lanesFromNotes, source (page / llm), notice?, removedAt? |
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
- **Lane swimming is the slot's `lanes`, not an audience** (built 2026-12-04). A time the
  page lists under "For lane swimming" and under another heading is one slot, in lanes;
  lane times the model reads in the description mark the slot they match, or become their
  own slot (`source = llm`, audience `other`) when the timetable doesn't list them.
  `lanesFromNotes` says which writer set `lanes`, so each clears only its own.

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
| Profile | `profile` | built | id (Supabase Auth user id; FK to `auth.users`, on delete cascade), username (unique ignoring case), displayName?, timezone, homeRegion? |
| UserSchedule | `user_schedule` | **dropped** (2026-11-30) | nothing pointed at it; planned swims belong to the profile |
| ScheduledSwim | `scheduled_swim` | built | id (UUID made by the app, or derived from the series id and the date), profile, onDate (Montréal date), startsAt, endsAt (the whole swim), googleEventId? (written by the backend only), calendarState (none / pending / synced / removed_by_user / moved_by_user), series?, invitedFrom?; unique (profile, id) and (id, profile, onDate); `slot`, `group`, `status` and `reminderMinutesBefore` are not columns |
| ScheduledSwimPart | `scheduled_swim_part` | built | swim, position (1, 2, …), slot (FK to `swim_slot`, RESTRICT), profile and onDate (copies, so the part cannot disagree with its swim), group?; primary key (swim, position); unique (profile, slot, onDate) |
| ScheduledSwimSeries | `scheduled_swim_series` | built | id (UUID made by the app), profile, firstDate, lastDate? (a weekly repeat; one ScheduledSwim per date); unique (profile, id). The sessions it repeats are parts, not a slot column |
| ScheduledSwimSeriesPart | `scheduled_swim_series_part` | built | series, position, slot (FK to `swim_slot`, RESTRICT), profile (a copy); primary key (series, position) |
| SwimGroup | `swim_group` | built | id (UUID made by the backend), slot, onDate; the people swimming together in that session, each through a ScheduledSwimPart |
| SwimBuddy | `swim_buddy` | built | id (UUID made by the backend), userLow, userHigh (the pair in a fixed order, userLow < userHigh, plain unique), requestedBy, blockedBy?, status (pending / accepted / declined / blocked), declinedCount, createdAt, requestedAt, respondedAt?; one row per pair |
| ScheduledSwimInvite (was SwimInvite) | `scheduled_swim_invite` | built | id (UUID made by the backend), swim (the inviter's own ScheduledSwim), swimBuddy (the connection to the invitee), status (invited / accepted / declined), createdAt, respondedAt?; unique (swim, swimBuddy) |
| Notification | `notification` | built | id (UUID made by the backend), profile, kind, swim?, onDate?, message, cityText?, checkedAt?, data? (JSON, by kind), createdAt, readAt?, resolvedAt?; at most one unresolved notice per (swim, kind); invite and buddy request notices (`swim_invite`, `buddy_request`, proposed 2026-12-05) have no swim and name their invite or request in data, one open notice each |

```mermaid
classDiagram
  Profile "1" *-- "0..*" ScheduledSwim : plans
  Profile "1" *-- "0..*" ScheduledSwimSeries : repeats
  ScheduledSwimSeries "0..1" -- "1..*" ScheduledSwim : one per date
  ScheduledSwim "1" *-- "1..*" ScheduledSwimPart : covers
  ScheduledSwimSeries "1" *-- "1..*" ScheduledSwimSeriesPart : repeats
  SwimSlot "1" -- "0..*" ScheduledSwimPart : commits
  ScheduledSwim "0..1" -- "0..*" ScheduledSwim : invitedFrom
  SwimGroup "0..1" o-- "1..*" ScheduledSwimPart : swimming together
  SwimSlot "1" -- "0..*" SwimGroup : on one date
  Profile "1" -- "0..*" SwimBuddy : requester or addressee
  ScheduledSwim "1" *-- "0..*" ScheduledSwimInvite : invites
  ScheduledSwimInvite "0..*" -- "1" SwimBuddy : sent over
  Profile "1" *-- "0..*" Notification : gets
  class ScheduledSwim {
    +slot() SwimSlot
    +pool() Pool
    +scheduleStatus(date) SwimStatus
    +invite(buddies) ScheduledSwimInvite
    +reschedule(start, end) leaves its group
    +cancel() deletes; leaves its group
  }
  class ScheduledSwimInvite {
    +accept() ScheduledSwim new copy, or the invitee's own swim joined
    +decline()
  }
  class SwimBuddy {
    +accept()
    +decline()
    +block() from any state; never shown to the blocked person
    +unblock()
    +other(profile) Profile
  }
```

- **Users plan every swim by hand.** A swim is planned from a pool's slot and links to it
  by foreign key, with no copy of the slot's fields. The pool comes from the slot.
- **A swim's schedule status is derived, never stored**: on as planned, cancelled (that
  date only), no longer on the schedule (slot removed), pool closed, or partial closure.
  One pure function computes it from the catalog, and the same function builds the
  catalog's dated days (2026-11-26), so the two can't disagree. Only notifications are
  written. Statuses: on, cancelled, removed, pool closed, partial closure, changed,
  and shortened (some of a swim's sessions still run and others don't).
- **One swim per user per session** (2026-11-26): unique (profile, slot, onDate). The
  backend refuses plans that can't happen (wrong day, cancelled, past); the app never
  offers them.
- **A swim can cover back-to-back sessions** (decided 2026-11-30; replaces the
  `join_id` draft). One ScheduledSwim, one or more ScheduledSwimPart rows. Sessions at
  one pool on one date join when the next starts 0 to 15 minutes after the previous
  ends. The swim stores the overall start and end. Each part's status is computed, and
  the swim's status is the most serious of those, or `shortened` when some sessions
  still run and others don't. A part the City cancels is kept, so the swim shrinks to
  the sessions still running. The calendar event, the invites and the log stay on the
  swim. "Swimming with" is everyone in any of its parts' groups.
- **SwimBuddy is the two-person connection**, added by exact username and accepted by the
  other person, with a daily request limit. It matches the iOS app's `SwimBuddy`.
- **Planned swims belong to the profile** (2026-11-23). A weekly repeat is a
  ScheduledSwimSeries with one ScheduledSwim per date, so one date can be paired, logged
  or deleted alone, and "this and all future" deletes the series' rows from a date on.
  Cancelling deletes (2026-11-26): deleting a planned swim never touches a logged swim,
  which keeps its own data and only loses the link. History is logged swims only.
- **Anyone in a swim can invite any number of their accepted buddies** (one
  ScheduledSwimInvite per connection; inviting again reuses it). Each one who accepts gets
  their own ScheduledSwim in the same SwimGroup, pointing at the swim the invite came from
  (`invitedFrom`); an invitee who had already planned that session has their swim joined
  instead. "Swimming with" is everyone else in the group.
- **Each person owns their own swim; nobody owns the group** (2026-11-26). Anyone who
  cancels or changes their swim, the organizer included, leaves the group; the others are
  notified and decide whether to go. A group lasts while two people are in it. No member's
  row holds the group together, so deleting an account can't break it.
- **One SwimBuddy row per pair.** A declined request is kept and counted
  (`declinedCount`), so the API can limit how often someone asks again; a new request
  reuses the row.
- **Notifications are in-app only** (no push until the team has a paid Apple Developer
  account), and schedule notices are written only for swims in the next 48 hours.
- **Calendar notices have no 48-hour limit** (2026-11-29): an event the user deleted or
  moved, or a connection that needs reconnecting, is something the user did, so they're
  told whatever the swim's date. A notice that asks a question stays unresolved
  (`resolvedAt` empty) until the user answers through one of the routes it points to; the
  backend then resolves it. Reading a notice doesn't answer it.

## 4. Calendar (Phase 1; decided 2026-11-29, built 2026-11-30)

| Class | Table | Status | Key attributes |
|---|---|---|---|
| CalendarConnection | `calendar_connection` | built | profile (primary key; FK, on delete cascade), googleAccountEmail, googleSubject (Google's `sub`), calendarId (the dedicated "Pool My Finger" calendar), refreshTokenEncrypted, grantedScopes, syncToken?, lastSyncedAt?, status (active / needs_reconnect), connectedAt, updatedAt |
| CalendarOutbox | `calendar_outbox` | built | id (UUID made by the backend), profile, swimId (no FK: a delete outlives the swim), eventId, action (upsert / delete), attempts, nextAttemptAt, lastError?, createdAt |
| GoogleCalendarPort | — | interface | createCalendar(), calendarExists(id), deleteCalendar(id), upsertEvent(event), deleteEvent(id), listChanges(syncToken), freeBusy(from, to) |
| SwimEvent | — | derived | the Google event built from a ScheduledSwim and its schedule status: id, title, start, end, location, description, `pmf_swim_id` |
| BusyInterval | — | value | start, end |

```mermaid
classDiagram
  Profile "1" *-- "0..1" CalendarConnection : owns
  Profile "1" *-- "0..*" CalendarOutbox : pending writes
  ScheduledSwim "1" -- "0..1" SwimEvent : mirrored as
  GoogleCalendarPort ..> CalendarConnection : uses credentials
  GoogleCalendarPort ..> SwimEvent : writes
  GoogleCalendarPort ..> BusyInterval : freeBusy
```

- **The backend owns the Google connection** (2026-11-29; replaces "connected on the
  phone, writes go app → Google"). The app only shows Google's consent screen and sends the
  one-time code it gets back (iOS: GoogleSignIn's `serverAuthCode`, with the backend's web
  client ID as the server client ID; an Android or web version would do the same). The
  backend exchanges it for a refresh token and stores it encrypted; access tokens aren't
  stored. Why: the backend must change events after a scraper run while the app is closed,
  and a later Android or web app then needs no calendar code of its own.
- **One dedicated "Pool My Finger" calendar**, made when the user connects, with the scopes
  `calendar.app.created` and `calendar.freebusy`: PMF can't read or change the user's other
  events. Google's consent screen lets users untick a scope, so the backend checks
  `grantedScopes` and refuses a connection without both (`missing_scopes`).
- **Every planned swim goes into the calendar while connected** (2026-11-29): planned by
  hand, made by a series or by the daily series job, or the copy made when an invite is
  accepted. There's no per-swim toggle. Connecting adds the user's future planned swims.
- **One event per ScheduledSwim**: a series' dates are separate events, with no repeat
  rule, so one date can be cancelled or marked alone. A swim that covers several sessions
  is still one event. It runs from the overall start to the end of the last session still
  running, and its title is marked when the swim's status isn't `on`. The event id is the swim's UUID
  without hyphens (Google event ids allow 0–9 and a–v), so a retried write can't make a
  duplicate. `googleEventId` keeps the id in use, in case a restored event needs a new one.
  Every event carries `extendedProperties.private.pmf_swim_id`.
- **The event mirrors the swim and its schedule status**, built by one pure function
  (`SwimEvent`): title "Swim · <pool name>", the swim's start and end, the pool's address as
  the location. When the status isn't `on`, the title starts with it ("⚠️ Cancelled by the
  City", "⚠️ No longer on the schedule", "⚠️ Pool closed", "⚠️ Partial closure", "⚠️ Hours
  changed") and the City's sentence goes in the description. A City change never deletes
  the event; when the City undoes it, the next write puts the plain title back. PMF sets no
  reminders (swim reminders were dropped): the event follows the PMF calendar's default reminders,
  which the user controls in Google.
- **When PMF writes:** in the request that plans, changes or cancels a swim (cancelling
  deletes its event); after each scraper import, for swims whose status changed; and in the
  daily series job, for the rows it adds or moves. A write that fails goes to
  `calendar_outbox` and is retried every 15 minutes (the Calendar workflow), waiting
  longer after each failure. The swim is saved either way: our database is the plan.
- **Sync, Google → PMF** (2026-11-29): the backend lists what changed in the PMF calendar
  since `syncToken` (Google's incremental sync, which includes deleted events). It runs when
  the app calls `POST /me/calendar/sync` on opening and every 15 minutes (the Calendar
  workflow). No push
  channels (`events.watch`): they need a public webhook. For an event of a future swim:
  - **deleted by the user** → `calendarState = removed_by_user` and a
    `calendar_event_deleted` notice, "Cancel the swim too?". Answers: cancel the swim,
    keep the swim without an event, or put the event back.
  - **moved by the user** (its start or end differs from the swim's) →
    `calendarState = moved_by_user` and a `calendar_event_moved` notice with the new times.
    Answers: put it back (the event is rewritten at the swim's time) or plan another swim
    (this swim is cancelled, which deletes the event).
  - While a swim is `removed_by_user` or `moved_by_user`, PMF doesn't write its event or
    send the notice again until the user answers. PMF's own writes come back in the next
    sync too and match the swim, so they're ignored. Other edits (title, description) are
    overwritten at the next write.
- **Conflict check:** while a swim is being planned, the app asks `GET /me/calendar/busy`;
  the backend asks Google's free/busy API about the user's primary calendar (PMF's own
  calendar is left out). Overlaps show a warning; nothing is stored. If Google doesn't
  answer, the app plans the swim without a warning.
- **Disconnecting** revokes the token and, if the user chooses, deletes the PMF calendar;
  deleting the account revokes it first. A token Google refuses (`invalid_grant`: revoked by
  the user, or Google's 7-day limit while the project is in testing mode) sets
  `status = needs_reconnect`, stops writes and sends one `calendar_needs_reconnect` notice.
  Reconnecting with another Google account (another `googleSubject`) makes a new PMF
  calendar: the old one can't be reached anymore.
- **Secrets:** the Google OAuth client secret and the token encryption key are backend
  settings (`SecretStr`); the scheduled scraper job needs them too.
- **Open:** calendar scopes need Google's OAuth verification before a public launch
  (unverified apps are capped at 100 users).

## 5. My Swims: log, goals, history and trends (Phase 1, user-owned)

Follows the app's decisions of 2026-11-21 (Brett): the iOS `SwimSession` model and the
`MySwimsRepository` / `GoalRepository` contracts are the reference for field details.

| Class | Table | Status | Key attributes |
|---|---|---|---|
| SwimSession | `swim_session` | built | id (UUID made by the app), profile, startedAt (not in the future), pool? **or** otherPoolName? (or neither), poolLengthMeters (25 default, not shown), notes?, isHealthKit, scheduledSwim? (the planned swim it logs, at most one log each; same user), workout (JSONB, format in `api-contract.md`), totalMeters, totalSeconds (computed by the backend on save) |
| ~~SwimExercise, SwimSet, SwimSetRest~~ | `swim_exercise`, `swim_set`, `swim_set_rest` | **dropped** (2026-11-30) | replaced by `swim_session.workout`: exercises, rests and sets are objects in the JSON, not rows |
| Goal | `goal` | built | id (UUID), profile, type (frequency / distance_meters / time_mins / no_goal), goalValue? (null only for no_goal), effectiveAt (the week it applies from: next Monday, or this week for a first goal), createdAt; one row per change, never updated |
| CFlo | `cflo` | built | id (UUID), profile, weekStart, score? (left null: C.Flo is computed on request, 2026-12-01), goal? (the goal in effect that week), valueAchieved? (in that goal's unit; time goals in whole minutes rounded down); one per week |
| ProgressSummary | — | derived | rangeStart, rangeEnd, sessionCount, totalDistanceMeters, totalDurationSeconds |

```mermaid
classDiagram
  Profile "1" *-- "0..*" SwimSession : logs
  Profile "1" *-- "0..*" Goal : one per change
  Profile "1" *-- "0..*" CFlo : one per week
  CFlo "0..*" -- "0..1" Goal : goal in effect
  SwimSession "0..1" -- "0..1" ScheduledSwim : may fulfil
  SwimSession ..> ProgressSummary : derives
  class SwimSession {
    +workout JSONB exercises, rests and sets in order
    +totalMeters Int stored
    +totalSeconds Int stored
  }
```

- **The workout** is one ordered list of exercises, rests and sets. An exercise needs a distance
  **or** a duration; it repeats itself `repeatCount` times. A set plays its exercises and
  rests in order for `rounds` rounds (exercises in a set can have their own repeats).
- **Distances are metres only**; durations are seconds. Strokes: front crawl, backstroke,
  breaststroke, butterfly, kick, pull, drill, mixed.
- **Rest counts toward time**: an exercise's rest follows each repeat; rest after the last
  repetition counts unless nothing comes after it in the swim. A top-level rest counts once, by the same rule (a rest at the very end of the swim doesn't count). A swim's total time is
  exercise times plus counted rest; there is no typed total.
- A planned swim with a linked log counts as logged. History and trends come from all of a
  user's logs, manual or pre-filled from Apple Health.
- **Totals are computed by the backend only** (decided 2026-11-24): one function applies the
  rules above; the API sends each swim's totals and the app never computes them.
- **Goals are a history of changes** (decided 2026-11-24, not built): saving a goal inserts a
  row whose `effectiveAt` is this week's start. The goal for a week is the latest row on or
  before it (the latest `createdAt` wins within a week). "No goal right now" is a `no_goal`
  row. Nothing is copied from week to week.
- **C.Flo holds each week's results**: one row per user per week, with the goal in effect that
  week and `valueAchieved`, recomputed whenever a swim in that week changes. The score column
  stays null: the C.Flo score is computed on every read by replaying the goal history and the
  swims that count (`app/cflo/`, formula in `api-contract.md`, decided 2026-12-01).

## 6. Apple Health and leaderboards (Phase 2; decided 2026-12-03)

| Class | Table | Status | Key attributes |
|---|---|---|---|
| SwimSession (Phase 2 field) | `swim_session` | built 2026-12-03 | healthKitUuid? (HealthKit's workout id; unique per profile; only on Apple Health swims) |
| LeaderboardEntry | — | derived, built 2026-12-03 | board (buddies / public), weekStart (Monday; the same for everyone, Montréal time), profile, name, distanceMeters, rank |
| Profile (Phase 2 fields) | `profile` | built 2026-12-03 | onLeaderboards, onPublicLeaderboard |

```mermaid
classDiagram
  Profile "1" *-- "0..*" SwimSession : owns
  SwimSession ..> LeaderboardEntry : counts distance (Apple Health swims only)
  Profile ..> LeaderboardEntry : appears on
```

- **Only four values sync** from Apple Health: the workout's id, start, end and distance.
  They come from any device that writes swims to HealthKit. The app sends only workouts
  a device recorded, never ones typed into the Health app by hand
  (`HKMetadataKeyWasUserEntered`); those become ordinary logs.
- **Heart rate isn't read at all** (decided 2026-11-21, after Brett's work on the app).
- The import **creates the SwimSession** the workout pre-fills, with `is_health_kit`
  true, HealthKit's workout id in `healthkit_uuid` and Health's distance and time in its
  totals, locked. The user completes it (pool, notes, workout). The id is unique per
  profile, so a workout is never imported twice while its swim exists. There is no
  separate HealthKitWorkout table (decided 2026-12-03): a deleted Apple Health swim can
  come back if old workouts are read again (a reinstall, the 90-day import).
- **Two boards, this week only** (decided 2026-12-03): Swim Buddies (the user and their
  accepted buddies) and public (everyone who opted in). Both rank total Apple Health
  distance for the current week, Monday 00:00 to Monday 00:00 Montréal time, the same for
  everyone. Logged swims don't count. Nothing is stored: each board is computed on
  request from `swim_session`.
- **Opt-in, two switches:** `onLeaderboards` to appear on and see the buddies board,
  `onPublicLeaderboard` for the public board. Either, both or neither.
- **Who is listed:** nobody at 0 m, the user included. Equal distances share a rank
  (1, 2, 2, 4), listed alphabetically by the name shown. The buddies board lists everyone
  who qualifies; the public board the top 20, plus the user's own row below them.
- **Names:** the buddies board shows the display name, or the username. The public board
  shows the username.
- **Not in the first demo:** Report a problem, and reporting a username on the public
  board (with a generated name while it's under review). They come back with Report a
  problem, before the app is published.

## Not in the model

- **Finn and the AI swim planner** (AiPlanRequest, SessionTarget): dropped 2026-11-19.
- **FreeWindow** (suggested openings): dropped 2026-11-21, since users plan every swim by
  hand.
- **Push device tokens**: not until push notifications are back in scope.
- **Raw HealthKit data**: stays on the phone. Heart rate isn't read.

## Open (TBD)

- **Storing C.Flo**: it's computed on request since 2026-12-01 and `cflo.score` stays null.
  To confirm with Shayan: keep that, or store each week's score and recalculate from the
  changed week on every swim or goal change.

## Decisions

- 2026-12-04 (Shayan): lane swimming moves from the audience to `SwimSlot.lanes`, ending
  the duplicate sessions (one per time). A lane row that says more than "in lanes"
  (another cancelled state, ages of its own) stays its own slot. Migration `7c1e4a9d2b60`.
- 2026-12-03 (Brett, leaderboards session): two weekly boards (Swim Buddies and public)
  of Apple Health distance, computed on request, with two separate opt-ins. Public board:
  usernames, the top 20 plus the user's own row. Nobody at 0 m; shared ranks. The Apple
  Health import creates the locked swim log and stores HealthKit's workout id on it, so a
  workout isn't imported twice (a column, not a HealthKitWorkout table). Month and
  quarter boards are after Phase 2; reporting is not in the first demo. Migration
  `c0a1user0019`.

- 2026-12-01 (Brett): C.Flo's formula is decided and computed on request by replaying the
  goal history and the swims that count; `cflo.score` stays null, so no migration. Only
  swims of at least 15 minutes or 300 m count toward goals and C.Flo, at most 2 a day an hour
  apart. Each week has a `week_target`, shortened in the week a goal starts mid-week.
- 2026-11-30: a planned swim can cover back-to-back sessions. The swim stays one row;
  `scheduled_swim_part` lists its sessions and `scheduled_swim_series_part` lists a
  repeat's. This replaces the `join_id` draft: no `join_id`, no
  `PUT /me/planned-joins`, no `scope=join`. Migration `c0a1user0018`.

- 2026-11-30 (Shayan, review of the routes): leaving a group (cancelling, or changing
  your own time) notifies the others with a `swim_buddy_left` notice, and a group down to
  one person ends. Rest with nothing after it in the swim doesn't count toward time. A
  declined request answers like one still waiting, so the after-a-decline limit is
  dropped; a blocked person who wasn't waiting on their own request no longer sees the
  row. An Apple Health swim keeps its start, distance and time; the rest can be edited.

- 2026-11-30 (review of the built tables): a session can have any number of swim groups;
  foreign keys between two tables that both cascade from `profile` use `NO ACTION`, so
  deleting an account can't fail on the order of the cascade; every enum column has a
  CHECK. Migrations `c0a1user0015` to `c0a1user0017`.

- 2026-11-30: the user-owned tables match the agreed columns. Migrations `c0a1user0001`
  through `c0a1user0013`. Joined swims (`joinId`) stay a draft and are not in the tables.
  The C.Flo formula is still open; `score` is nullable and nothing computes it.
- 2026-11-29 (Brett, draft, **replaced 2026-11-30**): a swim across sessions was one row
  per session sharing a `joinId`. The team dropped that. See the 2026-11-30 decision.
- 2026-11-29 (Shayan): swim reminders are dropped, since the app has no push notifications.
  `reminderMinutesBefore` leaves `ScheduledSwim` and the plan bodies; the built column
  `reminder_minutes_before` is dropped in a migration (not written yet). Users who connect
  Google Calendar get their calendar's own reminders.

- 2026-11-29 (Shayan): Google Calendar is written by the backend, not the app. The app
  sends a one-time Google code; the backend keeps an encrypted refresh token in
  `calendar_connection`. One dedicated PMF calendar (`calendar.app.created` and
  `calendar.freebusy`); every planned swim is added while connected; one event per swim,
  its id made from the swim's. City changes mark the event's title (partial closure too) and
  never delete it. Incremental sync on app open and after each scraper run: an event the
  user deleted asks "Cancel the swim too?", a moved one asks to put it back or plan another
  swim. Free/busy goes through the backend. Notifications become a Phase 1 table, and
  calendar notices have no 48-hour limit. Not built.

- 2026-11-27 (Shayan): database rules: composite foreign keys so links between a user's
  rows can't cross users; CHECKs on every status and type column; `updated_at` set on
  every write; `profile.id` references `auth.users` on delete cascade; indexes for the two
  main list queries; `user_schedule` dropped. A series makes rows up to 12 weeks ahead,
  rolled by a daily job. Removed slots are deleted once their period ended and no planned
  swim points at them. C.Flo is calculated by the backend. Not built.

- 2026-11-27 (Shayan): Swim Buddy pairs are stored in a fixed order with `requestedBy` and
  `blockedBy`. Block works from any state, can be undone, and is never shown to the
  blocked person; a request back accepts the pending one; removing or blocking withdraws
  pending invites over that connection. Declined requests show to the sender as pending.

- 2026-11-27 (Shayan): a goal change applies from next Monday; a first goal (from none or
  no_goal) applies at once. A weekly job writes each week's `cflo` row, so a week with no
  activity is missed; after two missed weeks in a row it stops until the user swims again.
  "Goal met N of 12" counts completed weeks only; time goals compare in seconds. Catalog
  sessions carry a state (on, cancelled, pool closed, partial closure, changed).

- 2026-11-26 (Shayan): one swim per user per session (unique profile, slot, date). In a
  group each person owns their own swim and nobody owns the group: anyone who cancels or
  changes their swim, the organizer included, leaves the group and the others are
  notified. Groups move to a `swim_group` table (replacing `group_root_id`). Accepting an
  invite for a session already planned joins that swim to the group. The catalog sends
  the schedule as dated days worked out by the backend (`GET /pools?days=0..7`, 7 on
  `GET /pools/{id}`), plus the periods covering the next 7 days on the detail route. Not
  built.

- 2026-11-26 (Shayan): the workout is one JSONB column on `swim_session` (exercise, rest
  and set objects; rests also at the top level), replacing `swim_exercise`, `swim_set` and
  `swim_set_rest`. Totals are integer columns computed by the backend on save. A swim with
  no workout is allowed. Limits and size caps live in `app/core/limits.py`. Not built.

- 2026-11-26 (Shayan): cancelling a planned swim deletes it, so `scheduled_swim.status`
  goes (not built); history shows logged swims only. Swim invites live under planned swims
  in the API.
- 2026-11-25 (Shayan): every user-owned table gets a UUID primary key (planned swims,
  series, invites, buddies, goals, C.Flo, workout steps), made by whoever creates the row;
  catalog rows stay integers. Weeks start on Monday; leaderboards reset for everyone at
  Monday 00:00 Montréal time. Migration not written yet.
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
