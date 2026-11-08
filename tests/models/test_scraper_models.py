from app.models._columns import utc_now
from app.models.scraper import PageSnapshot, ScrapeTarget


def make_target() -> ScrapeTarget:
    return ScrapeTarget(
        source_id="pool-centre-du-plateau",
        url="https://montreal.ca/en/places/pool-centre-du-plateau",
    )


def test_new_target_is_due_right_away():
    target = make_target()

    assert target.next_check_at <= utc_now()
    assert target.is_listed is True
    assert target.consecutive_failures == 0


def test_target_timestamps_are_timezone_aware():
    target = make_target()

    assert target.created_at.tzinfo is not None


def test_new_snapshot_has_no_job_and_is_not_imported():
    snapshot = PageSnapshot(target_id=1, content_hash="a" * 64, content="...", http_status=200)

    assert snapshot.llm_job_id is None
    assert snapshot.imported_at is None


def test_snapshot_points_to_its_job_and_survives_job_deletion():
    # Producers point to jobs, never the reverse (see ARCHITECTURE.md).
    (foreign_key,) = PageSnapshot.__table__.c.llm_job_id.foreign_keys  # type: ignore[attr-defined]

    assert foreign_key.target_fullname == "llm_job.id"
    assert foreign_key.ondelete == "SET NULL"
