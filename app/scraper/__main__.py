"""Command line for the scraper: `uv run python -m app.scraper --help`."""

import argparse
import sys
from pathlib import Path

from app.scraper.seeds import SEED_FILE, build_seed_file, write_seed_file


def build_seeds(pages: list[Path], output: Path) -> int:
    seed_file = build_seed_file([page.read_text(encoding="utf-8") for page in pages])
    write_seed_file(seed_file, output)
    print(f"wrote {len(seed_file.pools)} pools to {output}")
    return 0


def discover() -> int:
    # Imported here so `build-seeds` works without database settings.
    from sqlmodel import Session

    from app.core.db import get_engine
    from app.scraper.service import run_discover

    with Session(get_engine()) as session:
        plan = run_discover(session)
        session.commit()
    print(", ".join(f"{name}: {count}" for name, count in plan.summary().items()))
    return 0


def check(limit: int | None, minutes: float | None) -> int:
    from sqlmodel import Session

    from app.core.config import get_settings
    from app.core.db import get_engine
    from app.scraper.http import PoliteClient
    from app.scraper.service import run_check

    settings = get_settings()
    with (
        Session(get_engine()) as session,
        PoliteClient(
            user_agent=settings.scraper_user_agent,
            min_interval=settings.scraper_min_interval_seconds,
            timeout=settings.scraper_timeout_seconds,
        ) as client,
    ):

        def save(outcome: object) -> None:
            session.commit()  # after every page, so a crash loses one page at most
            print(outcome)

        report = run_check(
            session,
            client,
            limit=limit,
            time_budget=minutes * 60 if minutes else None,
            after_each=save,
        )
        session.commit()
    print(", ".join(f"{name}: {count}" for name, count in report.summary().items()))
    if report.out_of_time:
        print("stopped: out of time, the rest stay due for the next run")
    if report.stopped:
        print(f"STOPPED EARLY: {report.stopped}", file=sys.stderr)
        return 2  # non-zero, so a scheduled run shows up as failed
    return 0


def import_(force: list[str]) -> int:
    from sqlmodel import Session

    from app.core.db import get_engine
    from app.scraper.service import run_import

    with Session(get_engine()) as session:
        report = run_import(session, force=force)
        session.commit()
    _tell_calendars(report.changed_pool_ids)
    for outcome in report.outcomes:
        if outcome.result == "held":
            print(f"HELD {outcome.source_id}: {outcome.detail}")
    for dropped in report.notes_dropped:
        print(f"DROPPED {dropped}")
    print(", ".join(f"{name}: {count}" for name, count in report.summary().items()))
    return 0


def _tell_calendars(pool_ids: set[int]) -> None:
    """Rewrite the Google events of future swims at the pools this import changed.

    Runs after the import is committed: a calendar problem never undoes an import, and
    writes that fail wait in the calendar outbox for `python -m app.calendar retry`.
    """
    from sqlmodel import Session

    from app.calendar.google import GoogleCalendar
    from app.calendar.service import configured, refresh_pools
    from app.core.config import get_settings
    from app.core.db import get_engine
    from app.models._columns import utc_now

    settings = get_settings()
    if not pool_ids or not configured(settings):
        return
    key = settings.calendar_token_key.get_secret_value()
    with Session(get_engine()) as session:
        calendar = refresh_pools(
            session, pool_ids, port=GoogleCalendar(settings), key=key, now=utc_now()
        )
        session.commit()
    print("calendar: " + ", ".join(f"{k}: {v}" for k, v in calendar.summary().items()))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.scraper")
    commands = parser.add_subparsers(dest="command", required=True)

    build = commands.add_parser(
        "build-seeds", help="rebuild the seed list from saved listing pages"
    )
    build.add_argument("pages", nargs="+", type=Path, help="listing pages saved in a browser")
    build.add_argument("--output", type=Path, default=SEED_FILE)

    commands.add_parser("discover", help="make the scrape targets match the seed list")

    check_parser = commands.add_parser("check", help="fetch and parse every due page")
    check_parser.add_argument("--limit", type=int, help="check at most this many pages")
    check_parser.add_argument("--minutes", type=float, help="stop starting pages after this long")

    import_parser = commands.add_parser(
        "import", help="copy changed page versions into the pool and schedule tables"
    )
    import_parser.add_argument(
        "--force",
        nargs="+",
        default=[],
        metavar="SOURCE_ID",
        help="import these pools even though their timetable shrank a lot",
    )

    args = parser.parse_args(argv)
    if args.command == "import":
        return import_(args.force)
    if args.command == "build-seeds":
        return build_seeds(args.pages, args.output)
    if args.command == "check":
        return check(args.limit, args.minutes)
    return discover()


if __name__ == "__main__":
    sys.exit(main())
