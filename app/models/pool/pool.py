from datetime import datetime
from enum import StrEnum

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import string_enum, utc_now


class Access(StrEnum):
    FREE = "free"
    PAID = "paid"
    UNKNOWN = "unknown"


class ClosureSource(StrEnum):
    PAGE_ALERT = "page_alert"
    DESCRIPTION = "description"


class PoolBase(SQLModel):
    source_url: str = Field(sa_type=sa.Text)
    name: str = Field(sa_type=sa.Text)
    region_id: int = Field(
        foreign_key="region.id", sa_type=sa.BigInteger, ondelete="RESTRICT", index=True
    )
    # smallint, matching pool_type.id.
    pool_type_id: int = Field(
        foreign_key="pool_type.id", sa_type=sa.SmallInteger, ondelete="RESTRICT", index=True
    )
    street_address: str = Field(sa_type=sa.Text)
    # None when the city doesn't publish one (a few montreal.ca pages give "postalCode": null).
    postal_code: str | None = Field(default=None, sa_type=sa.Text)
    latitude: float = Field(sa_type=sa.Double)
    longitude: float = Field(sa_type=sa.Double)
    phone: str | None = Field(default=None, sa_type=sa.Text)
    image_url: str | None = Field(default=None, sa_type=sa.Text)
    access: Access = Field(sa_type=string_enum(Access))
    fees_note: str | None = Field(default=None, sa_type=sa.Text)
    external_schedule_url: str | None = Field(default=None, sa_type=sa.Text)
    closure_notice: str | None = Field(default=None, sa_type=sa.Text)
    closure_source: ClosureSource | None = Field(default=None, sa_type=string_enum(ClosureSource))
    last_verified_at: datetime


class Pool(PoolBase, table=True):
    """A public pool, imported from montreal.ca and served read-only by the API."""

    __tablename__ = "pool"

    id: int | None = Field(default=None, primary_key=True, sa_type=sa.BigInteger)
    # The pool's id on montreal.ca, so each import updates the same row.
    source_id: str = Field(sa_type=sa.Text, unique=True, index=True)
    # Integer, not bigint: page_snapshot.id is an integer.
    source_snapshot_id: int = Field(
        foreign_key="page_snapshot.id", sa_type=sa.Integer, ondelete="RESTRICT", index=True
    )
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now, sa_column_kwargs={"onupdate": utc_now})


class PoolPublic(PoolBase):
    id: int


class PoolImport(PoolBase):
    """What the scraper writes for one pool, including the montreal.ca id."""

    source_id: str
    source_snapshot_id: int
