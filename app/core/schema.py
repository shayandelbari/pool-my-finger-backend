"""Is the database at the migrations this code expects?

The scheduled workflows run `master`'s code, but the production database is only
migrated when Fly deploys (`release_command` in fly.toml). Between a merge and its
deploy, or after a failed deploy, the code expects columns the database doesn't have
yet. Each scheduled workflow runs `uv run python -m app.core.schema` first and skips
the rest of the run while the two disagree, instead of failing halfway through an
import.
"""

import os
import sys
from dataclasses import dataclass
from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine

ALEMBIC_INI = Path(__file__).parents[2] / "alembic.ini"


def _scripts() -> ScriptDirectory:
    return ScriptDirectory.from_config(Config(str(ALEMBIC_INI)))


@dataclass(frozen=True)
class SchemaState:
    database: frozenset[str]  # revisions in alembic_version (empty: never migrated)
    code: frozenset[str]  # heads of migrations/versions
    unknown: frozenset[str]  # database revisions this code has no migration for

    @property
    def current(self) -> bool:
        return self.database == self.code

    def describe(self) -> str:
        database = ", ".join(sorted(self.database)) or "no revision"
        code = ", ".join(sorted(self.code))
        if self.current:
            return f"The database is at {database}, as this code expects."
        if self.unknown:
            return (
                f"The database is at {database}, which this code has no migration for "
                f"(it expects {code}). A newer version was deployed than the one running."
            )
        return (
            f"The database is at {database}, but this code expects {code}. "
            "It is migrated when Fly deploys (alembic upgrade head)."
        )


def schema_state(engine: Engine) -> SchemaState:
    scripts = _scripts()
    with engine.connect() as connection:
        database = frozenset(MigrationContext.configure(connection).get_current_heads())
    known = {script.revision for script in scripts.walk_revisions()}
    return SchemaState(
        database=database,
        code=frozenset(scripts.get_heads()),
        unknown=frozenset(database - known),
    )


def report(state: SchemaState, env: dict[str, str] | os._Environ[str] = os.environ) -> None:
    """Print the result, and hand it to GitHub Actions when running there.

    `current=true|false` goes to the step's outputs, so later steps can run only when
    it's true; a mismatch also becomes a warning on the run and a line in its summary.
    """
    message = state.describe()
    print(message)
    if output := env.get("GITHUB_OUTPUT"):
        with open(output, "a", encoding="utf-8") as file:
            file.write(f"current={'true' if state.current else 'false'}\n")
    if not state.current:
        if env.get("GITHUB_ACTIONS") == "true":
            print(f"::warning title=Run skipped::{message}")
        if summary := env.get("GITHUB_STEP_SUMMARY"):
            with open(summary, "a", encoding="utf-8") as file:
                file.write(f"**Run skipped.** {message}\n")


def main() -> int:
    from app.core.db import get_engine

    report(schema_state(get_engine()))
    return 0  # a mismatch skips the run; it isn't a failure of this step


if __name__ == "__main__":
    sys.exit(main())
