"""Move shared Rush donation records into QS-owned tables.

Revision ID: f3b8c1d4e5a6
Revises: e7f2c9a1d6b4
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "f3b8c1d4e5a6"
down_revision: str | None = "e7f2c9a1d6b4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


CHANNEL_COLUMNS = (
    "guild",
    "channel",
    "message",
    "ranking_message",
    "summary_message",
    "title",
    "description",
    "goal_hours",
    "recent_limit",
    "show_ranking",
    "rush_start_at",
    "current_cycle",
    "timezone",
    "show_donations",
    "donations_enabled",
    "export_channel",
    "target_at",
    "ranking_channel",
)
TYPE_COLUMNS = (
    "guild",
    "channel",
    "name",
    "kind",
    "unit",
    "input_mode",
    "choices",
    "time_reductions",
)
DONATION_COLUMNS = (
    "id",
    "guild",
    "channel",
    "member",
    "member_name",
    "member_display_name",
    "type_name",
    "amount",
    "unit",
    "time_reduction",
    "cycle",
    "created_at",
)


def _sync_identity_sequence(table_name: str) -> None:
    """Advance PostgreSQL's sequence after copying explicit donation IDs."""
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute(
        sa.text(
            "SELECT setval("
            f"pg_get_serial_sequence('{table_name}', 'id'), "
            "COALESCE(MAX(id), 1), MAX(id) IS NOT NULL) "
            f"FROM {table_name}"
        )
    )


