"""CHECKs on every enum column

Status and type columns are VARCHAR. Python validated them, the database did not, so a
script or a hand-written fix could store a value the API then fails to read. Each
column now has a CHECK named after its enum (`string_enum` in app/models/_columns.py).
The values are written out here, not imported, so this file keeps meaning what it says
when the enums change later. Reasoning: docs/model-changes.md.

Revision ID: c0a1user0017
Revises: c0a1user0016
Create Date: 2026-11-30 21:02:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "c0a1user0017"
down_revision: str | Sequence[str] | None = "c0a1user0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DAYS = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"]

# (check name, table, column, allowed values)
CHECKS = [
    ("ck_job_status", "llm_job", "status", ["queued", "running", "succeeded", "dead"]),
    ("ck_calendar_status", "calendar_connection", "status", ["active", "needs_reconnect"]),
    ("ck_calendar_action", "calendar_outbox", "action", ["upsert", "delete"]),
    ("ck_invite_status", "scheduled_swim_invite", "status", ["invited", "accepted", "declined"]),
    (
        "ck_calendar_state",
        "scheduled_swim",
        "calendar_state",
        ["none", "pending", "synced", "removed_by_user", "moved_by_user"],
    ),
    ("ck_buddy_status", "swim_buddy", "status", ["pending", "accepted", "declined", "blocked"]),
    ("ck_goal_type", "goal", "type", ["frequency", "distance_meters", "time_mins", "no_goal"]),
    ("ck_day_of_week", "swim_slot", "weekday", DAYS),
    (
        "ck_audience",
        "swim_slot",
        "audience",
        ["everyone", "adults", "families", "children", "lane_swimming", "seniors", "other"],
    ),
    ("ck_slot_source", "swim_slot", "source", ["page", "llm"]),
    ("ck_day_of_week", "opening_hours", "weekday", DAYS),
    (
        "ck_note_kind",
        "pool_note",
        "kind",
        ["closure", "partial_closure", "lanes", "access", "hours", "general"],
    ),
    ("ck_access", "pool", "access", ["free", "paid", "unknown"]),
    ("ck_closure_source", "pool", "closure_source", ["page_alert", "description"]),
]


def upgrade() -> None:
    for name, table, column, values in CHECKS:
        allowed = ", ".join(f"'{value}'" for value in values)
        # The shared database already had these CHECKs (identical definitions) before
        # this migration ran, so each is dropped if present and created again: the
        # result is the same on that database and on a fresh one.
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {name}")
        # A null passes, as it does for any CHECK: nullable columns stay nullable.
        op.create_check_constraint(name, table, f"{column} IN ({allowed})")


def downgrade() -> None:
    for name, table, _column, _values in reversed(CHECKS):
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {name}")
