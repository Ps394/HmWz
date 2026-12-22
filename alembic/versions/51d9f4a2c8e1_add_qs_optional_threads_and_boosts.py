"""Add optional QS threads and ice-planet boost events.

Revision ID: 51d9f4a2c8e1
Revises: c31e8a7b4d52
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "51d9f4a2c8e1"
down_revision: str | None = "c31e8a7b4d52"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("hsqsevents") as batch_op:
        batch_op.add_column(
            sa.Column(
                "missionenabled",
                sa.Integer(),
                server_default="0",
                nullable=False,
            )
        )
        batch_op.add_column(sa.Column("missionthread", sa.BigInteger(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "iceplanetboostenabled",
                sa.Integer(),
                server_default="0",
                nullable=False,
            )
        )
        batch_op.add_column(
            sa.Column("iceplanetboostthread", sa.BigInteger(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("iceplanetboostmessage", sa.BigInteger(), nullable=True)
        )
    op.create_table(
        "hsqsboosts",
        sa.Column("guild", sa.BigInteger(), nullable=False),
        sa.Column("channel", sa.BigInteger(), nullable=False),
        sa.Column("eventkey", sa.String(length=255), nullable=False),
        sa.Column("playername", sa.String(length=255), nullable=False),
        sa.Column("createdat", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["guild", "channel"],
            ["hsqsevents.guild", "hsqsevents.channel"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("guild", "channel", "eventkey"),
    )


def downgrade() -> None:
    op.drop_table("hsqsboosts")
    with op.batch_alter_table("hsqsevents") as batch_op:
        batch_op.drop_column("iceplanetboostmessage")
        batch_op.drop_column("iceplanetboostthread")
        batch_op.drop_column("iceplanetboostenabled")
        batch_op.drop_column("missionthread")
        batch_op.drop_column("missionenabled")
