from datetime import datetime
from enum import StrEnum

import sqlalchemy as sa
from sqlmodel import Field, SQLModel

from app.models._columns import string_enum, utc_now


class NoteKind(StrEnum):
    CLOSURE = "closure"
    PARTIAL_CLOSURE = "partial_closure"  # part of the pool is closed, the rest stays open
    LANES = "lanes"
    ACCESS = "access"
    HOURS = "hours"
    GENERAL = "general"


class PoolNoteBase(SQLModel):
    pool_id: int = Field(
        foreign_key="pool.id", sa_type=sa.BigInteger, ondelete="CASCADE", index=True
    )
    kind: NoteKind = Field(sa_type=string_enum(NoteKind))
    text: str = Field(sa_type=sa.Text)
    language: str = Field(sa_type=sa.Text)
    possibly_stale: bool = False
    needs_review: bool = False
    created_at: datetime = Field(default_factory=utc_now)


class PoolNote(PoolNoteBase, table=True):
    """A fact taken from a pool page's free text, kept in its original wording."""

    __tablename__ = "pool_note"

    id: int | None = Field(default=None, primary_key=True, sa_type=sa.BigInteger)
    # Integer, not bigint: llm_job.id is an integer. One job can produce many notes.
    llm_job_id: int = Field(
        foreign_key="llm_job.id", sa_type=sa.Integer, ondelete="RESTRICT", index=True
    )


class PoolNotePublic(PoolNoteBase):
    id: int


class PoolNoteImport(PoolNoteBase):
    """What the scraper writes for one extracted note."""

    llm_job_id: int
