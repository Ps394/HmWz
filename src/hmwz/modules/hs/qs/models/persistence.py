"""SQLAlchemy models owned by the Hades Star QS module."""

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
)
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from hmwz.db.types import CaseInsensitiveText, DiscordId


class QsBase(AsyncAttrs, DeclarativeBase):
    """Declarative base isolated from the HmWz core metadata."""


metadata = QsBase.metadata


class HsQsEvent(QsBase):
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


class HsQsPhase(QsBase):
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


class HsQsMember(QsBase):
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


class HsQsBase(QsBase):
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


class HsQsBoost(QsBase):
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
