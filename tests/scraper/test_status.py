from datetime import UTC, datetime

from app.scraper.status import ScraperHealth, TargetFacts, build_health

CHECKED = datetime(2026, 11, 9, 12, tzinfo=UTC)


def health(seed_ids: set[str] | None = None, **facts: object) -> ScraperHealth:
    defaults = {
        "active_ids": frozenset({"a", "b"}),
        "inactive_count": 1,
        "last_checked_at": CHECKED,
    }
    return build_health(
        seed_ids={"a", "b"} if seed_ids is None else seed_ids,
        facts=TargetFacts(**(defaults | facts)),  # type: ignore[arg-type]
    )


def test_ok_when_active_targets_match_the_seeds_and_all_is_fresh():
    report = health()

    assert report.status == "ok"
    assert report.in_sync is True
    assert (report.seeds, report.active_targets, report.inactive_targets) == (2, 2, 1)
    assert report.problems == []


def test_degraded_when_a_seed_has_no_active_target():
    report = health(active_ids=frozenset({"a"}))

    assert report.status == "degraded"
    assert report.in_sync is False
    assert "1 seeded pools have no active target" in report.problems[0]
    assert "app.scraper discover" in report.problems[0]  # says what to run


def test_degraded_when_an_active_target_is_not_seeded():
    report = health(active_ids=frozenset({"a", "b", "extra"}))

    assert report.status == "degraded"
    assert "aren't in the seed list" in report.problems[0]


def test_degraded_before_the_first_discovery():
    report = health(active_ids=frozenset(), inactive_count=0, last_checked_at=None)

    assert report.status == "degraded"
    assert report.active_targets == 0


def test_degraded_when_the_seed_file_is_broken():
    report = build_health(seed_ids=None, seed_error="ValidationError", facts=TargetFacts())

    assert report.status == "degraded"
    assert report.seeds == 0
    assert report.problems[0] == "seed list can't be read: ValidationError"


def test_degraded_when_the_database_cannot_be_read():
    report = build_health(seed_ids={"a"}, facts=None, database_error="OperationalError")

    assert report.status == "degraded"
    assert report.in_sync is False
    assert report.problems == ["database can't be read: OperationalError"]


def test_each_freshness_problem_is_reported():
    report = health(never_checked=3, overdue=2, failing=1, held_imports=4)

    assert report.status == "degraded"
    assert report.in_sync is True  # the targets are right; the data isn't fresh
    assert [problem.split(":")[0] for problem in report.problems] == [
        "3 pages have never been checked",
        "2 pages are more than 3 hours past their check time",
        "1 pages keep failing",
        "4 page versions were held back from import",
    ]
