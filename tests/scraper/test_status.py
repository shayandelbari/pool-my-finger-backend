from datetime import UTC, datetime

from app.scraper.status import build_health

CHECKED = datetime(2026, 11, 9, 12, tzinfo=UTC)


def health(**overrides):
    facts = {
        "seed_ids": {"a", "b"},
        "seed_error": None,
        "active_ids": {"a", "b"},
        "inactive_count": 1,
        "due_now": 2,
        "last_checked_at": CHECKED,
    }
    return build_health(**(facts | overrides))


def test_ok_when_active_targets_match_the_seeds():
    report = health()

    assert report.status == "ok"
    assert report.in_sync is True
    assert (report.seeds, report.active_targets, report.inactive_targets) == (2, 2, 1)
    assert report.problems == []


def test_degraded_when_a_seed_has_no_active_target():
    report = health(active_ids={"a"})

    assert report.status == "degraded"
    assert report.in_sync is False
    assert "1 seeded pools have no active target" in report.problems[0]


def test_degraded_when_an_active_target_is_not_seeded():
    report = health(active_ids={"a", "b", "extra"})

    assert report.status == "degraded"
    assert "aren't in the seed list" in report.problems[0]


def test_degraded_before_the_first_discovery():
    report = health(active_ids=set(), inactive_count=0, due_now=0, last_checked_at=None)

    assert report.status == "degraded"
    assert report.active_targets == 0
    assert report.last_checked_at is None


def test_degraded_when_the_seed_file_is_broken():
    report = health(seed_ids=None, seed_error="ValidationError", active_ids={"a"})

    assert report.status == "degraded"
    assert report.seeds == 0
    assert report.problems[0] == "seed list can't be read: ValidationError"


def test_problems_tell_you_what_to_run():
    assert "app.scraper discover" in health(active_ids={"a"}).problems[0]


def test_degraded_when_the_database_cannot_be_read():
    report = health(active_ids=set(), database_error="OperationalError")

    assert report.status == "degraded"
    assert report.in_sync is False
    assert report.problems == ["database can't be read: OperationalError"]
