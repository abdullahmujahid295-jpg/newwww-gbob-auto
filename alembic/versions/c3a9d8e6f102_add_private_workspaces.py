"""Add private tenant workspaces.

Revision ID: c3a9d8e6f102
Revises: 7c2d9a4e6f8b
"""
from typing import Sequence, Union
import datetime as dt

from alembic import op
import sqlalchemy as sa


revision: str = "c3a9d8e6f102"
down_revision: Union[str, Sequence[str], None] = ("7c2d9a4e6f8b", "d4a7b92c6e10")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


WORKSPACE_TABLES = (
    "vendors",
    "vendor_orders",
    "vendor_order_status_history",
    "clients",
    "client_notes",
    "team_members",
    "team_tasks",
    "websites",
    "website_contacts",
    "backlinks",
    "indexing_checks",
    "oauth_states",
    "email_accounts",
    "email_threads",
    "email_messages",
    "outreach_campaigns",
    "outreach_records",
    "follow_ups",
    "notifications",
    "payments",
    "google_sheet_integrations",
    "sync_logs",
    "activity_logs",
    "vendor_portal_accounts",
    "push_subscriptions",
    "gmail_watches",
)


def upgrade() -> None:
    op.create_table(
        "workspaces",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.bulk_insert(
        sa.table(
            "workspaces",
            sa.column("id", sa.Integer()),
            sa.column("name", sa.String()),
            sa.column("created_at", sa.DateTime(timezone=True)),
        ),
        [{"id": 1, "name": "GBOB workspace", "created_at": dt.datetime.now(dt.timezone.utc)}],
    )
    if op.get_bind().dialect.name == "postgresql":
        op.execute(
            sa.text(
                "SELECT setval(pg_get_serial_sequence('workspaces', 'id'), "
                "COALESCE((SELECT MAX(id) FROM workspaces), 1), true)"
            )
        )

    op.add_column("users", sa.Column("workspace_id", sa.Integer(), nullable=True))
    op.execute(sa.text("UPDATE users SET workspace_id = 1"))
    if op.get_bind().dialect.name == "postgresql":
        op.alter_column("users", "workspace_id", nullable=False)
        op.create_foreign_key(
            "fk_users_workspace_id_workspaces",
            "users",
            "workspaces",
            ["workspace_id"],
            ["id"],
            ondelete="CASCADE",
        )
    op.create_index("ix_users_workspace_id", "users", ["workspace_id"])

    for table_name in WORKSPACE_TABLES:
        op.add_column(table_name, sa.Column("workspace_id", sa.Integer(), nullable=True))
        op.execute(sa.text(f"UPDATE {table_name} SET workspace_id = 1"))
        if op.get_bind().dialect.name == "postgresql":
            op.alter_column(table_name, "workspace_id", nullable=False)
            op.create_foreign_key(
                f"fk_{table_name}_workspace_id_workspaces",
                table_name,
                "workspaces",
                ["workspace_id"],
                ["id"],
                ondelete="CASCADE",
            )
        op.create_index(f"ix_{table_name}_workspace_id", table_name, ["workspace_id"])

    op.drop_index("uq_websites_domain_active", table_name="websites")
    op.create_index(
        "uq_websites_domain_active",
        "websites",
        ["workspace_id", "domain"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
        sqlite_where=sa.text("deleted_at IS NULL"),
    )
    op.drop_index("uq_backlinks_url_active", table_name="backlinks")
    op.create_index(
        "uq_backlinks_url_active",
        "backlinks",
        ["workspace_id", "published_url"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
        sqlite_where=sa.text("deleted_at IS NULL"),
    )

def downgrade() -> None:
    op.drop_index("uq_backlinks_url_active", table_name="backlinks")
    op.create_index(
        "uq_backlinks_url_active",
        "backlinks",
        ["published_url"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
        sqlite_where=sa.text("deleted_at IS NULL"),
    )
    op.drop_index("uq_websites_domain_active", table_name="websites")
    op.create_index(
        "uq_websites_domain_active",
        "websites",
        ["domain"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
        sqlite_where=sa.text("deleted_at IS NULL"),
    )
    for table_name in reversed(WORKSPACE_TABLES):
        op.drop_index(f"ix_{table_name}_workspace_id", table_name=table_name)
        if op.get_bind().dialect.name == "postgresql":
            op.drop_constraint(f"fk_{table_name}_workspace_id_workspaces", table_name, type_="foreignkey")
        op.drop_column(table_name, "workspace_id")
    op.drop_index("ix_users_workspace_id", table_name="users")
    if op.get_bind().dialect.name == "postgresql":
        op.drop_constraint("fk_users_workspace_id_workspaces", "users", type_="foreignkey")
    op.drop_column("users", "workspace_id")
    op.drop_table("workspaces")
