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

    __tablename__ = "hswzroles"

    guild: Mapped[int] = mapped_column(
        "guild", DiscordId, ForeignKey("servers.guild"), primary_key=True
    )
    role: Mapped[int] = mapped_column("role", DiscordId, primary_key=True)


class HsWzChannel(Base):
    """Guild-wide channel managed by the WZ cleanup module."""

    __tablename__ = "hswzchannels"

    guild: Mapped[int] = mapped_column(
        "guild", DiscordId, ForeignKey("servers.guild"), primary_key=True
    )
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)


class MemberGameAccount(Base):
    """Game account owned by a Discord guild member."""

    __tablename__ = "gameaccounts"
    __table_args__ = (
        UniqueConstraint("guild", "account"),
        UniqueConstraint(
            "guild",
            "account_id",
            name="uq_gameaccounts_guild_account_id",
        ),
    )

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    member: Mapped[int] = mapped_column("member_id", DiscordId, primary_key=True)
    member_name: Mapped[str] = mapped_column(
        "member_name", Text, default="", server_default="", nullable=False
    )
    account_id: Mapped[str | None] = mapped_column("account_id", String(64))
    account: Mapped[str] = mapped_column(
        "account", CaseInsensitiveText, primary_key=True
    )
    is_main: Mapped[bool] = mapped_column(
        "isMain", Boolean, default=False, server_default="false", nullable=False
    )


