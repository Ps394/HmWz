"""Add HS webhook settings to QS events.

Revision ID: c31e8a7b4d52
Revises: 8b7d4f1a2c63
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c31e8a7b4d52"
down_revision: str | None = "8b7d4f1a2c63"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("hsqsevents") as batch_op:
        batch_op.add_column(
            sa.Column(
                "hswebhookactive",
                sa.Integer(),
                server_default="0",
                nullable=False,
            )
        )
        batch_op.add_column(sa.Column("hscorporationname", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("hsqsevents") as batch_op:
        batch_op.drop_column("hscorporationname")
        batch_op.drop_column("hswebhookactive")
