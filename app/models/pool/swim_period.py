from datetime import date

import sqlalchemy as sa
from sqlmodel import Field, SQLModel


class SwimPeriodBase(SQLModel):
    pool_id: int = Field(
        foreign_key="pool.id", sa_type=sa.BigInteger, ondelete="CASCADE", index=True
    )
    # Free text from the page, such as "lengths" or "free swim". Not its own table.
    activity: str = Field(sa_type=sa.Text)
    label: str = Field(sa_type=sa.Text)
    valid_from: date
    valid_until: date | None = None


class SwimPeriod(SwimPeriodBase, table=True):
    """One timetable for a pool, and the dates it covers."""

    __tablename__ = "swim_period"

    id: int | None = Field(default=None, primary_key=True, sa_type=sa.BigInteger)
    # Integer, not bigint: page_snapshot.id is an integer.
    source_snapshot_id: int = Field(
        foreign_key="page_snapshot.id", sa_type=sa.Integer, ondelete="RESTRICT", index=True
    )


class SwimPeriodPublic(SwimPeriodBase):
    id: int


class SwimPeriodImport(SwimPeriodBase):
    """What the scraper writes for one timetable period."""

    source_snapshot_id: int
