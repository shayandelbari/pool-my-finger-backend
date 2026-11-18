import gzip
from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import Session, select

from app.models.llm import JobStatus, LlmJob
from app.models.scraper import PageSnapshot
from app.scraper import checking
from app.scraper.checking import check_due
from app.scraper.http import FetchError, RobotsDisallowed
from app.scraper.parsing import ParsedPool
from tests.scraper.fakes import FakeSite, add_target, page

SLUG = "piscine-pere-marquette"
NOW = datetime(2026, 11, 16, 15, 0, tzinfo=UTC)


def run(session: Session, site: FakeSite, when: datetime = NOW, **options: object):
    return check_due(session, site, now=lambda: when, **options)  # type: ignore[arg-type]


def snapshots(session: Session) -> list[PageSnapshot]:
    return list(session.exec(select(PageSnapshot).order_by(PageSnapshot.id)).all())  # type: ignore[arg-type]


def test_first_check_stores_the_page_and_what_was_parsed(session: Session):
    site = FakeSite()
    target = add_target(session, SLUG)
    site.serve(target)

    report = run(session, site)

    assert report.summary() == {"new_version": 1, "unchanged": 0, "gone": 0, "failed": 0}
    (snapshot,) = snapshots(session)
    parsed = ParsedPool.model_validate(snapshot.parsed)
    assert parsed.name == "Piscine Père-Marquette"
    assert gzip.decompress(snapshot.raw_html).decode("utf-8") == page(SLUG)
    assert snapshot.content_hash == parsed.content_hash
    assert "[description]" in snapshot.content
    assert (target.last_checked_at, target.last_changed_at) == (NOW, NOW)
    assert target.last_content_hash == snapshot.content_hash
    assert target.next_check_at == NOW + timedelta(hours=6)
    assert target.etag is not None


def test_unchanged_page_answers_304_and_adds_nothing(session: Session):
    site = FakeSite()
    target = add_target(session, SLUG)
    site.serve(target)
    run(session, site)
    later = NOW + timedelta(days=1)

    report = run(session, site, when=later)

    assert report.summary()["unchanged"] == 1
    assert site.requests[-1][1] == target.etag  # the validator was sent
    (snapshot,) = snapshots(session)
    assert snapshot.last_seen_at == later
    assert (target.last_checked_at, target.last_changed_at) == (later, NOW)


def test_page_that_only_changed_its_opened_today_line_is_unchanged(session: Session):
    site = FakeSite()
    target = add_target(session, SLUG)
    site.serve(target)
    run(session, site)
    site.serve(target, page(SLUG).replace("Opened today", "Closed today"))

    report = run(session, site, when=NOW + timedelta(days=1))

    assert report.summary()["unchanged"] == 1
    assert len(snapshots(session)) == 1


def test_changed_page_gets_a_new_snapshot_and_going_back_reuses_the_old_one(session: Session):
    site = FakeSite()
    target = add_target(session, SLUG)
    site.serve(target)
    run(session, site)
    uncancelled = (
        page(SLUG).replace("&nbsp;-&nbsp;Cancelled", "").replace("text-danger-reversed", "")
    )
    site.serve(target, uncancelled)

    changed = run(session, site, when=NOW + timedelta(days=1))
    assert changed.summary()["new_version"] == 1
    first, second = snapshots(session)
    assert first.data_hash != second.data_hash and first.notes_hash == second.notes_hash

    site.serve(target)  # the cancellation is back
    reverted = run(session, site, when=NOW + timedelta(days=2))
    assert reverted.summary()["new_version"] == 1
    assert len(snapshots(session)) == 2
    assert target.last_content_hash == first.content_hash


def test_gone_page_deactivates_the_target(session: Session):
    site = FakeSite()
    target = add_target(session, SLUG)
    site.serve(target, 404)

    report = run(session, site)

    assert report.summary()["gone"] == 1
    assert target.is_active is False
    assert target.last_error == "HTTP 404: the page is gone"


@pytest.mark.parametrize(
    ("content", "error"),
    [
        (FetchError("ReadTimeout after 3 attempts"), "ReadTimeout after 3 attempts"),
        (301, "unexpected HTTP 301"),
        ("<html><body>Maintenance</body></html>", "not a pool page: no schema.org"),
    ],
)
def test_failed_check_is_recorded_and_retried_later(session: Session, content, error: str):
    site = FakeSite()
    target = add_target(session, SLUG)
    site.serve(target, content)

    report = run(session, site)

    assert report.summary()["failed"] == 1
    assert target.is_active is True
    assert target.consecutive_failures == 1
    assert target.last_error.startswith(error)
    assert target.next_check_at == NOW + timedelta(hours=6)
    assert snapshots(session) == []


