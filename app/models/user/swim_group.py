from datetime import date
from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel


class SwimGroup(SQLModel, table=True):
    """The people swimming together in one session. Nobody's swim holds the group.

    The id is a UUID the backend creates. Each person's planned swim points here.
    A group lasts while at least two of those swims still point at it. A session can
    have any number of groups: people who don't know each other never share one.
    """

    __tablename__ = "swim_group"

    id: UUID = Field(primary_key=True, sa_type=sa.Uuid(as_uuid=True))
    slot_id: int = Field(
        foreign_key="swim_slot.id", sa_type=sa.BigInteger, ondelete="RESTRICT", index=True
    )
    on_date: date
