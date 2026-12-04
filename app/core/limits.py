"""Hard limits the API enforces. Named constants, read by the routes and models.

Changing a number here does not change a table. See docs/contract/api-contract.md.
"""

# GET /pools?days accepts 0 through this many. Pool detail always builds this many days.
POOL_LIST_MAX_DAYS = 7
POOL_DETAIL_DAYS = 7

# GET /usernames/{username}: this many checks per client per window, then 429.
USERNAME_CHECK_LIMIT = 30
USERNAME_CHECK_WINDOW_SECONDS = 60

# A username is this many characters at most. The comparison ignores case.
USERNAME_MAX_LENGTH = 30

# One exercise, and one set. Changing these does not change a table.
WORKOUT_DISTANCE_MAX = 10_000
WORKOUT_DURATION_MAX = 4 * 60 * 60
WORKOUT_REST_MAX = 60 * 60
WORKOUT_REPEAT_MAX = 50
WORKOUT_ROUNDS_MAX = 50
WORKOUT_ITEMS_MAX = 100
WORKOUT_SET_ITEMS_MAX = 30

# A request body larger than this is refused with 413 before it is read. A full workout
# at its caps is far below it.
REQUEST_BODY_MAX_BYTES = 256 * 1024

# Swim Buddy requests. The daily count uses requested_by and requested_at.
BUDDY_REQUESTS_PER_DAY = 20

# A goal value above this is refused. The database only requires a value above 0.
GOAL_VALUE_MAX = 1_000_000
GOAL_HISTORY_WEEKS = 12
CFLO_WEEKS = 30

# A weekly series is created only this far ahead. The daily job that rolls it forward is later.
SERIES_HORIZON_WEEKS = 12

# Back-to-back sessions join when the next starts this many minutes after the previous ends.
MAX_JOIN_GAP_MINUTES = 15

# A City change writes swim_shortened only for swims that start within this many hours.
SHORTEN_NOTICE_HOURS = 48

# Google Calendar. A sync this soon after the last one does not ask Google again.
CALENDAR_SYNC_MIN_SECONDS = 60
# GET /me/calendar/busy refuses a window longer than this.
CALENDAR_BUSY_MAX_DAYS = 84
# Queued Google writes: how many one run retries, and the longest wait between tries
# (1, 2, 4, ... minutes, then every 6 hours).
CALENDAR_RETRY_BATCH = 200
CALENDAR_RETRY_MAX_MINUTES = 360

# Apple Health import. A workout outside these is refused with 422.
HEALTH_WORKOUT_DISTANCE_MAX = 50_000
HEALTH_WORKOUT_DURATION_MAX = 8 * 60 * 60

# The public leaderboard lists this many rows, plus the caller's own row when it is lower.
PUBLIC_BOARD_SIZE = 20
