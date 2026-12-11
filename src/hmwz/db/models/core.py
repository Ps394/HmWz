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

    __tablename__ = "Servers"

    guild: Mapped[int] = mapped_column("Guild", DiscordId, primary_key=True)
    name: Mapped[str | None] = mapped_column("Name", Text)
    timezone: Mapped[str] = mapped_column(
        "TimeZone",
        String(128),
        default="Europe/Berlin",
        server_default="Europe/Berlin",
        nullable=False,
    )


class HsWzRole(Base):
    """Guild-wide role available to the WZ registration modules."""

    __tablename__ = "HsWzRoles"

    guild: Mapped[int] = mapped_column(
        "Guild", DiscordId, ForeignKey("Servers.Guild"), primary_key=True
    )
    role: Mapped[int] = mapped_column("Role", DiscordId, primary_key=True)


class HsWzChannel(Base):
    """Guild-wide channel managed by the WZ cleanup module."""

    __tablename__ = "HsWzChannels"

    guild: Mapped[int] = mapped_column(
        "Guild", DiscordId, ForeignKey("Servers.Guild"), primary_key=True
    )
    channel: Mapped[int] = mapped_column("Channel", DiscordId, primary_key=True)


class MemberGameAccount(Base):
    """Game account owned by a Discord guild member."""

    __tablename__ = "GameAccounts"
    __table_args__ = (UniqueConstraint("Guild", "Account"),)

    guild: Mapped[int] = mapped_column("Guild", DiscordId, primary_key=True)
    member: Mapped[int] = mapped_column("Member", DiscordId, primary_key=True)
    account: Mapped[str] = mapped_column(
        "Account", CaseInsensitiveText, primary_key=True
    )


class Overview(Base):
    """Persistent interactive overview message."""

    __tablename__ = "Module_Overviews"

    guild: Mapped[int] = mapped_column("Guild", DiscordId, primary_key=True)
    overview_id: Mapped[str] = mapped_column(
        "OverviewId", String(255), primary_key=True
    )
    channel: Mapped[int] = mapped_column("Channel", DiscordId, nullable=False)
    message: Mapped[int | None] = mapped_column("Message", DiscordId)
    title: Mapped[str] = mapped_column("Title", Text, nullable=False)
    description: Mapped[str] = mapped_column("Description", Text, nullable=False)
    buttons: Mapped[str] = mapped_column(
        "Buttons", Text, default="[]", server_default="[]", nullable=False
    )


class RegistrationSettings(Base):
    """Configuration for one registration channel."""

    __tablename__ = "Registration_Settings"

    guild: Mapped[int] = mapped_column(
        "Guild", DiscordId, ForeignKey("Servers.Guild"), primary_key=True
    )
    channel: Mapped[int] = mapped_column("Channel", DiscordId, primary_key=True)
    message: Mapped[int | None] = mapped_column("Message", DiscordId)
    title: Mapped[str | None] = mapped_column("Title", Text)
    description: Mapped[str | None] = mapped_column("Description", Text)
    show_lock_emojis: Mapped[int] = mapped_column(
        "ShowLockEmojis", Integer, default=1, server_default="1", nullable=False
    )


