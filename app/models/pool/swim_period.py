from datetime import date, datetime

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
    """One timetable for a pool, and the dates it covers.

    The import matches a period to the page by its natural key (pool, activity, label,
    start date) and updates it in place, so its id, and its slots' ids, stay the same
    while the page keeps listing it. Cards on the page that share that key are one period.
    """

    __tablename__ = "swim_period"
    __table_args__ = (
        sa.UniqueConstraint(
            "pool_id", "activity", "label", "valid_from", name="uq_swim_period_key"
        ),
    )

    id: int | None = Field(default=None, primary_key=True, sa_type=sa.BigInteger)
    # Integer, not bigint: page_snapshot.id is an integer.
    source_snapshot_id: int = Field(
        foreign_key="page_snapshot.id", sa_type=sa.Integer, ondelete="RESTRICT", index=True
    )
    # When the page stopped listing this period. Set instead of deleting, so what points
    # at its slots (a user's planned swim) keeps working; cleared if the page lists it again.
    removed_at: datetime | None = Field(default=None, sa_type=sa.DateTime(timezone=True))


class SwimPeriodPublic(SwimPeriodBase):
    id: int


class SwimPeriodImport(SwimPeriodBase):
    """What the scraper writes for one timetable period."""

    source_snapshot_id: int
