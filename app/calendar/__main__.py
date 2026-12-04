"""Command line for Google Calendar runs: `uv run python -m app.calendar --help`.

The scheduled scraper workflow runs both after each import. Without the Google settings
(client id, client secret, token key) every command does nothing and exits 0.
"""

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.calendar")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("retry", help="try the queued Google writes that are due again")
    commands.add_parser("sync", help="read deleted or moved events for every connection")
    args = parser.parse_args(argv)

    from sqlmodel import Session

    from app.calendar.google import GoogleCalendar
    from app.calendar.service import configured, retry_outbox, sync_all
    from app.core.config import get_settings
    from app.core.db import get_engine
    from app.models._columns import utc_now

    settings = get_settings()
    if not configured(settings):
        print("calendar: not configured, nothing to do")
        return 0
    key = settings.calendar_token_key.get_secret_value()
    port = GoogleCalendar(settings)
    with Session(get_engine()) as session:
        if args.command == "retry":
            report = retry_outbox(session, port=port, key=key, now=utc_now())
        else:
            report = sync_all(session, port=port, key=key, now=utc_now())
        session.commit()
    print(", ".join(f"{name}: {count}" for name, count in report.summary().items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