class RegistrationRole(Base):
    """Role selectable in a registration channel."""

    __tablename__ = "Registration_Roles"

    guild: Mapped[int] = mapped_column("Guild", DiscordId, primary_key=True)
    role: Mapped[int] = mapped_column("Role", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column(
        "Channel", DiscordId, default=0, server_default="0", nullable=False
    )
    permanent: Mapped[bool | None] = mapped_column("Permanent", Boolean)
    score: Mapped[int] = mapped_column("Score", Integer, default=1, server_default="1")


class RegistrationMember(Base):
    """Member registration for one game account and role."""

    __tablename__ = "Registration_Members"

    guild: Mapped[int] = mapped_column("Guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column(
        "Channel", DiscordId, default=0, server_default="0", primary_key=True
    )
    member: Mapped[int] = mapped_column("Member", DiscordId, primary_key=True)
    account: Mapped[str] = mapped_column(
        "Alias", CaseInsensitiveText, default="", server_default="", primary_key=True
    )
    role: Mapped[int | None] = mapped_column("Role", DiscordId)
    timestamp: Mapped[str | None] = mapped_column(
        "Timestamp", Text, server_default=text("CURRENT_TIMESTAMP")
    )
    member_username: Mapped[str | None] = mapped_column("MemberUsername", Text)
    member_display_name: Mapped[str | None] = mapped_column("MemberDisplayName", Text)
    role_name: Mapped[str | None] = mapped_column("RoleName", Text)


class RegistrationMessage(Base):
    """Registration message metadata."""

    __tablename__ = "Registration_Messages"

    guild: Mapped[int] = mapped_column(
        "Guild", DiscordId, ForeignKey("Servers.Guild"), primary_key=True
    )
    message: Mapped[int] = mapped_column("Message", DiscordId, primary_key=True)
    channel: Mapped[int | None] = mapped_column("Channel", DiscordId)
    title: Mapped[str | None] = mapped_column("Title", Text)
    text: Mapped[str | None] = mapped_column("Text", Text)


class RegistrationEventChannel(Base):
    """Destination channel for registration event snapshots."""

    __tablename__ = "Registration_Snapshot_Channel"

    guild: Mapped[int] = mapped_column("Guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("Channel", DiscordId, nullable=False)


class RegistrationSnapshotMessage(Base):
    """Posted snapshot message for a source and destination channel."""

    __tablename__ = "Registration_Snapshot_Messages"

    guild: Mapped[int] = mapped_column("Guild", DiscordId, primary_key=True)
    source_channel: Mapped[int] = mapped_column(
        "SourceChannel", DiscordId, primary_key=True
    )
    destination_channel: Mapped[int] = mapped_column(
        "DestinationChannel", DiscordId, primary_key=True
    )
    message: Mapped[int] = mapped_column("Message", DiscordId, nullable=False)


class HsQsEvent(Base):
    """Persistent QS event configuration."""

    __tablename__ = "HsQsEvents"

    guild: Mapped[int] = mapped_column("Guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("Channel", DiscordId, primary_key=True)
    role: Mapped[int] = mapped_column("Role", DiscordId, nullable=False)
    date: Mapped[str] = mapped_column("Date", Text, nullable=False)
    timezone: Mapped[str] = mapped_column("Timezone", String(128), nullable=False)
    message: Mapped[int | None] = mapped_column("Message", DiscordId)
    bases_message: Mapped[int | None] = mapped_column("BasesMessage", DiscordId)
    eruption_start: Mapped[int] = mapped_column(
        "EruptionStart", Integer, default=0, server_default="0", nullable=False
    )
    start_notified: Mapped[int] = mapped_column(
        "StartNotified", Integer, default=0, server_default="0", nullable=False
    )
    end_notified: Mapped[int] = mapped_column(
        "EndNotified", Integer, default=0, server_default="0", nullable=False
    )
    state: Mapped[str] = mapped_column(
        "State", String(32), default="active", server_default="active", nullable=False
    )
    ping_start: Mapped[int] = mapped_column(
        "PingStart", Integer, default=1, server_default="1", nullable=False
    )
    ping_end: Mapped[int] = mapped_column(
        "PingEnd", Integer, default=1, server_default="1", nullable=False
    )
    ping_goal: Mapped[int] = mapped_column(
        "PingGoal", Integer, default=1, server_default="1", nullable=False
    )
    ping_phase_start: Mapped[int] = mapped_column(
        "PingPhaseStart", Integer, default=1, server_default="1", nullable=False
    )


class HsQsPhase(Base):
    """One phase of a QS event."""

    __tablename__ = "HsQsPhases"
    __table_args__ = (
        CheckConstraint('"Phase" BETWEEN 1 AND 5', name="ck_hs_qs_phase_range"),
        CheckConstraint(
            '"DurationHours" BETWEEN 1 AND 3', name="ck_hs_qs_duration_range"
        ),
        ForeignKeyConstraint(
            ["Guild", "Channel"],
            ["HsQsEvents.Guild", "HsQsEvents.Channel"],
            ondelete="CASCADE",
        ),
    )

    guild: Mapped[int] = mapped_column("Guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("Channel", DiscordId, primary_key=True)
    phase: Mapped[int] = mapped_column("Phase", Integer, primary_key=True)
    starts_at: Mapped[int] = mapped_column("StartsAt", BigInteger, nullable=False)
    thread: Mapped[int | None] = mapped_column("Thread", DiscordId)
    message: Mapped[int | None] = mapped_column("Message", DiscordId)
    members_message: Mapped[int | None] = mapped_column("MembersMessage", DiscordId)
    duration_hours: Mapped[int] = mapped_column(
        "DurationHours", Integer, default=2, server_default="2", nullable=False
    )
    goal_notified: Mapped[int] = mapped_column(
        "GoalNotified", Integer, default=0, server_default="0", nullable=False
    )
    start_notified: Mapped[int] = mapped_column(
        "StartNotified", Integer, default=0, server_default="0", nullable=False
    )


class HsQsMember(Base):
    """QS phase signup for one member and game account."""

    __tablename__ = "HsQsMembers"
    __table_args__ = (
        ForeignKeyConstraint(
            ["Guild", "Channel", "Phase"],
            ["HsQsPhases.Guild", "HsQsPhases.Channel", "HsQsPhases.Phase"],
            ondelete="CASCADE",
        ),
    )

    guild: Mapped[int] = mapped_column("Guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("Channel", DiscordId, primary_key=True)
    phase: Mapped[int] = mapped_column("Phase", Integer, primary_key=True)
    member: Mapped[int] = mapped_column("Member", DiscordId, primary_key=True)
    game_account: Mapped[str] = mapped_column(
        "GameAccount",
        CaseInsensitiveText,
        default="",
        server_default="",
        primary_key=True,
    )
    created_at: Mapped[int] = mapped_column(
        "CreatedAt", BigInteger, default=0, server_default="0", nullable=False
    )


class HsQsBase(Base):
    """Submitted member base report for a QS phase."""

    __tablename__ = "HsQsBases"
    __table_args__ = (
        ForeignKeyConstraint(
            ["Guild", "Channel", "Phase"],
            ["HsQsPhases.Guild", "HsQsPhases.Channel", "HsQsPhases.Phase"],
            ondelete="CASCADE",
        ),
    )

    guild: Mapped[int] = mapped_column("Guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("Channel", DiscordId, primary_key=True)
    report_key: Mapped[str] = mapped_column(
        "ReportKey", CaseInsensitiveText, primary_key=True
    )
    phase: Mapped[int] = mapped_column("Phase", Integer, nullable=False)
    member: Mapped[int] = mapped_column("Member", DiscordId, nullable=False)
    account: Mapped[str | None] = mapped_column("Account", CaseInsensitiveText)
    display_name: Mapped[str] = mapped_column("DisplayName", Text, nullable=False)
    created_at: Mapped[int] = mapped_column("CreatedAt", BigInteger, nullable=False)


class DonationChannel(Base):
    """Configuration and message IDs for one donation channel."""

    __tablename__ = "Donation_Channels"

    guild: Mapped[int] = mapped_column("Guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("Channel", DiscordId, primary_key=True)
    message: Mapped[int | None] = mapped_column("Message", DiscordId)
    ranking_message: Mapped[int | None] = mapped_column("RankingMessage", DiscordId)
    summary_message: Mapped[int | None] = mapped_column("SummaryMessage", DiscordId)
    title: Mapped[str] = mapped_column(
        "Title", Text, default="Donations", server_default="Donations", nullable=False
    )
    description: Mapped[str] = mapped_column(
        "Description", Text, default="", server_default="", nullable=False
    )
    goal_hours: Mapped[int | None] = mapped_column("GoalHours", Integer)
    recent_limit: Mapped[int] = mapped_column(
        "RecentLimit", Integer, default=20, server_default="20", nullable=False
    )
    show_ranking: Mapped[int] = mapped_column(
        "ShowRanking", Integer, default=0, server_default="0", nullable=False
    )
    rush_start_at: Mapped[str | None] = mapped_column("RushStartAt", Text)
    current_cycle: Mapped[int] = mapped_column(
        "CurrentCycle", Integer, default=1, server_default="1", nullable=False
    )
    timezone: Mapped[str] = mapped_column(
        "Timezone", String(128), default="UTC", server_default="UTC", nullable=False
    )
    show_donations: Mapped[int] = mapped_column(
        "ShowDonations", Integer, default=1, server_default="1", nullable=False
    )
    donations_enabled: Mapped[int] = mapped_column(
        "DonationsEnabled", Integer, default=1, server_default="1", nullable=False
    )
    export_channel: Mapped[int | None] = mapped_column("ExportChannel", DiscordId)
    target_at: Mapped[str | None] = mapped_column("TargetAt", Text)
    ranking_channel: Mapped[int | None] = mapped_column("RankingChannel", DiscordId)


class DonationType(Base):
    """Donation input configuration for a channel."""

    __tablename__ = "Donation_Channel_Types"

    guild: Mapped[int] = mapped_column("Guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("Channel", DiscordId, primary_key=True)
    name: Mapped[str] = mapped_column("Name", Text, nullable=False)
    kind: Mapped[str] = mapped_column("Kind", String(64), nullable=False)
    unit: Mapped[str] = mapped_column("Unit", String(64), nullable=False)
    input_mode: Mapped[str] = mapped_column("InputMode", String(64), nullable=False)
    choices: Mapped[str] = mapped_column(
        "Choices", Text, default="[]", server_default="[]", nullable=False
    )
    time_reductions: Mapped[str] = mapped_column(
        "TimeReductions", Text, default="[]", server_default="[]", nullable=False
    )


class Donation(Base):
    """One member donation entry."""

    __tablename__ = "Donations"
    __table_args__ = (Index("IX_Donations_Guild_Channel", "Guild", "Channel", "Id"),)

    id: Mapped[int] = mapped_column("Id", Integer, primary_key=True, autoincrement=True)
    guild: Mapped[int] = mapped_column("Guild", DiscordId, nullable=False)
    channel: Mapped[int] = mapped_column("Channel", DiscordId, nullable=False)
    member: Mapped[int] = mapped_column("Member", DiscordId, nullable=False)
    member_name: Mapped[str] = mapped_column("MemberName", Text, nullable=False)
    type_name: Mapped[str] = mapped_column("TypeName", Text, nullable=False)
    amount: Mapped[str] = mapped_column("Amount", Text, nullable=False)
    unit: Mapped[str] = mapped_column("Unit", String(64), nullable=False)
    time_reduction: Mapped[str | None] = mapped_column("TimeReduction", Text)
    cycle: Mapped[int] = mapped_column(
        "Cycle", Integer, default=1, server_default="1", nullable=False
    )
    created_at: Mapped[str] = mapped_column(
        "CreatedAt",
        Text,
        server_default=text("CURRENT_TIMESTAMP"),
        nullable=False,
    )
