"""a planned swim can cover more than one session

scheduled_swim keeps the swim the user sees. scheduled_swim_part lists the
sessions it covers, one row per slot. scheduled_swim_series_part does the same
for a weekly repeat. Every existing swim and series becomes one part, so no
session is dropped. Reasoning: docs/model-changes.md.

Revision ID: c0a1user0018
Revises: c0a1user0017
Create Date: 2026-11-30 19:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c0a1user0018"
down_revision: str | Sequence[str] | None = "c0a1user0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_scheduled_swim_identity", "scheduled_swim", ["id", "profile_id", "on_date"]
    )
    op.create_table(
        "scheduled_swim_part",
        sa.Column("scheduled_swim_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("slot_id", sa.BigInteger(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.Column("on_date", sa.Date(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint("position >= 1", name="ck_scheduled_swim_part_position"),
        sa.ForeignKeyConstraint(["slot_id"], ["swim_slot.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["group_id"], ["swim_group.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["scheduled_swim_id", "profile_id", "on_date"],
            ["scheduled_swim.id", "scheduled_swim.profile_id", "scheduled_swim.on_date"],
            name="fk_scheduled_swim_part_swim",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("scheduled_swim_id", "position"),
        sa.UniqueConstraint(
            "profile_id", "slot_id", "on_date", name="uq_scheduled_swim_part_profile_slot_date"
        ),
    )
    op.create_index(
        op.f("ix_scheduled_swim_part_slot_id"), "scheduled_swim_part", ["slot_id"], unique=False
    )
    op.create_index(
        op.f("ix_scheduled_swim_part_group_id"), "scheduled_swim_part", ["group_id"], unique=False
    )
    op.execute(
        """
        INSERT INTO scheduled_swim_part
            (scheduled_swim_id, position, slot_id, profile_id, on_date, group_id)
        SELECT id, 1, slot_id, profile_id, on_date, group_id FROM scheduled_swim
        """
    )
    op.drop_constraint("uq_scheduled_swim_profile_slot_date", "scheduled_swim", type_="unique")
    op.drop_constraint("scheduled_swim_slot_id_fkey", "scheduled_swim", type_="foreignkey")
    op.drop_constraint("scheduled_swim_group_id_fkey", "scheduled_swim", type_="foreignkey")
    op.drop_index(op.f("ix_scheduled_swim_slot_id"), table_name="scheduled_swim")
    op.drop_index(op.f("ix_scheduled_swim_group_id"), table_name="scheduled_swim")
    op.drop_column("scheduled_swim", "slot_id")
    op.drop_column("scheduled_swim", "group_id")
    op.execute("ALTER TABLE scheduled_swim_part ENABLE ROW LEVEL SECURITY")

    op.create_table(
        "scheduled_swim_series_part",
        sa.Column("series_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("slot_id", sa.BigInteger(), nullable=False),
        sa.Column("profile_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("position >= 1", name="ck_scheduled_swim_series_part_position"),
        sa.ForeignKeyConstraint(["slot_id"], ["swim_slot.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["profile_id", "series_id"],
            ["scheduled_swim_series.profile_id", "scheduled_swim_series.id"],
            name="fk_scheduled_swim_series_part_series",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("series_id", "position"),
        sa.UniqueConstraint("series_id", "slot_id", name="uq_scheduled_swim_series_part_slot"),
    )
    op.create_index(
        op.f("ix_scheduled_swim_series_part_slot_id"),
        "scheduled_swim_series_part",
        ["slot_id"],
        unique=False,
    )
    op.execute(
        """
        INSERT INTO scheduled_swim_series_part (series_id, position, slot_id, profile_id)
        SELECT id, 1, slot_id, profile_id FROM scheduled_swim_series
        """
    )
    op.drop_constraint(
        "scheduled_swim_series_slot_id_fkey", "scheduled_swim_series", type_="foreignkey"
    )
    op.drop_index(op.f("ix_scheduled_swim_series_slot_id"), table_name="scheduled_swim_series")
    op.drop_column("scheduled_swim_series", "slot_id")
    op.execute("ALTER TABLE scheduled_swim_series_part ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    bind = op.get_bind()
    extra = bind.execute(
        sa.text(
            "SELECT count(*) FROM scheduled_swim_part WHERE position > 1"
            " UNION ALL SELECT count(*) FROM scheduled_swim_series_part WHERE position > 1"
        )
    ).scalars()
    if any(count for count in extra):
        raise RuntimeError("a swim covers more than one session; downgrade would drop one")

    op.add_column("scheduled_swim_series", sa.Column("slot_id", sa.BigInteger(), nullable=True))
    op.execute(
        """
        UPDATE scheduled_swim_series AS series
        SET slot_id = part.slot_id
        FROM scheduled_swim_series_part AS part
        WHERE part.series_id = series.id AND part.position = 1
        """
    )
    op.alter_column("scheduled_swim_series", "slot_id", nullable=False)
    op.create_foreign_key(
        "scheduled_swim_series_slot_id_fkey",
        "scheduled_swim_series",
        "swim_slot",
        ["slot_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        op.f("ix_scheduled_swim_series_slot_id"),
        "scheduled_swim_series",
        ["slot_id"],
        unique=False,
    )
    op.drop_index(
        op.f("ix_scheduled_swim_series_part_slot_id"), table_name="scheduled_swim_series_part"
    )
    op.drop_table("scheduled_swim_series_part")

    op.add_column("scheduled_swim", sa.Column("slot_id", sa.BigInteger(), nullable=True))
    op.add_column("scheduled_swim", sa.Column("group_id", sa.Uuid(), nullable=True))
    op.execute(
        """
        UPDATE scheduled_swim AS swim
        SET slot_id = part.slot_id, group_id = part.group_id
        FROM scheduled_swim_part AS part
        WHERE part.scheduled_swim_id = swim.id AND part.position = 1
        """
    )
    op.alter_column("scheduled_swim", "slot_id", nullable=False)
    op.create_foreign_key(
        "scheduled_swim_slot_id_fkey",
        "scheduled_swim",
        "swim_slot",
        ["slot_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "scheduled_swim_group_id_fkey",
        "scheduled_swim",
        "swim_group",
        ["group_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_unique_constraint(
        "uq_scheduled_swim_profile_slot_date",
        "scheduled_swim",
        ["profile_id", "slot_id", "on_date"],
    )
    op.create_index(op.f("ix_scheduled_swim_slot_id"), "scheduled_swim", ["slot_id"], unique=False)
    op.create_index(
        op.f("ix_scheduled_swim_group_id"), "scheduled_swim", ["group_id"], unique=False
    )
    op.drop_index(op.f("ix_scheduled_swim_part_group_id"), table_name="scheduled_swim_part")
    op.drop_index(op.f("ix_scheduled_swim_part_slot_id"), table_name="scheduled_swim_part")
    op.drop_table("scheduled_swim_part")
    op.drop_constraint("uq_scheduled_swim_identity", "scheduled_swim", type_="unique")
