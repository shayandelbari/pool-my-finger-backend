import sqlalchemy as sa
from sqlmodel import Field, SQLModel


class PoolTypeBase(SQLModel):
    code: str = Field(sa_type=sa.Text, unique=True, index=True)
    name: str = Field(sa_type=sa.Text)


class PoolType(PoolTypeBase, table=True):
    """A kind of facility. Known codes are PISI (indoor) and PIEX (outdoor).

    Those codes are rows, not a Python enum, and nothing here seeds them.
    A pool has one type.
    """

    __tablename__ = "pool_type"

    # smallint, matching pool.pool_type_id.
    id: int | None = Field(default=None, primary_key=True, sa_type=sa.SmallInteger)


class PoolTypePublic(PoolTypeBase):
    id: int


class PoolTypeImport(PoolTypeBase):
    """What the scraper writes for a pool type: its code and its name."""
