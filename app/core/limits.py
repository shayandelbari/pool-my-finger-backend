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
