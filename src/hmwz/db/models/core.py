"""SQLAlchemy ORM models for the bot's persisted application state."""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.orm import Mapped, mapped_column

from hmwz.db.base import Base

DiscordId = BigInteger().with_variant(Integer, "sqlite")
CaseInsensitiveText = String(255, collation="NOCASE").with_variant(
    CITEXT(), "postgresql"
)


class Server(Base):
    """Known Discord guild and its configured timezone."""

    __tablename__ = "servers"

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    name: Mapped[str | None] = mapped_column("name", Text)
    timezone: Mapped[str] = mapped_column(
        "timezone",
        String(128),
        default="Europe/Berlin",
        server_default="Europe/Berlin",
        nullable=False,
    )


class HsWzRole(Base):
    """Guild-wide role available to the WZ registration modules."""

    __tablename__ = "hs_wz_roles"

    guild: Mapped[int] = mapped_column(
        "guild", DiscordId, ForeignKey("servers.guild"), primary_key=True
    )
    role: Mapped[int] = mapped_column("role", DiscordId, primary_key=True)


class HsWzChannel(Base):
    """Guild-wide channel managed by the WZ cleanup module."""

    __tablename__ = "hs_wz_channels"

    guild: Mapped[int] = mapped_column(
        "guild", DiscordId, ForeignKey("servers.guild"), primary_key=True
    )
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)


class MemberGameAccount(Base):
    """Game account owned by a Discord guild member."""

    __tablename__ = "game_accounts"
    __table_args__ = (
        UniqueConstraint(
            "guild",
            "account_name",
            name="uq_game_accounts_guild_account_name",
        ),
        UniqueConstraint(
            "guild",
            "account",
            name="uq_game_accounts_guild_account",
        ),
    )

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    member: Mapped[int] = mapped_column("member", DiscordId, primary_key=True)
    member_name: Mapped[str] = mapped_column(
        "member_name", Text, default="", server_default="", nullable=False
    )
    member_display_name: Mapped[str] = mapped_column(
        "member_display_name", Text, default="", server_default="", nullable=False
    )
    account: Mapped[str | None] = mapped_column("account", String(64))
    account_name: Mapped[str] = mapped_column(
        "account_name", CaseInsensitiveText, primary_key=True
    )
    is_main: Mapped[bool] = mapped_column(
        "is_main", Boolean, default=False, server_default="false", nullable=False
    )


class Overview(Base):
    """Persistent interactive overview message."""

    __tablename__ = "module_overviews"

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    overview_id: Mapped[str] = mapped_column(
        "overview_id", String(255), primary_key=True
    )
    channel: Mapped[int] = mapped_column("channel", DiscordId, nullable=False)
    message: Mapped[int | None] = mapped_column("message", DiscordId)
    title: Mapped[str] = mapped_column("title", Text, nullable=False)
    description: Mapped[str] = mapped_column("description", Text, nullable=False)
    buttons: Mapped[str] = mapped_column(
        "buttons", Text, default="[]", server_default="[]", nullable=False
    )


class RegistrationSettings(Base):
    """Configuration for one registration channel."""

    __tablename__ = "registration_settings"

    guild: Mapped[int] = mapped_column(
        "guild", DiscordId, ForeignKey("servers.guild"), primary_key=True
    )
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    message: Mapped[int | None] = mapped_column("message", DiscordId)
    title: Mapped[str | None] = mapped_column("title", Text)
    description: Mapped[str | None] = mapped_column("description", Text)
    show_lock_emojis: Mapped[int] = mapped_column(
        "show_lock_emojis", Integer, default=1, server_default="1", nullable=False
    )


