"""Add Gmail OAuth and synchronized email records

Revision ID: 4e1f2a7d8c3b
Revises: e989fb9e9fe0
Create Date: 2026-12-03
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4e1f2a7d8c3b"
down_revision: Union[str, None] = "e989fb9e9fe0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "oauth_states",
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("code_verifier_encrypted", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("state_hash"),
    )
    op.create_table(
        "email_accounts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.Integer(), nullable=False),
        sa.Column("account_email", sa.String(length=254), nullable=False),
        sa.Column("encrypted_credentials", sa.Text(), nullable=False),
        sa.Column("scopes", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_email_accounts_deleted_at", "email_accounts", ["deleted_at"], unique=False)
    op.create_index(
        "uq_email_accounts_owner_email_active",
        "email_accounts",
        ["owner_id", "account_email"],
        unique=True,
        sqlite_where=sa.text("deleted_at IS NULL"),
    )
    op.create_table(
        "email_threads",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("gmail_thread_id", sa.String(length=128), nullable=False),
        sa.Column("subject", sa.String(length=1000), nullable=True),
        sa.Column("participants", sa.JSON(), nullable=False),
        sa.Column("message_count", sa.Integer(), nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("client_id", sa.String(length=36), nullable=True),
        sa.Column("vendor_id", sa.String(length=36), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["email_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["vendor_id"], ["vendors.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_email_threads_account_gmail_id",
        "email_threads",
        ["account_id", "gmail_thread_id"],
        unique=True,
    )
    op.create_index("ix_email_threads_client_time", "email_threads", ["client_id", "last_message_at"], unique=False)
    op.create_index("ix_email_threads_vendor_time", "email_threads", ["vendor_id", "last_message_at"], unique=False)
    op.create_table(
        "email_messages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("thread_id", sa.String(length=36), nullable=False),
        sa.Column("gmail_message_id", sa.String(length=128), nullable=False),
        sa.Column("gmail_thread_id", sa.String(length=128), nullable=False),
        sa.Column("sender", sa.String(length=1000), nullable=True),
        sa.Column("recipients", sa.JSON(), nullable=False),
        sa.Column("cc_recipients", sa.JSON(), nullable=False),
        sa.Column("subject", sa.String(length=1000), nullable=True),
        sa.Column("body_text", sa.Text(), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("labels", sa.JSON(), nullable=False),
        sa.Column("attachments", sa.JSON(), nullable=False),
        sa.Column("client_id", sa.String(length=36), nullable=True),
        sa.Column("vendor_id", sa.String(length=36), nullable=True),
        sa.Column("synced_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["email_accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["thread_id"], ["email_threads.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["vendor_id"], ["vendors.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["synced_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("uq_email_messages_account_gmail_id", "email_messages", ["account_id", "gmail_message_id"], unique=True)
    op.create_index("ix_email_messages_thread_date", "email_messages", ["thread_id", "sent_at"], unique=False)
    op.create_index("ix_email_messages_client_date", "email_messages", ["client_id", "sent_at"], unique=False)
    op.create_index("ix_email_messages_vendor_date", "email_messages", ["vendor_id", "sent_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_email_messages_vendor_date", table_name="email_messages")
    op.drop_index("ix_email_messages_client_date", table_name="email_messages")
    op.drop_index("ix_email_messages_thread_date", table_name="email_messages")
    op.drop_index("uq_email_messages_account_gmail_id", table_name="email_messages")
    op.drop_table("email_messages")
    op.drop_index("ix_email_threads_vendor_time", table_name="email_threads")
    op.drop_index("ix_email_threads_client_time", table_name="email_threads")
    op.drop_index("uq_email_threads_account_gmail_id", table_name="email_threads")
    op.drop_table("email_threads")
    op.drop_index("uq_email_accounts_owner_email_active", table_name="email_accounts")
    op.drop_index("ix_email_accounts_deleted_at", table_name="email_accounts")
    op.drop_table("email_accounts")
    op.drop_table("oauth_states")
