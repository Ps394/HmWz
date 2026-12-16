"""Add guild snapshot channels and routes.

Revision ID: 8b7d4f1a2c63
Revises: 9337f8696815
Create Date: 2026-12-15 23:35:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "8b7d4f1a2c63"
down_revision: str | None = "9337f8696815"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "snapshot_channels",
        sa.Column(
            "guild",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=False,
        ),
        sa.Column(
            "channel",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=False,
        ),
        sa.Column("direction", sa.String(length=16), nullable=False),
        sa.Column("name", sa.Text(), nullable=True),
        sa.Column(
            "enabled", sa.Boolean(), server_default=sa.true(), nullable=False
        ),
        sa.CheckConstraint(
            "direction IN ('read', 'write')", name="ck_snapshot_direction"
        ),
        sa.ForeignKeyConstraint(["guild"], ["servers.guild"]),
        sa.PrimaryKeyConstraint("guild", "channel", "direction"),
    )
    op.create_table(
        "snapshot_routes",
        sa.Column(
            "guild",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=False,
        ),
        sa.Column("modulekey", sa.String(length=64), nullable=False),
        sa.Column(
            "sourcechannel",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "channel",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            nullable=False,
        ),
        sa.Column("direction", sa.String(length=16), nullable=False),
        sa.Column(
            "enabled", sa.Boolean(), server_default=sa.true(), nullable=False
        ),
        sa.CheckConstraint(
            "direction IN ('read', 'write')", name="ck_route_direction"
        ),
        sa.ForeignKeyConstraint(["guild"], ["servers.guild"]),
        sa.ForeignKeyConstraint(
            ["guild", "channel", "direction"],
            [
                "snapshot_channels.guild",
                "snapshot_channels.channel",
                "snapshot_channels.direction",
            ],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "guild", "modulekey", "sourcechannel", "channel", "direction"
        ),
    )


def downgrade() -> None:
    op.drop_table("snapshot_routes")
    op.drop_table("snapshot_channels")