class RegistrationRole(Base):
    """Role selectable in a registration channel."""

    __tablename__ = "registration_roles"

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    role: Mapped[int] = mapped_column("role", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column(
        "channel", DiscordId, default=0, server_default="0", nullable=False
    )
    permanent: Mapped[bool | None] = mapped_column("permanent", Boolean)
    score: Mapped[int] = mapped_column("score", Integer, default=1, server_default="1")


class RegistrationMember(Base):
    """Member registration for one game account and role."""

    __tablename__ = "registration_members"

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column(
        "channel", DiscordId, default=0, server_default="0", primary_key=True
    )
    member: Mapped[int] = mapped_column("member", DiscordId, primary_key=True)
    account_name: Mapped[str] = mapped_column(
        "account_name", CaseInsensitiveText, default="", server_default="", primary_key=True
    )
    role: Mapped[int | None] = mapped_column("role", DiscordId)
    timestamp: Mapped[str | None] = mapped_column(
        "timestamp", Text, server_default=text("CURRENT_TIMESTAMP")
    )
    member_name: Mapped[str | None] = mapped_column("member_name", Text)
    member_display_name: Mapped[str | None] = mapped_column(
        "member_display_name", Text
    )
    role_name: Mapped[str | None] = mapped_column("role_name", Text)


class RegistrationMessage(Base):
    """Registration message metadata."""

    __tablename__ = "registration_messages"

    guild: Mapped[int] = mapped_column(
        "guild", DiscordId, ForeignKey("servers.guild"), primary_key=True
    )
    message: Mapped[int] = mapped_column("message", DiscordId, primary_key=True)
    channel: Mapped[int | None] = mapped_column("channel", DiscordId)
    title: Mapped[str | None] = mapped_column("title", Text)
    text: Mapped[str | None] = mapped_column("text", Text)


class RegistrationEventChannel(Base):
    """Destination channel for registration event snapshots."""

    __tablename__ = "registration_snapshot_channel"

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("channel", DiscordId, nullable=False)


class RegistrationSnapshotMessage(Base):
    """Posted snapshot message for a source and destination channel."""

    __tablename__ = "registration_snapshot_messages"

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    source_channel: Mapped[int] = mapped_column(
        "source_channel", DiscordId, primary_key=True
    )
    destination_channel: Mapped[int] = mapped_column(
        "destination_channel", DiscordId, primary_key=True
    )
    message: Mapped[int] = mapped_column("message", DiscordId, nullable=False)


class SnapshotChannel(Base):
    """Guild channel enabled as a snapshot input or output."""

    __tablename__ = "snapshot_channels"
    __table_args__ = (
        CheckConstraint("direction IN ('read', 'write')", name="ck_snapshot_direction"),
    )

    guild: Mapped[int] = mapped_column(
        "guild", DiscordId, ForeignKey("servers.guild"), primary_key=True
    )
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    direction: Mapped[str] = mapped_column("direction", String(16), primary_key=True)
    name: Mapped[str | None] = mapped_column("name", Text)
    enabled: Mapped[bool] = mapped_column(
        "enabled", Boolean, default=True, server_default=true(), nullable=False
    )


class SnapshotRoute(Base):
    """Module-specific route from a guild source to a snapshot channel."""

    __tablename__ = "snapshot_routes"
    __table_args__ = (
        CheckConstraint("direction IN ('read', 'write')", name="ck_route_direction"),
        ForeignKeyConstraint(
            ["guild", "channel", "direction"],
            [
                "snapshot_channels.guild",
                "snapshot_channels.channel",
                "snapshot_channels.direction",
            ],
            ondelete="CASCADE",
        ),
    )

    guild: Mapped[int] = mapped_column(
        "guild", DiscordId, ForeignKey("servers.guild"), primary_key=True
    )
    module_key: Mapped[str] = mapped_column("module_key", String(64), primary_key=True)
    source_channel: Mapped[int] = mapped_column(
        "source_channel", DiscordId, default=0, server_default="0", primary_key=True
    )
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    direction: Mapped[str] = mapped_column("direction", String(16), primary_key=True)
    enabled: Mapped[bool] = mapped_column(
        "enabled", Boolean, default=True, server_default=true(), nullable=False
    )


class HsQsEvent(Base):
    """Persistent QS event configuration."""

    __tablename__ = "hs_qs_events"

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    role: Mapped[int] = mapped_column("role", DiscordId, nullable=False)
    date: Mapped[str] = mapped_column("date", Text, nullable=False)
    timezone: Mapped[str] = mapped_column("timezone", String(128), nullable=False)
    message: Mapped[int | None] = mapped_column("message", DiscordId)
    bases_message: Mapped[int | None] = mapped_column("bases_message", DiscordId)
    eruption_start: Mapped[int] = mapped_column(
        "eruption_start", Integer, default=0, server_default="0", nullable=False
    )
    start_notified: Mapped[int] = mapped_column(
        "start_notified", Integer, default=0, server_default="0", nullable=False
    )
    end_notified: Mapped[int] = mapped_column(
        "end_notified", Integer, default=0, server_default="0", nullable=False
    )
    state: Mapped[str] = mapped_column(
        "state", String(32), default="active", server_default="active", nullable=False
    )
    ping_start: Mapped[int] = mapped_column(
        "ping_start", Integer, default=1, server_default="1", nullable=False
    )
    ping_end: Mapped[int] = mapped_column(
        "ping_end", Integer, default=1, server_default="1", nullable=False
    )
    ping_goal: Mapped[int] = mapped_column(
        "ping_goal", Integer, default=1, server_default="1", nullable=False
    )
    ping_phase_start: Mapped[int] = mapped_column(
        "ping_phase_start", Integer, default=1, server_default="1", nullable=False
    )
    hs_webhook_active: Mapped[int] = mapped_column(
        "hs_webhook_active", Integer, default=0, server_default="0", nullable=False
    )
    hs_corporation_name: Mapped[str | None] = mapped_column(
        "hs_corporation_name", Text
    )
    mission_enabled: Mapped[int] = mapped_column(
        "mission_enabled", Integer, default=0, server_default="0", nullable=False
    )
    mission_thread: Mapped[int | None] = mapped_column("mission_thread", DiscordId)
    ice_planet_boost_enabled: Mapped[int] = mapped_column(
        "ice_planet_boost_enabled",
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )
    ice_planet_boost_thread: Mapped[int | None] = mapped_column(
        "ice_planet_boost_thread", DiscordId
    )
    ice_planet_boost_message: Mapped[int | None] = mapped_column(
        "ice_planet_boost_message", DiscordId
    )


class HsQsPhase(Base):
    """One phase of a QS event."""

    __tablename__ = "hs_qs_phases"
    __table_args__ = (
        CheckConstraint('"phase" BETWEEN 1 AND 5', name="ck_hs_qs_phase_range"),
        CheckConstraint(
            '"duration_hours" BETWEEN 1 AND 3', name="ck_hs_qs_duration_range"
        ),
        ForeignKeyConstraint(
            ["guild", "channel"],
            ["hs_qs_events.guild", "hs_qs_events.channel"],
            ondelete="CASCADE",
        ),
    )

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    phase: Mapped[int] = mapped_column("phase", Integer, primary_key=True)
    starts_at: Mapped[int] = mapped_column("starts_at", BigInteger, nullable=False)
    thread: Mapped[int | None] = mapped_column("thread", DiscordId)
    message: Mapped[int | None] = mapped_column("message", DiscordId)
    members_message: Mapped[int | None] = mapped_column(
        "members_message", DiscordId
    )
    duration_hours: Mapped[int] = mapped_column(
        "duration_hours", Integer, default=2, server_default="2", nullable=False
    )
    goal_notified: Mapped[int] = mapped_column(
        "goal_notified", Integer, default=0, server_default="0", nullable=False
    )
    start_notified: Mapped[int] = mapped_column(
        "start_notified", Integer, default=0, server_default="0", nullable=False
    )


class HsQsMember(Base):
    """QS phase signup for one member and game account."""

    __tablename__ = "hs_qs_members"
    __table_args__ = (
        ForeignKeyConstraint(
            ["guild", "channel", "phase"],
            ["hs_qs_phases.guild", "hs_qs_phases.channel", "hs_qs_phases.phase"],
            ondelete="CASCADE",
        ),
    )

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    phase: Mapped[int] = mapped_column("phase", Integer, primary_key=True)
    member: Mapped[int] = mapped_column("member", DiscordId, primary_key=True)
    account_name: Mapped[str] = mapped_column(
        "account_name",
        CaseInsensitiveText,
        default="",
        server_default="",
        primary_key=True,
    )
    created_at: Mapped[int] = mapped_column(
        "created_at", BigInteger, default=0, server_default="0", nullable=False
    )


class HsQsBase(Base):
    """Submitted member base report for a QS phase."""

    __tablename__ = "hs_qs_bases"
    __table_args__ = (
        ForeignKeyConstraint(
            ["guild", "channel", "phase"],
            ["hs_qs_phases.guild", "hs_qs_phases.channel", "hs_qs_phases.phase"],
            ondelete="CASCADE",
        ),
    )

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    report_key: Mapped[str] = mapped_column(
        "report_key", CaseInsensitiveText, primary_key=True
    )
    phase: Mapped[int] = mapped_column("phase", Integer, nullable=False)
    member: Mapped[int] = mapped_column("member", DiscordId, nullable=False)
    account_name: Mapped[str | None] = mapped_column(
        "account_name", CaseInsensitiveText
    )
    member_display_name: Mapped[str] = mapped_column(
        "member_display_name", Text, nullable=False
    )
    created_at: Mapped[int] = mapped_column("created_at", BigInteger, nullable=False)


class HsQsBoost(Base):
    """One deduplicated ice-planet boost snapshot event."""

    __tablename__ = "hs_qs_boosts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["guild", "channel"],
            ["hs_qs_events.guild", "hs_qs_events.channel"],
            ondelete="CASCADE",
        ),
    )

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    event_key: Mapped[str] = mapped_column(
        "event_key", String(255), primary_key=True
    )
    account_name: Mapped[str] = mapped_column(
        "account_name", String(255), nullable=False
    )
    created_at: Mapped[int] = mapped_column("created_at", BigInteger, nullable=False)


