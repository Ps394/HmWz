"""SQLAlchemy models owned by the Hades Star WZ module."""

from sqlalchemy import ForeignKey
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from hmwz.db.models import Server
from hmwz.db.types import DiscordId


class WzBase(AsyncAttrs, DeclarativeBase):
    """Declarative base isolated from the HmWz core metadata."""


metadata = WzBase.metadata


class HsWzRole(WzBase):
    """Guild-wide role available to the WZ registration modules."""

    __tablename__ = "hs_wz_roles"

    guild: Mapped[int] = mapped_column(
        "guild", DiscordId, ForeignKey(Server.__table__.c.guild), primary_key=True
    )
    role: Mapped[int] = mapped_column("role", DiscordId, primary_key=True)


class HsWzChannel(WzBase):
    """Guild-wide channel managed by the WZ cleanup module."""

    __tablename__ = "hs_wz_channels"

    guild: Mapped[int] = mapped_column(
        "guild", DiscordId, ForeignKey(Server.__table__.c.guild), primary_key=True
    )
    channel: Mapped[int] = mapped_column("channel", DiscordId, primary_key=True)
