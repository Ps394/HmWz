"""SQLAlchemy models owned by the HmWz core."""

from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, ForeignKeyConstraint
from sqlalchemy import String, Text, true
from sqlalchemy.orm import Mapped, mapped_column

from hmwz.db.base import Base
from hmwz.db.types import DiscordId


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