class DonationChannel(Base):
    """Configuration and message IDs for one donation channel."""

    __tablename__ = "donation_channels"

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    message: Mapped[int | None] = mapped_column("message", DiscordId)
    ranking_message: Mapped[int | None] = mapped_column("ranking_message", DiscordId)
    summary_message: Mapped[int | None] = mapped_column("summary_message", DiscordId)
    title: Mapped[str] = mapped_column(
        "title", Text, default="Donations", server_default="Donations", nullable=False
    )
    description: Mapped[str] = mapped_column(
        "description", Text, default="", server_default="", nullable=False
    )
    goal_hours: Mapped[int | None] = mapped_column("goal_hours", Integer)
    recent_limit: Mapped[int] = mapped_column(
        "recent_limit", Integer, default=20, server_default="20", nullable=False
    )
    show_ranking: Mapped[int] = mapped_column(
        "show_ranking", Integer, default=0, server_default="0", nullable=False
    )
    rush_start_at: Mapped[str | None] = mapped_column("rush_start_at", Text)
    current_cycle: Mapped[int] = mapped_column(
        "current_cycle", Integer, default=1, server_default="1", nullable=False
    )
    timezone: Mapped[str] = mapped_column(
        "timezone", String(128), default="UTC", server_default="UTC", nullable=False
    )
    show_donations: Mapped[int] = mapped_column(
        "show_donations", Integer, default=1, server_default="1", nullable=False
    )
    donations_enabled: Mapped[int] = mapped_column(
        "donations_enabled", Integer, default=1, server_default="1", nullable=False
    )
    export_channel: Mapped[int | None] = mapped_column("export_channel", DiscordId)
    target_at: Mapped[str | None] = mapped_column("target_at", Text)
    ranking_channel: Mapped[int | None] = mapped_column("ranking_channel", DiscordId)


