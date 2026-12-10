"""Create the initial users and workspace state tables.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-02
"""
from alembic import context, op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    if context.is_offline_mode():
        existing_tables = set()
    else:
        existing_tables = set(sa.inspect(op.get_bind()).get_table_names())

    if "users" not in existing_tables:
        op.create_table(
            "users",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("username", sa.String(length=80), nullable=False, unique=True),
            sa.Column("password_hash", sa.String(length=120), nullable=False),
            sa.Column("role", sa.String(length=20), nullable=False),
        )

    if "app_state" not in existing_tables:
        op.create_table(
            "app_state",
            sa.Column(
                "id",
                sa.Integer(),
                primary_key=True,
            ),
            sa.Column(
                "data",
                sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(),
                nullable=True,
            ),
        )


def downgrade() -> None:
    op.drop_table("app_state")
    op.drop_table("users")
