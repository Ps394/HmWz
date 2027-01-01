"""Prefix Hades Star feature tables with hs_.

Revision ID: e7f2c9a1d6b4
Revises: d2c4e7a9f1b3
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "e7f2c9a1d6b4"
down_revision: str | None = "d2c4e7a9f1b3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE_RENAMES = (
    ("game_accounts", "hs_accounts"),
    ("donation_channels", "hs_donation_channels"),
    ("donation_channel_types", "hs_donation_channel_types"),
    ("donations", "hs_donations"),
    ("registration_settings", "hs_registration_settings"),
    ("registration_roles", "hs_registration_roles"),
    ("registration_members", "hs_registration_members"),
    ("registration_messages", "hs_registration_messages"),
    ("registration_snapshot_channel", "hs_registration_snapshot_channel"),
    ("registration_snapshot_messages", "hs_registration_snapshot_messages"),
)


def _rename_table(old_name: str, new_name: str) -> None:
    table_names = {
        name.casefold(): name for name in sa.inspect(op.get_bind()).get_table_names()
    }
    old_table = table_names.get(old_name.casefold())
    new_table = table_names.get(new_name.casefold())
    if old_table is not None and new_table is not None:
        raise RuntimeError(
            f"Cannot rename {old_table!r} to {new_name!r}: both tables exist."
        )
    if old_table is not None:
        op.rename_table(old_table, new_name)


def upgrade() -> None:
    for old_name, new_name in TABLE_RENAMES:
        _rename_table(old_name, new_name)


def downgrade() -> None:
    for old_name, new_name in reversed(TABLE_RENAMES):
        _rename_table(new_name, old_name)
