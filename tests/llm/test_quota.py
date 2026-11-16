from datetime import UTC, date, datetime, timedelta

from sqlmodel import Session

from app.llm import quota
from app.models.llm import LlmQuotaUsage

# 15:00 UTC on November 16 is 07:00 in Los Angeles (PST, UTC-8).
NOW = datetime(2026, 11, 16, 15, 0, tzinfo=UTC)


def test_the_quota_day_is_the_date_in_pacific_time():
    assert quota.quota_day(NOW) == date(2026, 11, 16)
    assert quota.quota_day(datetime(2026, 11, 16, 5, 0, tzinfo=UTC)) == date(2026, 11, 15)


def test_next_reset_is_the_next_pacific_midnight():
    assert quota.next_reset(NOW) == datetime(2026, 11, 17, 8, 0, tzinfo=UTC)
    # In summer Los Angeles is UTC-7.
    july = datetime(2026, 7, 1, 12, 0, tzinfo=UTC)
    assert quota.next_reset(july) == datetime(2026, 7, 2, 7, 0, tzinfo=UTC)


def test_reserve_counts_up_to_the_limit_and_then_refuses(session: Session):
    assert quota.reserve(session, "scraper", "m", 2, NOW) is True
    assert quota.reserve(session, "scraper", "m", 2, NOW) is True
    assert quota.reserve(session, "scraper", "m", 2, NOW) is False

    (usage,) = quota.usage_today(session, NOW)
    assert (usage.budget, usage.model, usage.day, usage.requests) == (
        "scraper",
        "m",
        date(2026, 11, 16),
        2,
    )


def test_budgets_models_and_days_are_counted_separately(session: Session):
    assert quota.reserve(session, "scraper", "m", 1, NOW)
    assert quota.reserve(session, "plans", "m", 1, NOW)
    assert quota.reserve(session, "scraper", "other", 1, NOW)
    assert not quota.reserve(session, "scraper", "m", 1, NOW)
    assert quota.reserve(session, "scraper", "m", 1, NOW + timedelta(days=1))  # a new day


def test_model_with_no_limit_configured_is_never_used(session: Session):
    assert quota.reserve(session, "scraper", "unlisted", 0, NOW) is False


def test_blocked_model_refuses_until_the_block_ends(session: Session):
    quota.block(session, "scraper", "m", NOW + timedelta(minutes=1), NOW)

    assert quota.reserve(session, "scraper", "m", 10, NOW) is False
    assert quota.reserve(session, "scraper", "m", 10, NOW + timedelta(minutes=2)) is True


def test_tokens_are_added_up(session: Session):
    quota.record_tokens(session, "scraper", "m", NOW, input_tokens=100, output_tokens=20)
    quota.record_tokens(session, "scraper", "m", NOW, input_tokens=50, output_tokens=5)

    usage = session.get(LlmQuotaUsage, ("scraper", "m", date(2026, 11, 16)))
    assert (usage.input_tokens, usage.output_tokens) == (150, 25)


def test_available_again_is_the_earliest_any_model_frees_up(session: Session):
    limits = {"lite": 1, "flash": 1}
    reset = quota.next_reset(NOW)
    quota.reserve(session, "scraper", "lite", 1, NOW)  # used up for today
    assert quota.available_again(session, "scraper", ["lite"], limits, NOW) == reset

    quota.block(session, "scraper", "flash", NOW + timedelta(seconds=40), NOW)
    assert quota.available_again(session, "scraper", ["lite", "flash"], limits, NOW) == (
        NOW + timedelta(seconds=40)
    )