def test_parser_crash_on_one_page_does_not_stop_the_run(session: Session, monkeypatch):
    site = FakeSite()
    broken = add_target(session, SLUG)
    fine = add_target(session, "piscine-pierre-lorange")
    site.serve(broken)
    site.serve(fine)
    real_parser = checking.parse_pool_page

    def crash_on_one(html: str, source_id: str, url: str):
        if source_id == SLUG:
            raise KeyError("boom")
        return real_parser(html, source_id, url)

    monkeypatch.setattr(checking, "parse_pool_page", crash_on_one)

    report = run(session, site)

    assert report.summary() == {"new_version": 1, "unchanged": 0, "gone": 0, "failed": 1}
    assert broken.last_error == "parser crashed: KeyError: 'boom'"
    assert fine.last_error is None


def test_success_clears_an_earlier_failure(session: Session):
    site = FakeSite()
    target = add_target(session, SLUG)
    site.serve(target, FetchError("HTTP 502 after 3 attempts"))
    run(session, site)
    site.serve(target)

    run(session, site, when=NOW + timedelta(hours=7))

    assert (target.consecutive_failures, target.last_error) == (0, None)


def test_robots_refusal_stops_the_whole_run(session: Session):
    site = FakeSite()
    first = add_target(session, SLUG)
    second = add_target(session, "piscine-pierre-lorange")
    site.serve(first, RobotsDisallowed("robots.txt disallows it"))
    site.serve(second)

    report = run(session, site)

    assert report.stopped == "robots.txt disallows it"
    assert report.outcomes == []
    assert len(site.requests) == 1  # the second page was never requested
    assert first.consecutive_failures == 0  # not the page's fault


def test_only_due_active_targets_are_checked(session: Session):
    site = FakeSite()
    due = add_target(session, SLUG)
    not_yet = add_target(session, "piscine-pierre-lorange")
    not_yet.next_check_at = NOW + timedelta(hours=1)
    inactive = add_target(session, "natatorium-de-verdun")
    inactive.is_active = False
    for target in (due, not_yet, inactive):
        site.serve(target)

    report = run(session, site)

    assert [outcome.source_id for outcome in report.outcomes] == [SLUG]


def test_limit_and_time_budget_leave_the_rest_due(session: Session):
    site = FakeSite()
    for slug in (SLUG, "piscine-pierre-lorange", "natatorium-de-verdun"):
        site.serve(add_target(session, slug))

    limited = run(session, site, limit=1)
    assert len(limited.outcomes) == 1

    ticks = iter([0.0, 10.0, 70.0, 80.0])  # start, then one reading before each page
    timed = run(session, site, time_budget=60, clock=lambda: next(ticks))
    assert len(timed.outcomes) == 1 and timed.out_of_time


def test_after_each_is_called_per_page(session: Session):
    site = FakeSite()
    for slug in (SLUG, "piscine-pierre-lorange"):
        site.serve(add_target(session, slug))
    seen = []

    run(session, site, after_each=seen.append)

    assert [outcome.result for outcome in seen] == ["new_version", "new_version"]


def test_parser_upgrade_forces_a_full_fetch_once(session: Session, monkeypatch):
    site = FakeSite()
    target = add_target(session, SLUG)
    site.serve(target)
    run(session, site)
    monkeypatch.setattr(checking, "PARSER_VERSION", checking.PARSER_VERSION + 1)

    run(session, site, when=NOW + timedelta(days=1))

    assert site.requests[-1][1] is None  # no validator: we want the body, to parse it again
    (snapshot,) = snapshots(session)
    assert snapshot.parser_version == checking.PARSER_VERSION


def test_checking_a_page_queues_one_job_with_its_free_text(session: Session):
    site = FakeSite()
    site.serve(add_target(session, SLUG))

    run(session, site)

    (job,) = list(session.exec(select(LlmJob)).all())
    assert (job.kind, job.budget, job.status) == ("extract_pool_notes", "scraper", JobStatus.QUEUED)
    assert job.input["pool_name"] == "Piscine Père-Marquette"
    assert job.input["today"] == "2026-11-16"
    assert "undergoing renovations" in job.input["text"]
    assert session.exec(select(PageSnapshot)).one().llm_job_id == job.id


def test_page_with_an_alert_is_read_first(session: Session):
    site = FakeSite()
    site.serve(add_target(session, "parc-hartenstein-outdoor-swimming-pool"))

    run(session, site)

    assert list(session.exec(select(LlmJob)).all())[0].priority == 10
