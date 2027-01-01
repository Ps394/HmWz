"""Move Credit donations to FS and remove the shared donation tables.

Revision ID: g4c9d2e6f7a8
Revises: f3b8c1d4e5a6
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa

revision: str = "g4c9d2e6f7a8"
down_revision: str | None = "f3b8c1d4e5a6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FS_CHANNEL_COLUMNS = (
    "guild",
    "channel",
    "message",
    "ranking_message",
    "summary_message",
    "title",
    "description",
    "recent_limit",
    "show_ranking",
    "current_cycle",
    "timezone",
    "show_donations",
    "donations_enabled",
    "export_channel",
    "ranking_channel",
)
FS_TYPE_COLUMNS = ("guild", "channel", "name", "unit", "input_mode", "choices")
FS_DONATION_COLUMNS = (
    "id",
    "guild",
    "channel",
    "member",
    "member_name",
    "member_display_name",
    "type_name",
    "amount",
    "unit",
    "cycle",
    "created_at",
)
OLD_CHANNEL_COLUMNS = (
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
OLD_TYPE_COLUMNS = (
    "guild",
    "channel",
    "name",
    "kind",
    "unit",
    "input_mode",
    "choices",
    "time_reductions",
)
OLD_DONATION_COLUMNS = (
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


def _validate_shared_types() -> None:
    bind = op.get_bind()
    kinds = bind.execute(
        sa.text("SELECT DISTINCT kind FROM hs_donation_channel_types ORDER BY kind")
    ).scalars()
    unknown = tuple(kind for kind in kinds if kind not in {"simple", "time_reduction"})
    if unknown:
        raise RuntimeError(
            "Cannot move donation data with unknown persisted types: "
            + ", ".join(repr(kind) for kind in unknown)
        )


def _create_shared_tables() -> None:
    op.create_table(
        "hs_donation_channels",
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
        "hs_donation_channel_types",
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
        "hs_donations",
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
        "ix_donations_guild_channel",
        "hs_donations",
        ["guild", "channel", "id"],
    )


def _sync_identity_sequence(table_name: str) -> None:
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


def _drop_shared_donation_index() -> None:
    indexes = {
        index["name"] for index in sa.inspect(op.get_bind()).get_indexes("hs_donations")
    }
    if "ix_donations_guild_channel" in indexes:
        op.drop_index("ix_donations_guild_channel", table_name="hs_donations")


def upgrade() -> None:
    _validate_shared_types()
    op.create_table(
        "hs_fs_channels",
        sa.Column("guild", sa.BigInteger(), nullable=False),
        sa.Column("channel", sa.BigInteger(), nullable=False),
        sa.Column("message", sa.BigInteger()),
        sa.Column("ranking_message", sa.BigInteger()),
        sa.Column("summary_message", sa.BigInteger()),
        sa.Column("title", sa.Text(), server_default="Donations", nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("recent_limit", sa.Integer(), server_default="20", nullable=False),
        sa.Column("show_ranking", sa.Integer(), server_default="0", nullable=False),
        sa.Column("current_cycle", sa.Integer(), server_default="1", nullable=False),
        sa.Column("timezone", sa.String(128), server_default="UTC", nullable=False),
        sa.Column("show_donations", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "donations_enabled", sa.Integer(), server_default="1", nullable=False
        ),
        sa.Column("export_channel", sa.BigInteger()),
        sa.Column("ranking_channel", sa.BigInteger()),
        sa.PrimaryKeyConstraint("guild", "channel"),
    )
    op.create_table(
        "hs_fs_donation_types",
        sa.Column("guild", sa.BigInteger(), nullable=False),
        sa.Column("channel", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("unit", sa.String(64), nullable=False),
        sa.Column("input_mode", sa.String(64), nullable=False),
        sa.Column("choices", sa.Text(), server_default="[]", nullable=False),
        sa.PrimaryKeyConstraint("guild", "channel"),
    )
    op.create_table(
        "hs_fs_donations",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("guild", sa.BigInteger(), nullable=False),
        sa.Column("channel", sa.BigInteger(), nullable=False),
        sa.Column("member", sa.BigInteger(), nullable=False),
        sa.Column("member_name", sa.Text(), nullable=False),
        sa.Column("member_display_name", sa.Text(), server_default="", nullable=False),
        sa.Column("type_name", sa.Text(), nullable=False),
        sa.Column("amount", sa.Text(), nullable=False),
        sa.Column("unit", sa.String(64), nullable=False),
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
        "ix_fs_donations_guild_channel",
        "hs_fs_donations",
        ["guild", "channel", "id"],
    )

    op.execute(
        sa.text(
            "INSERT INTO hs_fs_donation_types "
            f"({', '.join(FS_TYPE_COLUMNS)}) "
            "SELECT "
            + ", ".join(f"dt.{column}" for column in FS_TYPE_COLUMNS)
            + " FROM hs_donation_channel_types AS dt WHERE dt.kind = 'simple'"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO hs_fs_channels "
            f"({', '.join(FS_CHANNEL_COLUMNS)}) "
            "SELECT "
            + ", ".join(f"dc.{column}" for column in FS_CHANNEL_COLUMNS)
            + " FROM hs_donation_channels AS dc "
            "JOIN hs_donation_channel_types AS dt "
            "ON dt.guild = dc.guild AND dt.channel = dc.channel "
            "WHERE dt.kind = 'simple'"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO hs_fs_donations "
            f"({', '.join(FS_DONATION_COLUMNS)}) "
            "SELECT "
            + ", ".join(f"d.{column}" for column in FS_DONATION_COLUMNS)
            + " FROM hs_donations AS d "
            "JOIN hs_donation_channel_types AS dt "
            "ON dt.guild = d.guild AND dt.channel = d.channel "
            "WHERE dt.kind = 'simple'"
        )
    )
    _sync_identity_sequence("hs_fs_donations")

    _drop_shared_donation_index()
    op.drop_table("hs_donations")
    op.drop_table("hs_donation_channel_types")
    op.drop_table("hs_donation_channels")


def downgrade() -> None:
    bind = op.get_bind()
    overlap = bind.execute(
        sa.text(
            "SELECT 1 FROM hs_qs_donation_channels AS qs "
            "JOIN hs_fs_channels AS fs "
            "ON fs.guild = qs.guild AND fs.channel = qs.channel LIMIT 1"
        )
    ).first()
    if overlap is not None:
        raise RuntimeError(
            "Cannot restore shared donation tables because QS and FS own "
            "the same channel."
        )
    _create_shared_tables()

    op.execute(
        sa.text(
            "INSERT INTO hs_donation_channels "
            f"({', '.join(OLD_CHANNEL_COLUMNS)}) "
            "SELECT "
            "guild, channel, message, ranking_message, summary_message, title, "
            "description, NULL, recent_limit, show_ranking, rush_start_at, "
            "current_cycle, timezone, show_donations, donations_enabled, "
            "export_channel, target_at, ranking_channel "
            "FROM hs_qs_donation_channels"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO hs_donation_channels "
            f"({', '.join(OLD_CHANNEL_COLUMNS)}) "
            "SELECT "
            "guild, channel, message, ranking_message, summary_message, title, "
            "description, NULL, recent_limit, show_ranking, NULL, current_cycle, "
            "timezone, show_donations, donations_enabled, export_channel, NULL, "
            "ranking_channel "
            "FROM hs_fs_channels"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO hs_donation_channel_types "
            f"({', '.join(OLD_TYPE_COLUMNS)}) "
            "SELECT guild, channel, name, kind, unit, input_mode, choices, "
            "time_reductions FROM hs_qs_donation_types"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO hs_donation_channel_types "
            f"({', '.join(OLD_TYPE_COLUMNS)}) "
            "SELECT guild, channel, name, 'simple', unit, input_mode, choices, "
            "'[]' FROM hs_fs_donation_types"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO hs_donations "
            f"({', '.join(OLD_DONATION_COLUMNS[1:])}) "
            "SELECT guild, channel, member, member_name, member_display_name, "
            "type_name, amount, unit, time_reduction, cycle, created_at "
            "FROM hs_qs_donations"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO hs_donations "
            f"({', '.join(OLD_DONATION_COLUMNS[1:])}) "
            "SELECT guild, channel, member, member_name, member_display_name, "
            "type_name, amount, unit, NULL, cycle, created_at FROM hs_fs_donations"
        )
    )
    _sync_identity_sequence("hs_donations")

    op.drop_index("ix_fs_donations_guild_channel", table_name="hs_fs_donations")
    op.drop_table("hs_fs_donations")
    op.drop_table("hs_fs_donation_types")
    op.drop_table("hs_fs_channels")
