"""Use PostgreSQL JSONB for columns mapped with the JSONB variant.

Revision ID: d4a7b92c6e10
Revises: b18c4a2e7d91
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "d4a7b92c6e10"
down_revision: Union[str, None] = "b18c4a2e7d91"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


JSON_COLUMNS = (
    ("activity_logs", "details"),
    ("email_accounts", "scopes"),
    ("email_messages", "recipients"),
    ("email_messages", "cc_recipients"),
    ("email_messages", "labels"),
    ("email_messages", "attachments"),
    ("email_threads", "participants"),
)


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    for table, column in JSON_COLUMNS:
        op.alter_column(
            table,
            column,
            existing_type=sa.JSON(),
            type_=postgresql.JSONB(),
            postgresql_using=f'"{column}"::jsonb',
        )

    op.alter_column("users", "permissions", server_default=None)
    op.alter_column(
        "users",
        "permissions",
        existing_type=sa.JSON(),
        type_=postgresql.JSONB(),
        postgresql_using='"permissions"::jsonb',
    )
    op.alter_column(
        "users",
        "permissions",
        server_default=sa.text("'[]'::jsonb"),
    )


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return

    op.alter_column("users", "permissions", server_default=None)
    op.alter_column(
        "users",
        "permissions",
        existing_type=postgresql.JSONB(),
        type_=sa.JSON(),
        postgresql_using='"permissions"::json',
    )
    op.alter_column(
        "users",
        "permissions",
        server_default=sa.text("'[]'"),
    )

    for table, column in reversed(JSON_COLUMNS):
        op.alter_column(
            table,
            column,
            existing_type=postgresql.JSONB(),
            type_=sa.JSON(),
            postgresql_using=f'"{column}"::json',
        )
