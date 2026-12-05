"""swim_slot.lanes, and fold the duplicate lane slots

Lane swimming becomes a field on the slot (`lanes`), as the contract decided on
2026-11-26, instead of a separate row with the `lane_swimming` audience. Two kinds of
duplicates are folded into the slot they repeat (same period, weekday and times):

- a lane slot the model read in the page's description (source = llm) that repeats a
  timetable slot: the timetable slot gets lanes = yes and the lane count;
- a timetable row under "For lane swimming" at the same time as another timetable row
  (one time listed under two headings): the other row gets lanes = yes, when the lane
  row adds nothing else (same cancelled state, no ages of its own or the same ones).
  Otherwise they're two sessions at one time and both stay.

The folded-away rows are marked removed, never deleted (catalog rows keep their ids). A
planned swim, series part or swim group pointing at one is moved to the slot it was
folded into, unless that would plan the same session twice. The remaining
`lane_swimming` rows (lane-only sessions) become audience `other` with lanes = yes, which
is how the API already showed them. `lane_swimming` stays allowed in ck_audience so an
older version still running during a deploy can write it; a later migration drops it.
Reasoning: docs/model-changes.md.

Revision ID: 7c1e4a9d2b60
Revises: c0a1user0019
Create Date: 2026-12-04 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7c1e4a9d2b60"
down_revision: str | Sequence[str] | None = "c0a1user0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "swim_slot",
        sa.Column("lanes", sa.String(length=20), server_default="unknown", nullable=False),
    )
    op.create_check_constraint("ck_lanes", "swim_slot", "lanes IN ('yes', 'no', 'unknown')")
    op.add_column(
        "swim_slot",
        sa.Column(
            "lanes_from_notes", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.execute("UPDATE swim_slot SET lanes = 'yes' WHERE audience = 'lane_swimming'")

    # old_id is folded into new_id. kind says where the lane information came from.
    op.execute(
        """
        CREATE TEMPORARY TABLE slot_fold (
            old_id bigint PRIMARY KEY, new_id bigint NOT NULL, kind text NOT NULL
        ) ON COMMIT DROP
        """
    )
    live = "s.removed_at IS NULL AND p.removed_at IS NULL"
    same_time = (
        "t.period_id = s.period_id AND t.weekday = s.weekday"
        " AND t.start_time = s.start_time AND t.end_time = s.end_time"
        " AND t.source = 'page' AND t.removed_at IS NULL AND t.id <> s.id"
    )
    # Model-read lane times that repeat a timetable slot. A timetable row that isn't
    # itself a lane-heading row is preferred.
    op.execute(
        f"""
        INSERT INTO slot_fold (old_id, new_id, kind)
        SELECT s.id, survivor.id, 'notes'
        FROM swim_slot s
        JOIN swim_period p ON p.id = s.period_id
        CROSS JOIN LATERAL (
            SELECT t.id FROM swim_slot t WHERE {same_time}
            ORDER BY (t.audience = 'lane_swimming'), t.id LIMIT 1
        ) survivor
        WHERE s.source = 'llm' AND {live}
        """
    )
    # Timetable rows under a lane heading at the same time as another timetable row,
    # when the lane row adds nothing else: the same cancelled state, and no ages of its
    # own or the same ones (the import's fold_lane_rows rule). Otherwise both stay.
    op.execute(
        f"""
        INSERT INTO slot_fold (old_id, new_id, kind)
        SELECT s.id, survivor.id, 'page'
        FROM swim_slot s
        JOIN swim_period p ON p.id = s.period_id
        CROSS JOIN LATERAL (
            SELECT t.id FROM swim_slot t
            WHERE {same_time} AND t.audience <> 'lane_swimming'
              AND t.is_cancelled = s.is_cancelled
              AND ((s.min_age IS NULL AND s.max_age IS NULL)
                   OR (s.min_age IS NOT DISTINCT FROM t.min_age
                       AND s.max_age IS NOT DISTINCT FROM t.max_age))
            ORDER BY t.id LIMIT 1
        ) survivor
        WHERE s.source = 'page' AND s.audience = 'lane_swimming' AND {live}
        """
    )
    # The slot folded into gets the lane information. Lanes read by the model stay the
    # notes import's to clear; lanes from a timetable heading are the page's.
    op.execute(
        """
        UPDATE swim_slot s
        SET lanes = 'yes',
            lanes_from_notes = (s.lanes <> 'yes' AND folded.only_notes),
            lane_count = COALESCE(s.lane_count, folded.lane_count),
            notice = COALESCE(s.notice, folded.notice)
        FROM (
            SELECT f.new_id,
                   bool_and(f.kind = 'notes') AS only_notes,
                   max(o.lane_count) AS lane_count,
                   max(o.notice) AS notice
            FROM slot_fold f JOIN swim_slot o ON o.id = f.old_id
            GROUP BY f.new_id
        ) folded
        WHERE s.id = folded.new_id
        """
    )
    # What points at a folded-away row follows it, unless that would make a second plan
    # of the same session (it then keeps pointing at the removed row, shown as removed).
    op.execute(
        """
        UPDATE scheduled_swim_part sp SET slot_id = f.new_id
        FROM slot_fold f
        WHERE sp.slot_id = f.old_id AND NOT EXISTS (
            SELECT 1 FROM scheduled_swim_part x
            WHERE x.profile_id = sp.profile_id AND x.slot_id = f.new_id
              AND x.on_date = sp.on_date
        )
        """
    )
    op.execute(
        """
        UPDATE scheduled_swim_series_part sp SET slot_id = f.new_id
        FROM slot_fold f
        WHERE sp.slot_id = f.old_id AND NOT EXISTS (
            SELECT 1 FROM scheduled_swim_series_part x
            WHERE x.series_id = sp.series_id AND x.slot_id = f.new_id
        )
        """
    )
    op.execute(
        "UPDATE swim_group g SET slot_id = f.new_id FROM slot_fold f WHERE g.slot_id = f.old_id"
    )
    op.execute("UPDATE swim_slot SET removed_at = now() WHERE id IN (SELECT old_id FROM slot_fold)")
    # Lane-only sessions: lanes = yes (set above), and an audience the API knows.
    op.execute("UPDATE swim_slot SET audience = 'other' WHERE audience = 'lane_swimming'")


def downgrade() -> None:
    # The older code reads lane swimming from the audience again. Folded rows stay
    # removed: the older import revives them on its next run (it matches them by key).
    op.execute(
        """
        UPDATE swim_slot SET audience = 'lane_swimming'
        WHERE audience = 'other' AND lanes = 'yes'
          AND (source = 'llm' OR audience_label ILIKE '%lane%')
        """
    )
    op.drop_column("swim_slot", "lanes_from_notes")
    op.execute("ALTER TABLE swim_slot DROP CONSTRAINT IF EXISTS ck_lanes")
    op.drop_column("swim_slot", "lanes")
