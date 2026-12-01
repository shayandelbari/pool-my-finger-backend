"""The Supabase Auth user table. This backend does not create or change it.

`profile.id` references `auth.users.id`. The stub lets SQLAlchemy resolve that foreign
key. Alembic ignores the `auth` schema; Supabase owns the real table.
"""

import sqlalchemy as sa
from sqlmodel import SQLModel

auth_users = sa.Table(
    "users",
    SQLModel.metadata,
    sa.Column("id", sa.Uuid, primary_key=True),
    schema="auth",
)