class Overview(Base):
    """Persistent interactive overview message."""

    __tablename__ = "module_overviews"

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    overview_id: Mapped[str] = mapped_column(
        "overviewid", String(255), primary_key=True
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
        "showlockemojis", Integer, default=1, server_default="1", nullable=False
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
    account: Mapped[str] = mapped_column(
        "alias", CaseInsensitiveText, default="", server_default="", primary_key=True
    )
    role: Mapped[int | None] = mapped_column("role", DiscordId)
    timestamp: Mapped[str | None] = mapped_column(
        "timestamp", Text, server_default=text("CURRENT_TIMESTAMP")
    )
    member_username: Mapped[str | None] = mapped_column("memberusername", Text)
    member_display_name: Mapped[str | None] = mapped_column("memberdisplayname", Text)
    role_name: Mapped[str | None] = mapped_column("rolename", Text)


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
        "sourcechannel", DiscordId, primary_key=True
    )
    destination_channel: Mapped[int] = mapped_column(
        "destinationchannel", DiscordId, primary_key=True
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
    module_key: Mapped[str] = mapped_column("modulekey", String(64), primary_key=True)
    source_channel: Mapped[int] = mapped_column(
        "sourcechannel", DiscordId, default=0, server_default="0", primary_key=True
    )
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    direction: Mapped[str] = mapped_column("direction", String(16), primary_key=True)
    enabled: Mapped[bool] = mapped_column(
        "enabled", Boolean, default=True, server_default=true(), nullable=False
    )


class HsQsEvent(Base):
    """Persistent QS event configuration."""

    __tablename__ = "hsqsevents"

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    role: Mapped[int] = mapped_column("role", DiscordId, nullable=False)
    date: Mapped[str] = mapped_column("date", Text, nullable=False)
    timezone: Mapped[str] = mapped_column("timezone", String(128), nullable=False)
    message: Mapped[int | None] = mapped_column("message", DiscordId)
    bases_message: Mapped[int | None] = mapped_column("basesmessage", DiscordId)
    eruption_start: Mapped[int] = mapped_column(
        "eruptionstart", Integer, default=0, server_default="0", nullable=False
    )
    start_notified: Mapped[int] = mapped_column(
        "startnotified", Integer, default=0, server_default="0", nullable=False
    )
    end_notified: Mapped[int] = mapped_column(
        "endnotified", Integer, default=0, server_default="0", nullable=False
    )
    state: Mapped[str] = mapped_column(
        "state", String(32), default="active", server_default="active", nullable=False
    )
    ping_start: Mapped[int] = mapped_column(
        "pingstart", Integer, default=1, server_default="1", nullable=False
    )
    ping_end: Mapped[int] = mapped_column(
        "pingend", Integer, default=1, server_default="1", nullable=False
    )
    ping_goal: Mapped[int] = mapped_column(
        "pinggoal", Integer, default=1, server_default="1", nullable=False
    )
    ping_phase_start: Mapped[int] = mapped_column(
        "pingphasestart", Integer, default=1, server_default="1", nullable=False
    )
    hs_webhook_active: Mapped[int] = mapped_column(
        "hswebhookactive", Integer, default=0, server_default="0", nullable=False
    )
    hs_corporation_name: Mapped[str | None] = mapped_column("hscorporationname", Text)
    mission_enabled: Mapped[int] = mapped_column(
        "missionenabled", Integer, default=0, server_default="0", nullable=False
    )
    mission_thread: Mapped[int | None] = mapped_column("missionthread", DiscordId)
    ice_planet_boost_enabled: Mapped[int] = mapped_column(
        "iceplanetboostenabled",
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )
    ice_planet_boost_thread: Mapped[int | None] = mapped_column(
        "iceplanetboostthread", DiscordId
    )
    ice_planet_boost_message: Mapped[int | None] = mapped_column(
        "iceplanetboostmessage", DiscordId
    )


class HsQsPhase(Base):
    """One phase of a QS event."""

    __tablename__ = "hsqsphases"
    __table_args__ = (
        CheckConstraint('"phase" BETWEEN 1 AND 5', name="ck_hs_qs_phase_range"),
        CheckConstraint(
            '"durationhours" BETWEEN 1 AND 3', name="ck_hs_qs_duration_range"
        ),
        ForeignKeyConstraint(
            ["guild", "channel"],
            ["hsqsevents.guild", "hsqsevents.channel"],
            ondelete="CASCADE",
        ),
    )

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    phase: Mapped[int] = mapped_column("phase", Integer, primary_key=True)
    starts_at: Mapped[int] = mapped_column("startsat", BigInteger, nullable=False)
    thread: Mapped[int | None] = mapped_column("thread", DiscordId)
    message: Mapped[int | None] = mapped_column("message", DiscordId)
    members_message: Mapped[int | None] = mapped_column("membersmessage", DiscordId)
    duration_hours: Mapped[int] = mapped_column(
        "durationhours", Integer, default=2, server_default="2", nullable=False
    )
    goal_notified: Mapped[int] = mapped_column(
        "goalnotified", Integer, default=0, server_default="0", nullable=False
    )
    start_notified: Mapped[int] = mapped_column(
        "startnotified", Integer, default=0, server_default="0", nullable=False
    )


class HsQsMember(Base):
    """QS phase signup for one member and game account."""

    __tablename__ = "hsqsmembers"
    __table_args__ = (
        ForeignKeyConstraint(
            ["guild", "channel", "phase"],
            ["hsqsphases.guild", "hsqsphases.channel", "hsqsphases.phase"],
            ondelete="CASCADE",
        ),
    )

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    phase: Mapped[int] = mapped_column("phase", Integer, primary_key=True)
    member: Mapped[int] = mapped_column("member", DiscordId, primary_key=True)
    game_account: Mapped[str] = mapped_column(
        "gameaccount",
        CaseInsensitiveText,
        default="",
        server_default="",
        primary_key=True,
    )
    created_at: Mapped[int] = mapped_column(
        "createdat", BigInteger, default=0, server_default="0", nullable=False
    )


class HsQsBase(Base):
    """Submitted member base report for a QS phase."""

    __tablename__ = "hsqsbases"
    __table_args__ = (
        ForeignKeyConstraint(
            ["guild", "channel", "phase"],
            ["hsqsphases.guild", "hsqsphases.channel", "hsqsphases.phase"],
            ondelete="CASCADE",
        ),
    )

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    report_key: Mapped[str] = mapped_column(
        "reportkey", CaseInsensitiveText, primary_key=True
    )
    phase: Mapped[int] = mapped_column("phase", Integer, nullable=False)
    member: Mapped[int] = mapped_column("member", DiscordId, nullable=False)
    account: Mapped[str | None] = mapped_column("account", CaseInsensitiveText)
    display_name: Mapped[str] = mapped_column("displayname", Text, nullable=False)
    created_at: Mapped[int] = mapped_column("createdat", BigInteger, nullable=False)


class HsQsBoost(Base):
    """One deduplicated ice-planet boost snapshot event."""

    __tablename__ = "hsqsboosts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["guild", "channel"],
            ["hsqsevents.guild", "hsqsevents.channel"],
            ondelete="CASCADE",
        ),
    )

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    event_key: Mapped[str] = mapped_column(
        "eventkey", String(255), primary_key=True
    )
    player_name: Mapped[str] = mapped_column("playername", String(255), nullable=False)
    created_at: Mapped[int] = mapped_column("createdat", BigInteger, nullable=False)


