"""SQLAlchemy models owned by the registration module."""

from sqlalchemy import Boolean, ForeignKey, Integer, Text, text
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from hmwz.db.models import Server
from hmwz.db.types import CaseInsensitiveText, DiscordId


class RegistrationBase(AsyncAttrs, DeclarativeBase):
    """Declarative base isolated from the HmWz core metadata."""


metadata = RegistrationBase.metadata


class RegistrationSettings(RegistrationBase):
    """Configuration for one registration channel."""

    __tablename__ = "hs_registration_settings"

    guild: Mapped[int] = mapped_column(
        "guild", DiscordId, ForeignKey(Server.__table__.c.guild), primary_key=True
    )
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
    message: Mapped[int | None] = mapped_column("message", DiscordId)
    title: Mapped[str | None] = mapped_column("title", Text)
    description: Mapped[str | None] = mapped_column("description", Text)
    show_lock_emojis: Mapped[int] = mapped_column(
        "show_lock_emojis", Integer, default=1, server_default="1", nullable=False
    )


class RegistrationRole(RegistrationBase):
    """Role selectable in a registration channel."""

    __tablename__ = "hs_registration_roles"

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    role: Mapped[int] = mapped_column("role", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column(
        "channel", DiscordId, default=0, server_default="0", nullable=False
    )
    permanent: Mapped[bool | None] = mapped_column("permanent", Boolean)
    score: Mapped[int] = mapped_column(
        "score", Integer, default=1, server_default="1"
    )


class RegistrationMember(RegistrationBase):
    """Member registration for one game account and role."""

    __tablename__ = "hs_registration_members"

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column(
        "channel", DiscordId, default=0, server_default="0", primary_key=True
    )
    member: Mapped[int] = mapped_column("member", DiscordId, primary_key=True)
    account_name: Mapped[str] = mapped_column(
        "account_name",
        CaseInsensitiveText,
        default="",
        server_default="",
        primary_key=True,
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


class RegistrationMessage(RegistrationBase):
    """Registration message metadata."""

    __tablename__ = "hs_registration_messages"

    guild: Mapped[int] = mapped_column(
        "guild", DiscordId, ForeignKey(Server.__table__.c.guild), primary_key=True
    )
    message: Mapped[int] = mapped_column("message", DiscordId, primary_key=True)
    channel: Mapped[int | None] = mapped_column("channel", DiscordId)
    title: Mapped[str | None] = mapped_column("title", Text)
    text: Mapped[str | None] = mapped_column("text", Text)


class RegistrationEventChannel(RegistrationBase):
    """Destination channel for registration event snapshots."""

    __tablename__ = "hs_registration_snapshot_channel"

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    channel: Mapped[int] = mapped_column("channel", DiscordId, nullable=False)


class RegistrationSnapshotMessage(RegistrationBase):
    """Posted snapshot message for a source and destination channel."""

    __tablename__ = "hs_registration_snapshot_messages"

    guild: Mapped[int] = mapped_column("guild", DiscordId, primary_key=True)
    source_channel: Mapped[int] = mapped_column(
        "source_channel", DiscordId, primary_key=True
    )
    destination_channel: Mapped[int] = mapped_column(
        "destination_channel", DiscordId, primary_key=True
    )
    message: Mapped[int] = mapped_column("message", DiscordId, nullable=False)
