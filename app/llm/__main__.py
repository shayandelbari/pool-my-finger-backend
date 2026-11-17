"""Command line for the LLM worker: `uv run python -m app.llm --help`."""

import argparse
import sys


def work(minutes: float | None, max_jobs: int | None) -> int:
    from sqlmodel import Session

    from app.core.db import get_engine
    from app.llm.service import run_batch

    with Session(get_engine()) as session:
        report = run_batch(
            session, time_budget=minutes * 60 if minutes else None, max_jobs=max_jobs
        )
    print(", ".join(f"{name}: {count}" for name, count in report.counts.items()))
    for budget, reason in report.paused_budgets.items():
        print(f"paused {budget}: {reason}")
    if report.out_of_time:
        print("stopped: out of time, the rest stay queued for the next run")
    return 0


def status() -> int:
    from sqlmodel import Session

    from app.core.db import get_engine
    from app.llm.service import llm_health

    with Session(get_engine()) as session:
        print(llm_health(session).model_dump_json(indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.llm")
    commands = parser.add_subparsers(dest="command", required=True)
    work_parser = commands.add_parser("work", help="run queued jobs until the queue is empty")
    work_parser.add_argument("--minutes", type=float, help="stop starting jobs after this long")
    work_parser.add_argument("--max-jobs", type=int, help="run at most this many jobs")
    commands.add_parser("status", help="print queue depth and today's quota use")
    args = parser.parse_args(argv)
    return work(args.minutes, args.max_jobs) if args.command == "work" else status()


if __name__ == "__main__":
    sys.exit(main())
