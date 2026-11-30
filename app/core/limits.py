"""Hard limits the API enforces. Named constants, read by the routes and models.

Changing a number here does not change a table. See docs/contract/api-contract.md.
"""

# GET /pools?days accepts 0 through this many. Pool detail always builds this many days.
POOL_LIST_MAX_DAYS = 7
POOL_DETAIL_DAYS = 7
