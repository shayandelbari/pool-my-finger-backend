from datetime import date
from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel


class CFloBase(SQLModel):
    profile_id: UUID = Field(
        foreign_key="profile.id", sa_type=sa.Uuid(as_uuid=True), ondelete="CASCADE", index=True
    )
    # The first day of the week the score is for.
    week_start: date
    score: int


class CFlo(CFloBase, table=True):
    """A swimmer's C.Flo score for one week (Home). A profile has none or many.

    The app never calculates C.Flo; where it is calculated is not decided yet.
    """

    __tablename__ = "cflo"
    __table_args__ = (sa.UniqueConstraint("profile_id", "week_start", name="uq_cflo_profile_week"),)

    id: int | None = Field(default=None, primary_key=True, sa_type=sa.BigInteger)


class CFloPublic(CFloBase):
    id: int
