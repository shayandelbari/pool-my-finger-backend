from datetime import date
from uuid import UUID

import sqlalchemy as sa
from sqlmodel import Field, SQLModel


class SwimGroup(SQLModel, table=True):
    """The people swimming together in one session. Nobody's swim holds the group.

    The id is a UUID the backend creates. Each person's planned swim points here.
    A group lasts while at least two of those swims still point at it.
    """

    __tablename__ = "swim_group"
    __table_args__ = (sa.UniqueConstraint("slot_id", "on_date", name="uq_swim_group_slot_date"),)

    id: UUID = Field(primary_key=True, sa_type=sa.Uuid(as_uuid=True))
    slot_id: int = Field(
        foreign_key="swim_slot.id", sa_type=sa.BigInteger, ondelete="RESTRICT", index=True
    )
    on_date: date
