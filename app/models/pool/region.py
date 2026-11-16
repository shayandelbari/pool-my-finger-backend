import sqlalchemy as sa
from sqlmodel import Field, SQLModel


class RegionBase(SQLModel):
    code: str = Field(sa_type=sa.Text, unique=True, index=True)
    name: str = Field(sa_type=sa.Text)


class Region(RegionBase, table=True):
    """A search area. Montreal borough names are the first region names."""

    __tablename__ = "region"

    id: int | None = Field(default=None, primary_key=True, sa_type=sa.BigInteger)


class RegionPublic(RegionBase):
    id: int


class RegionImport(RegionBase):
    """What the scraper writes for a region: its code and its name."""
