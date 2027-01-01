"""SQLAlchemy models owned by the donation module."""

from sqlalchemy import Index, Integer, String, Text, text
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from hmwz.db.types import DiscordId


class DonationBase(AsyncAttrs, DeclarativeBase):
    """Declarative base isolated from the HmWz core metadata."""


metadata = DonationBase.metadata


class DonationChannel(DonationBase):
    """Configuration and message IDs for one donation channel."""

    __tablename__ = "hs_qs_donation_channels"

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


class DonationType(DonationBase):
    """Donation input configuration for a channel."""

    __tablename__ = "hs_qs_donation_types"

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


class Donation(DonationBase):
    """One member donation entry."""

    __tablename__ = "hs_qs_donations"
    __table_args__ = (Index("ix_qs_donations_guild_channel", "guild", "channel", "id"),)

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
