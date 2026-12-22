"""Expand the game account schema.

Revision ID: b47d91f2a6c3
Revises: 51d9f4a2c8e1
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b47d91f2a6c3"
down_revision: str | None = "51d9f4a2c8e1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("gameaccounts") as batch_op:
        batch_op.alter_column("member", new_column_name="member_id")
        batch_op.add_column(
            sa.Column(
                "member_name",
                sa.Text(),
                server_default="",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column("account_id", sa.String(length=64), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "isMain",
                sa.Boolean(),
                server_default=sa.false(),
                nullable=False,
            )
        )
        batch_op.create_unique_constraint(
            "uq_gameaccounts_guild_account_id",
            ["guild", "account_id"],
        )


def downgrade() -> None:
    with op.batch_alter_table("gameaccounts") as batch_op:
        batch_op.drop_constraint(
            "uq_gameaccounts_guild_account_id",
            type_="unique",
        )
        batch_op.drop_column("isMain")
        batch_op.drop_column("account_id")
        batch_op.drop_column("member_name")
        batch_op.alter_column("member_id", new_column_name="member")
