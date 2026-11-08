from datetime import date, datetime

from sqlmodel import Field, SQLModel

from app.models._columns import utc_now


class LlmQuotaUsage(SQLModel, table=True):
    """How much of one budget's quota a model has used on one day.

    Gemini's daily limits reset at midnight Pacific time, so `day` is the date in
    America/Los_Angeles, not UTC. `budget` matches LlmJob.budget: each budget has its
    own Google project, and so its own limits.

    Workers reserve a request atomically before calling the model
    (UPDATE ... SET requests = requests + 1 WHERE requests < limit), so several
    workers can't overspend a budget together.
    """

    __tablename__ = "llm_quota_usage"

    budget: str = Field(primary_key=True, max_length=50)
    model: str = Field(primary_key=True, max_length=100)
    day: date = Field(primary_key=True)

    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    # Set after a rate-limit error (429): skip this model for this budget until then.
    blocked_until: datetime | None = None

    updated_at: datetime = Field(default_factory=utc_now, sa_column_kwargs={"onupdate": utc_now})
