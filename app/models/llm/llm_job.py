from datetime import datetime
from enum import StrEnum
from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field, SQLModel

from app.models._columns import string_enum, utc_now


class JobStatus(StrEnum):
    QUEUED = "queued"  # waiting; can be claimed once not_before has passed
    RUNNING = "running"  # claimed by a worker until locked_until
    SUCCEEDED = "succeeded"
    DEAD = "dead"  # failed max_attempts times; needs a person to look at it


class LlmJob(SQLModel, table=True):
    """One model call waiting to happen, so calls can wait for quota instead of failing.

    This table is the contract between producers (the scraper, the plan generator) and
    the LLM worker; see ARCHITECTURE.md. It knows nothing about who created a job:
    producers keep a reference to their jobs, never the other way around.

    Workers claim queued jobs with SELECT ... FOR UPDATE SKIP LOCKED, so two workers
    never take the same job. A failed attempt goes back to QUEUED with a later
    not_before (backoff). If a worker dies mid-job, locked_until expires and another
    worker can pick the job up again.
    """

    __tablename__ = "llm_job"

    id: int | None = Field(default=None, primary_key=True)

    # --- Written by the producer ---
    # Which registered job kind this is (e.g. "extract_schedule"). A plain string, not an
    # enum: kinds are registered by producers in code, and this table doesn't list them.
    kind: str = Field(max_length=50)
    # Whose quota pays for the call (e.g. "scraper", "plans"); each budget maps to its
    # own Google project and API key.
    budget: str = Field(max_length=50)
    # Everything the kind's prompt builder needs, so the worker never reads producer
    # tables. Set to None after delivery for jobs holding personal data (privacy).
    input: dict[str, Any] | None = Field(default=None, sa_type=JSONB)
    # Higher runs first, e.g. pools whose schedule has expired before routine re-checks.
    priority: int = 0
    max_attempts: int = 3
    not_before: datetime = Field(default_factory=utc_now)

    # --- Written by the worker ---
    status: JobStatus = Field(default=JobStatus.QUEUED, sa_type=string_enum(JobStatus), index=True)
    attempts: int = 0
    locked_until: datetime | None = None
    # Which model the last attempt used, what it cost, and what it returned.
    model: str | None = Field(default=None, max_length=100)
    input_tokens: int | None = None
    output_tokens: int | None = None
    # The model's JSON, after the worker checked it against the kind's schema.
    result: dict[str, Any] | None = Field(default=None, sa_type=JSONB)
    last_error: str | None = Field(default=None, sa_type=sa.Text)

    created_at: datetime = Field(default_factory=utc_now)
    started_at: datetime | None = None
    finished_at: datetime | None = None
