"""Add team account links and module permissions

Revision ID: b18c4a2e7d91
Revises: 9b5e1d3a7f2c
Create Date: 2026-12-03
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b18c4a2e7d91"
down_revision: Union[str, None] = "9b5e1d3a7f2c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in sa.inspect(bind).get_columns("users")}
    with op.batch_alter_table("users") as batch_op:
        if "team_member_id" not in columns:
            batch_op.add_column(
                sa.Column("team_member_id", sa.String(length=36), nullable=True)
            )
            batch_op.create_foreign_key(
                "fk_users_team_member_id_team_members",
                "team_members",
                ["team_member_id"],
                ["id"],
                ondelete="SET NULL",
            )
        if "permissions" not in columns:
            batch_op.add_column(
                sa.Column(
                    "permissions",
                    sa.JSON(),
                    nullable=False,
                    server_default=sa.text("'[]'"),
                )
            )


def downgrade() -> None:
    op.drop_column("users", "permissions")
    op.drop_constraint("fk_users_team_member_id_team_members", "users", type_="foreignkey")
    op.drop_column("users", "team_member_id")
