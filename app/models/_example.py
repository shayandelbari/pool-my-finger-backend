# =============================================================================
# HOW TO WRITE MODELS (guide only: nothing in this file runs, delete it when done)
# =============================================================================
#
# Each table gets its own file in app/models/ (pool.py, schedule.py, ...).
# A file holds a small family of classes built on one shared base:
#
#   PoolBase     fields shared by everything below (not a table)
#   Pool         the database table              (table=True)
#   PoolPublic   what the API sends back to the iOS app
#   PoolImport   what the scraper import writes (see "Writing data" below)
#
# Who writes what: pool details and schedules come only from the scraper.
# The API exposes them read-only, so there are no create/update/delete routes
# and no request models for them. Data that users DO change (favorites, say)
# would get its own XCreate / XUpdate models and write routes.
#
# Why several classes? The table has columns clients must never see or set
# (id, created_at, internal fields). Separate classes make FastAPI hide them
# automatically. They're all Pydantic models, so every response is validated
# and every object is typed: your editor autocompletes pool.name and
# ruff/pyright flag pool.nmae.
#
# -----------------------------------------------------------------------------
# Example: app/models/pool.py
# -----------------------------------------------------------------------------
#
# from datetime import datetime
# from enum import StrEnum
# from typing import TYPE_CHECKING
#
# from sqlmodel import Field, Relationship, SQLModel
#
# if TYPE_CHECKING:  # avoids a circular import between pool.py and schedule.py
#     from app.models.schedule import Schedule
#
#
# class PoolType(StrEnum):
#     """A fixed set of values: anything else is rejected."""
#
#     INDOOR = "indoor"
#     OUTDOOR = "outdoor"
#     WADING = "wading"
#     SPLASH_PAD = "splash_pad"
#
#
# class PoolBase(SQLModel):
#     name: str = Field(index=True, max_length=200)  # index=True: fast search by name
#     address: str
#     postal_code: str = Field(max_length=7)
#     pool_type: PoolType
#     phone: str | None = None  # "| None = None" makes a column optional (nullable)
#     website: str | None = None
#
#
# class Pool(PoolBase, table=True):
#     # Table name defaults to the class name in lowercase: "pool".
#     id: int | None = Field(default=None, primary_key=True)  # None until saved
#     # The pool's ID on montreal.ca, so each scraper run updates the same row
#     # instead of adding a duplicate.
#     source_id: str = Field(unique=True, index=True)
#     updated_at: datetime = Field(default_factory=datetime.now)
#
#     # Not a column: lets you write pool.schedules to get related rows.
#     schedules: list["Schedule"] = Relationship(back_populates="pool")
#
#
# class PoolPublic(PoolBase):
#     id: int  # always set once the pool comes from the database
#     # source_id and updated_at aren't listed, so they're never sent to the app
#
#
# class PoolImport(PoolBase):
#     source_id: str  # the scraper's data: base fields plus the montreal.ca ID
#
#
# -----------------------------------------------------------------------------
# Example: a related table, app/models/schedule.py
# -----------------------------------------------------------------------------
#
# from datetime import date, time
# from typing import TYPE_CHECKING
#
# from sqlmodel import Field, Relationship, SQLModel
#
# if TYPE_CHECKING:
#     from app.models.pool import Pool
#
#
# class Schedule(SQLModel, table=True):
#     id: int | None = Field(default=None, primary_key=True)
#     pool_id: int = Field(foreign_key="pool.id", index=True)  # "<table>.<column>"
#     day: date
#     start_time: time
#     end_time: time
#     activity: str
#
#     pool: "Pool" = Relationship(back_populates="schedules")
#
#
# -----------------------------------------------------------------------------
# Reading data in a router: app/routers/pools.py
# -----------------------------------------------------------------------------
#
# from fastapi import APIRouter, HTTPException
# from sqlmodel import select
#
# from app.core.db import SessionDep
# from app.models.pool import Pool, PoolPublic, PoolType
#
# router = APIRouter(prefix="/pools", tags=["pools"])
#
#
# # response_model decides what the client gets: a Pool goes in, a PoolPublic
# # comes out, and fields not on PoolPublic are dropped.
# @router.get("", response_model=list[PoolPublic])
# def list_pools(session: SessionDep, pool_type: PoolType | None = None) -> list[Pool]:
#     query = select(Pool)
#     if pool_type is not None:
#         query = query.where(Pool.pool_type == pool_type)  # typed: Pool.typo is an error
#     return list(session.exec(query).all())
#
#
# @router.get("/{pool_id}", response_model=PoolPublic)
# def get_pool(pool_id: int, session: SessionDep) -> Pool:
#     pool = session.get(Pool, pool_id)
#     if pool is None:
#         raise HTTPException(status_code=404, detail="Pool not found")
#     return pool
#
#
# -----------------------------------------------------------------------------
# Writing data: the scraper import (not an API route)
# -----------------------------------------------------------------------------
#
# The import runs as a script or scheduled job, outside any request, so it opens
# its own session instead of using SessionDep. One transaction per run: if any
# pool fails, nothing from that run is saved.
#
# from datetime import datetime
#
# from sqlmodel import Session, select
#
# from app.core.db import get_engine
# from app.models.pool import Pool, PoolImport
#
#
# def import_pools(scraped: list[PoolImport]) -> None:
#     with Session(get_engine()) as session:
#         for data in scraped:
#             existing = session.exec(
#                 select(Pool).where(Pool.source_id == data.source_id)
#             ).first()
#             if existing is None:
#                 session.add(Pool.model_validate(data))  # new pool
#             else:
#                 existing.sqlmodel_update(data.model_dump())  # refresh its details
#                 existing.updated_at = datetime.now()
#                 session.add(existing)
#         session.commit()  # all or nothing
#
#
# -----------------------------------------------------------------------------
# Creating the tables
# -----------------------------------------------------------------------------
#
# Defining a class doesn't create the table in Supabase. Two ways to do that:
#
# 1. Quick start: SQLModel.metadata.create_all(get_engine()) creates any missing
#    tables (it never changes existing ones). Every model module must be imported
#    first so SQLModel knows about it.
# 2. Later, use Alembic migrations: it compares your models with the database and
#    writes a migration file for each change, which you review and commit.
#
# Supabase security note: tables in the "public" schema can also be reached through
# Supabase's own Data API with the publishable key. Enable Row Level Security on every
# new table (ALTER TABLE pool ENABLE ROW LEVEL SECURITY;) and add no policies, so only
# this backend (which bypasses RLS) can read or write them.
