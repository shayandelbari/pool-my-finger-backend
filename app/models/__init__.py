# Data models go here: one file per table (pool.py, schedule.py, ...).
#
# Import every table module (or subpackage) below. `import app.models` must register
# every table on SQLModel.metadata, because that is how Alembic finds them.
from app.models import auth, llm, pool, scraper, user

__all__ = ["auth", "llm", "pool", "scraper", "user"]
