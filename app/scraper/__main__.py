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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.scraper")
    commands = parser.add_subparsers(dest="command", required=True)

    build = commands.add_parser(
        "build-seeds", help="rebuild the seed list from saved listing pages"
    )
    build.add_argument("pages", nargs="+", type=Path, help="listing pages saved in a browser")
    build.add_argument("--output", type=Path, default=SEED_FILE)

    commands.add_parser("discover", help="make the scrape targets match the seed list")

    args = parser.parse_args(argv)
    if args.command == "build-seeds":
        return build_seeds(args.pages, args.output)
    return discover()


if __name__ == "__main__":
    sys.exit(main())
