"""profile references auth.users

Deleting the Supabase Auth user deletes the profile. This does not create auth.users;
Supabase already has it. Reasoning: docs/model-changes.md.

Revision ID: c0a1user0013
Revises: c0a1user0012
Create Date: 2026-11-30 14:48:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "c0a1user0013"
down_revision: str | Sequence[str] | None = "c0a1user0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_foreign_key(
        "fk_profile_auth_user",
        "profile",
        "users",
        ["id"],
        ["id"],
        ondelete="CASCADE",
        referent_schema="auth",
    )


def downgrade() -> None:
    op.drop_constraint("fk_profile_auth_user", "profile", type_="foreignkey")