def upgrade() -> None:
    op.create_table(
        "hs_qs_donation_channels",
        sa.Column("guild", sa.BigInteger(), nullable=False),
        sa.Column("channel", sa.BigInteger(), nullable=False),
        sa.Column("message", sa.BigInteger()),
        sa.Column("ranking_message", sa.BigInteger()),
        sa.Column("summary_message", sa.BigInteger()),
        sa.Column("title", sa.Text(), server_default="Donations", nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("goal_hours", sa.Integer()),
        sa.Column("recent_limit", sa.Integer(), server_default="20", nullable=False),
        sa.Column("show_ranking", sa.Integer(), server_default="0", nullable=False),
        sa.Column("rush_start_at", sa.Text()),
        sa.Column("current_cycle", sa.Integer(), server_default="1", nullable=False),
        sa.Column("timezone", sa.String(128), server_default="UTC", nullable=False),
        sa.Column("show_donations", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "donations_enabled", sa.Integer(), server_default="1", nullable=False
        ),
        sa.Column("export_channel", sa.BigInteger()),
        sa.Column("target_at", sa.Text()),
        sa.Column("ranking_channel", sa.BigInteger()),
        sa.PrimaryKeyConstraint("guild", "channel"),
    )
    op.create_table(
        "hs_qs_donation_types",
        sa.Column("guild", sa.BigInteger(), nullable=False),
        sa.Column("channel", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("kind", sa.String(64), nullable=False),
        sa.Column("unit", sa.String(64), nullable=False),
        sa.Column("input_mode", sa.String(64), nullable=False),
        sa.Column("choices", sa.Text(), server_default="[]", nullable=False),
        sa.Column("time_reductions", sa.Text(), server_default="[]", nullable=False),
        sa.PrimaryKeyConstraint("guild", "channel"),
    )
    op.create_table(
        "hs_qs_donations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("guild", sa.BigInteger(), nullable=False),
        sa.Column("channel", sa.BigInteger(), nullable=False),
        sa.Column("member", sa.BigInteger(), nullable=False),
        sa.Column("member_name", sa.Text(), nullable=False),
        sa.Column("member_display_name", sa.Text(), server_default="", nullable=False),
        sa.Column("type_name", sa.Text(), nullable=False),
        sa.Column("amount", sa.Text(), nullable=False),
        sa.Column("unit", sa.String(64), nullable=False),
        sa.Column("time_reduction", sa.Text()),
        sa.Column("cycle", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "created_at",
            sa.Text(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_qs_donations_guild_channel",
        "hs_qs_donations",
        ["guild", "channel", "id"],
    )

    op.execute(
        sa.text(
            "INSERT INTO hs_qs_donation_types "
            f"({', '.join(TYPE_COLUMNS)}) "
            "SELECT "
            + ", ".join(f"dt.{column}" for column in TYPE_COLUMNS)
            + " FROM hs_donation_channel_types AS dt "
            "WHERE dt.kind = :rush_kind"
        ).bindparams(rush_kind="time_reduction")
    )
    op.execute(
        sa.text(
            "INSERT INTO hs_qs_donation_channels "
            f"({', '.join(CHANNEL_COLUMNS)}) "
            "SELECT "
            + ", ".join(f"dc.{column}" for column in CHANNEL_COLUMNS)
            + " FROM hs_donation_channels AS dc "
            "JOIN hs_donation_channel_types AS dt "
            "ON dt.guild = dc.guild AND dt.channel = dc.channel "
            "WHERE dt.kind = :rush_kind"
        ).bindparams(rush_kind="time_reduction")
    )
    op.execute(
        sa.text(
            "INSERT INTO hs_qs_donations "
            f"({', '.join(DONATION_COLUMNS)}) "
            "SELECT "
            + ", ".join(f"d.{column}" for column in DONATION_COLUMNS)
            + " FROM hs_donations AS d "
            "JOIN hs_donation_channel_types AS dt "
            "ON dt.guild = d.guild AND dt.channel = d.channel "
            "WHERE dt.kind = :rush_kind"
        ).bindparams(rush_kind="time_reduction")
    )
    _sync_identity_sequence("hs_qs_donations")


def downgrade() -> None:
    bind = op.get_bind()
    conflict = bind.execute(
        sa.text(
            "SELECT 1 FROM hs_donation_channel_types AS old "
            "JOIN hs_qs_donation_types AS qs "
            "ON qs.guild = old.guild AND qs.channel = old.channel "
            "WHERE old.kind <> :rush_kind LIMIT 1"
        ).bindparams(rush_kind="time_reduction")
    ).first()
    if conflict is not None:
        raise RuntimeError(
            "Cannot merge QS Rush data into a channel now owned by another "
            "donation type."
        )
    entry_conflict = bind.execute(
        sa.text(
            "SELECT 1 FROM hs_donations AS old "
            "JOIN hs_qs_donations AS qs ON qs.id = old.id "
            "WHERE old.guild <> qs.guild OR old.channel <> qs.channel "
            "OR old.member <> qs.member OR old.created_at <> qs.created_at LIMIT 1"
        )
    ).first()
    if entry_conflict is not None:
        raise RuntimeError(
            "Cannot merge QS Rush donations because an old donation ID now "
            "belongs to a different record."
        )

    op.execute(
        sa.text("DELETE FROM hs_donations WHERE id IN (SELECT id FROM hs_qs_donations)")
    )
    op.execute(
        sa.text(
            "DELETE FROM hs_donations WHERE EXISTS "
            "(SELECT 1 FROM hs_qs_donation_types qt "
            "WHERE qt.guild = hs_donations.guild "
            "AND qt.channel = hs_donations.channel)"
        )
    )
    op.execute(
        sa.text(
            "DELETE FROM hs_donation_channel_types WHERE EXISTS "
            "(SELECT 1 FROM hs_qs_donation_types qt "
            "WHERE qt.guild = hs_donation_channel_types.guild "
            "AND qt.channel = hs_donation_channel_types.channel)"
        )
    )
    op.execute(
        sa.text(
            "DELETE FROM hs_donation_channels WHERE EXISTS "
            "(SELECT 1 FROM hs_qs_donation_channels qc "
            "WHERE qc.guild = hs_donation_channels.guild "
            "AND qc.channel = hs_donation_channels.channel)"
        )
    )
    for target, source, columns in (
        ("hs_donation_channel_types", "hs_qs_donation_types", TYPE_COLUMNS),
        ("hs_donation_channels", "hs_qs_donation_channels", CHANNEL_COLUMNS),
        ("hs_donations", "hs_qs_donations", DONATION_COLUMNS),
    ):
        names = ", ".join(columns)
        op.execute(
            sa.text(f"INSERT INTO {target} ({names}) SELECT {names} FROM {source}")
        )
    _sync_identity_sequence("hs_donations")

    op.drop_index(
        "ix_qs_donations_guild_channel",
        table_name="hs_qs_donations",
    )
    op.drop_table("hs_qs_donations")
    op.drop_table("hs_qs_donation_types")
    op.drop_table("hs_qs_donation_channels")
