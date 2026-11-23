from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel


class SwimSetBase(SQLModel):
    session_id: UUID = Field(
        foreign_key="swim_session.id",
        sa_type=sa.Uuid(as_uuid=True),
        ondelete="CASCADE",
        index=True,
    )
    # Place in the session's workout. Exercises outside a set share the same numbering.
    position: int = Field(sa_type=sa.SmallInteger)
    rounds: int = Field(default=1, sa_type=sa.SmallInteger)


class SwimSet(SwimSetBase, table=True):
    """A block of exercises and rests played in order, `rounds` times.

    Its items are `swim_exercise` rows with this `set_id` and `swim_set_rest` rows,
    ordered by their `position` (one numbering shared by both). A set needs at least one
    exercise (checked by the API).
    """

    __tablename__ = "swim_set"
    __table_args__ = (
        sa.UniqueConstraint("session_id", "position", name="uq_swim_set_position"),
        sa.CheckConstraint("rounds BETWEEN 1 AND 50", name="ck_swim_set_rounds"),
    )

    id: int | None = Field(default=None, primary_key=True, sa_type=sa.BigInteger)


class SwimSetPublic(SwimSetBase):
    id: int
