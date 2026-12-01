from datetime import date
from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel


class CFloBase(SQLModel):
    profile_id: UUID = Field(
        foreign_key="profile.id", sa_type=sa.Uuid(as_uuid=True), ondelete="CASCADE", index=True
    )
    # The Monday the row is for.
    week_start: date
    # Null until the score is calculated. Who calculates it is still open.
    score: int | None = None
    # The goal in effect that week. Goal rows are not deleted, so this stays. NO ACTION
    # (the default), not RESTRICT, so deleting a profile can cascade to goals and C.Flo.
    goal_id: UUID | None = Field(default=None, foreign_key="goal.id", sa_type=sa.Uuid(as_uuid=True))
    # Progress in that goal's unit. Null under no_goal or when the week has no goal.
    value_achieved: int | None = None


class CFlo(CFloBase, table=True):
    """One week of C.Flo for a profile: the score, the goal in effect, and progress.

    The app never calculates the score. value_achieved is recomputed when a swim in
    the week changes. A missing row is neither met nor missed.
    """

    __tablename__ = "cflo"
    __table_args__ = (sa.UniqueConstraint("profile_id", "week_start", name="uq_cflo_profile_week"),)

    id: UUID = Field(primary_key=True, sa_type=sa.Uuid(as_uuid=True))


class CFloPublic(CFloBase):
    id: UUID
