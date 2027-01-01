"""SQLAlchemy models owned by the Hades Star account module."""

from sqlalchemy import Boolean, String, Text, UniqueConstraint
from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from hmwz.db.types import CaseInsensitiveText, DiscordId


class AccountBase(AsyncAttrs, DeclarativeBase):
    """Declarative base isolated from the HmWz core metadata."""


metadata = AccountBase.metadata


class MemberGameAccount(AccountBase):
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
