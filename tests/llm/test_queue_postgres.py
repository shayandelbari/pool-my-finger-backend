"""What only Postgres can show: two workers never get the same job."""

from uuid import uuid4

from sqlalchemy import delete
from sqlmodel import Session, col

from app.core.db import get_engine
from app.llm import queue
from app.models._columns import utc_now
from app.models.llm import LlmJob
from tests.test_db import requires_db

pytestmark = requires_db


def test_a_job_being_claimed_is_skipped_by_other_workers():
    # Two real connections are needed, so this test commits. It uses a kind of its own
    # and deletes its job afterwards.
    engine = get_engine()
    kind = f"test_claim_{uuid4().hex[:8]}"
    with Session(engine) as setup:
        job_id = queue.enqueue(setup, kind=kind, budget="test", input={}).id
        setup.commit()
    try:
        with Session(engine) as first, Session(engine) as second:
            assert queue.claim(first, utc_now(), job_id=job_id) is not None
            # `first` hasn't committed: the row is locked. SKIP LOCKED means `second`
            # gets nothing straight away instead of waiting for the lock.
            assert queue.claim(second, utc_now(), job_id=job_id) is None
            first.commit()
            # Committed: the job is now running under a lease, so still not claimable.
            assert queue.claim(second, utc_now(), job_id=job_id) is None
    finally:
        with Session(engine) as cleanup:
            cleanup.exec(delete(LlmJob).where(col(LlmJob.kind) == kind))  # type: ignore[call-overload]
            cleanup.commit()