class DonationChannel(Base):
    """Configuration and message IDs for one donation channel."""

    __tablename__ = "donation_channels"

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    message: Mapped[int | None] = mapped_column("message", DiscordId)
    ranking_message: Mapped[int | None] = mapped_column("rankingmessage", DiscordId)
    summary_message: Mapped[int | None] = mapped_column("summarymessage", DiscordId)
    title: Mapped[str] = mapped_column(
        "title", Text, default="Donations", server_default="Donations", nullable=False
    )
    description: Mapped[str] = mapped_column(
        "description", Text, default="", server_default="", nullable=False
    )
    goal_hours: Mapped[int | None] = mapped_column("goalhours", Integer)
    recent_limit: Mapped[int] = mapped_column(
        "recentlimit", Integer, default=20, server_default="20", nullable=False
    )
    show_ranking: Mapped[int] = mapped_column(
        "showranking", Integer, default=0, server_default="0", nullable=False
    )
    rush_start_at: Mapped[str | None] = mapped_column("rushstartat", Text)
    current_cycle: Mapped[int] = mapped_column(
        "currentcycle", Integer, default=1, server_default="1", nullable=False
    )
    timezone: Mapped[str] = mapped_column(
        "timezone", String(128), default="UTC", server_default="UTC", nullable=False
    )
    show_donations: Mapped[int] = mapped_column(
        "showdonations", Integer, default=1, server_default="1", nullable=False
    )
    donations_enabled: Mapped[int] = mapped_column(
        "donationsenabled", Integer, default=1, server_default="1", nullable=False
    )
    export_channel: Mapped[int | None] = mapped_column("exportchannel", DiscordId)
    target_at: Mapped[str | None] = mapped_column("targetat", Text)
    ranking_channel: Mapped[int | None] = mapped_column("rankingchannel", DiscordId)


class DonationType(Base):
    """Donation input configuration for a channel."""

    __tablename__ = "donation_channel_types"

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    name: Mapped[str] = mapped_column("name", Text, nullable=False)
    kind: Mapped[str] = mapped_column("kind", String(64), nullable=False)
    unit: Mapped[str] = mapped_column("unit", String(64), nullable=False)
    input_mode: Mapped[str] = mapped_column("inputmode", String(64), nullable=False)
    choices: Mapped[str] = mapped_column(
        "choices", Text, default="[]", server_default="[]", nullable=False
    )
    time_reductions: Mapped[str] = mapped_column(
        "timereductions", Text, default="[]", server_default="[]", nullable=False
    )


class Donation(Base):
    """One member donation entry."""

    __tablename__ = "donations"
    __table_args__ = (Index("ix_donations_guild_channel", "guild", "channel", "id"),)

    id: Mapped[int] = mapped_column("id", Integer, primary_key=True, autoincrement=True)
    guild: Mapped[int] = mapped_column("guild", DiscordId, nullable=False)
    channel: Mapped[int] = mapped_column("channel", DiscordId, nullable=False)
    member: Mapped[int] = mapped_column("member", DiscordId, nullable=False)
    member_name: Mapped[str] = mapped_column("membername", Text, nullable=False)
    type_name: Mapped[str] = mapped_column("typename", Text, nullable=False)
    amount: Mapped[str] = mapped_column("amount", Text, nullable=False)
    unit: Mapped[str] = mapped_column("unit", String(64), nullable=False)
    time_reduction: Mapped[str | None] = mapped_column("timereduction", Text)
    cycle: Mapped[int] = mapped_column(
        "cycle", Integer, default=1, server_default="1", nullable=False
    )
    created_at: Mapped[str] = mapped_column(
        "createdat",
        Text,
        server_default=text("CURRENT_TIMESTAMP"),
        nullable=False,
    )
