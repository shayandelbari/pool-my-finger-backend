import sqlalchemy as sa
from sqlmodel import Field, SQLModel


class SwimSetRestBase(SQLModel):
    set_id: int = Field(
        foreign_key="swim_set.id", sa_type=sa.BigInteger, ondelete="CASCADE", index=True
    )
    # Place in the set, in the numbering it shares with the set's exercises.
    position: int = Field(sa_type=sa.SmallInteger)
    seconds: int


class SwimSetRest(SwimSetRestBase, table=True):
    """A timed rest inside a set, played every round."""

    __tablename__ = "swim_set_rest"
    __table_args__ = (sa.CheckConstraint("seconds > 0", name="ck_swim_set_rest_seconds"),)

    id: int | None = Field(default=None, primary_key=True, sa_type=sa.BigInteger)


class SwimSetRestPublic(SwimSetRestBase):
    id: int
