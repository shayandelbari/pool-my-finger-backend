"""Stop a migration that would throw away rows while replacing a key."""

import sqlalchemy as sa
from alembic import op


def refuse_if_rows(table: str) -> None:
    """Raise if `table` has any rows.

    The user tables this batch rewrites have never been written by the API. Replacing
    a primary key, or dropping the table, would discard those rows, so a surprise row
    stops the upgrade instead. The name is a table in this migration, not user input.
    """
    count = op.get_bind().execute(sa.text(f"SELECT count(*) FROM {table}")).scalar_one()
    if count:
        raise RuntimeError(
            f"{table} has {count} rows. This migration replaces its key and only runs "
            "when the table is empty."
        )
