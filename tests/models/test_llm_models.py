import sqlalchemy as sa

from app.models._columns import utc_now
from app.models.llm import JobStatus, LlmJob, LlmQuotaUsage


def make_job() -> LlmJob:
    return LlmJob(kind="extract_schedule", budget="scraper", input={"text": "..."})


def test_new_job_is_queued_and_ready_to_run():
    job = make_job()

    assert job.status == JobStatus.QUEUED
    assert job.attempts == 0
    assert job.not_before <= utc_now()


def test_job_timestamps_are_timezone_aware():
    job = make_job()

    assert job.created_at.tzinfo is not None


def test_job_status_is_stored_as_its_value_not_a_postgres_enum():
    column_type = LlmJob.__table__.c.status.type  # type: ignore[attr-defined]

    assert isinstance(column_type, sa.Enum)
    assert column_type.native_enum is False
    assert column_type.enums == ["queued", "running", "succeeded", "dead"]


def test_job_table_has_no_foreign_keys_to_producers():
    # Producers point to jobs, never the reverse (see ARCHITECTURE.md).
    assert LlmJob.__table__.foreign_keys == set()  # type: ignore[attr-defined]


def test_new_quota_row_starts_empty():
    usage = LlmQuotaUsage(budget="scraper", model="gemini-flash-lite", day=utc_now().date())

    assert (usage.requests, usage.input_tokens, usage.output_tokens) == (0, 0, 0)
    assert usage.blocked_until is None