class DonationType(Base):
    """Donation input configuration for a channel."""

    __tablename__ = "donation_channel_types"

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    name: Mapped[str] = mapped_column("name", Text, nullable=False)
    kind: Mapped[str] = mapped_column("kind", String(64), nullable=False)
    unit: Mapped[str] = mapped_column("unit", String(64), nullable=False)
    input_mode: Mapped[str] = mapped_column("input_mode", String(64), nullable=False)
    choices: Mapped[str] = mapped_column(
        "choices", Text, default="[]", server_default="[]", nullable=False
    )
    time_reductions: Mapped[str] = mapped_column(
        "time_reductions", Text, default="[]", server_default="[]", nullable=False
    )


class Donation(Base):
    """One member donation entry."""

    __tablename__ = "donations"
    __table_args__ = (Index("ix_donations_guild_channel", "guild", "channel", "id"),)

    id: Mapped[int] = mapped_column("id", Integer, primary_key=True, autoincrement=True)
    guild: Mapped[int] = mapped_column("guild", DiscordId, nullable=False)
    channel: Mapped[int] = mapped_column("channel", DiscordId, nullable=False)
    member: Mapped[int] = mapped_column("member", DiscordId, nullable=False)
    member_name: Mapped[str] = mapped_column("member_name", Text, nullable=False)
    member_display_name: Mapped[str] = mapped_column(
        "member_display_name",
        Text,
        default="",
        server_default="",
        nullable=False,
    )
    type_name: Mapped[str] = mapped_column("type_name", Text, nullable=False)
    amount: Mapped[str] = mapped_column("amount", Text, nullable=False)
    unit: Mapped[str] = mapped_column("unit", String(64), nullable=False)
    time_reduction: Mapped[str | None] = mapped_column("time_reduction", Text)
    cycle: Mapped[int] = mapped_column(
        "cycle", Integer, default=1, server_default="1", nullable=False
    )
    created_at: Mapped[str] = mapped_column(
        "created_at",
        Text,
        server_default=text("CURRENT_TIMESTAMP"),
        nullable=False,
    )
