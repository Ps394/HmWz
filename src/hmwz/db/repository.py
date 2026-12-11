"""Shared base for repositories backed by an asynchronous session factory."""

from __future__ import annotations

from typing import Any, ClassVar

import discord
from sqlalchemy import func, inspect, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
)

SessionFactory = async_sessionmaker[AsyncSession]


class SessionRepository:
    """Provide session injection and Discord-aware logging helpers."""

    def __init__(self, source: Any) -> None:
        factory = getattr(source, "session_factory", source)
        if not isinstance(factory, async_sessionmaker):
            raise TypeError("Repository source must provide an async_sessionmaker.")
        self.session_factory: SessionFactory = factory
        bind = self.session_factory.kw.get("bind")
        if not isinstance(bind, AsyncEngine):
            raise TypeError("The async session factory must be bound to an engine.")
        self.engine = bind
        self.database = source

    @classmethod
    def log_prefix(cls, guild: discord.Guild | None = None) -> str:
        """Format a guild name and identifier for structured log messages."""
        return f"{guild.name} ({guild.id}) - " if guild else ""

    async def count_all(self) -> int:
        """Return the total number of records for the repository model."""
        try:
            async with self.session_factory() as session:
                return (
                    await session.scalar(
                        select(func.count()).select_from(self.model_type)
                    )
                    or 0
                )
        except SQLAlchemyError:
            return 0

    async def ensure_columns(self, columns: tuple[tuple[str, str], ...]) -> bool:
        """Add missing columns while legacy schema migrations are phased out."""
        try:
            async with self.engine.begin() as connection:
                existing = await connection.run_sync(
                    lambda sync: {
                        column["name"]
                        for column in inspect(sync).get_columns(
                            getattr(self, "table_name")
                        )
                    }
                )
                quote = connection.dialect.identifier_preparer.quote
                for name, definition in columns:
                    if name not in existing:
                        await connection.exec_driver_sql(
                            f"ALTER TABLE {quote(getattr(self, 'table_name'))} "
                            f"ADD COLUMN {quote(name)} {definition}"
                        )
            return True
        except SQLAlchemyError:
            return False

    async def drop_columns(self, columns: tuple[str, ...]) -> bool:
        """Drop obsolete columns while legacy schema migrations are phased out."""
        try:
            async with self.engine.begin() as connection:
                existing = await connection.run_sync(
                    lambda sync: {
                        column["name"]
                        for column in inspect(sync).get_columns(
                            getattr(self, "table_name")
                        )
                    }
                )
                quote = connection.dialect.identifier_preparer.quote
                for name in columns:
                    if name in existing:
                        await connection.exec_driver_sql(
                            f"ALTER TABLE {quote(getattr(self, 'table_name'))} "
                            f"DROP COLUMN {quote(name)}"
                        )
            return True
        except SQLAlchemyError:
            return False

    async def member_names(
        self, guild: discord.Guild, member_id: int
    ) -> tuple[str, str] | None:
        """Return the username and display name of a known member."""
        member = guild.get_member(member_id)
        return (member.name, member.display_name) if member is not None else None

    async def member_log_name(self, guild: discord.Guild, member_id: int) -> str:
        """Return a member label suitable for logs."""
        names = await self.member_names(guild, member_id)
        if names is not None:
            return f"{names[0]} / {names[1]} ({member_id})"
        return f"unknown member ({member_id})"

    async def channel_name(self, guild: discord.Guild, channel_id: int) -> str | None:
        """Return the known Discord channel name."""
        channel = guild.get_channel_or_thread(channel_id)
        return channel.name if channel is not None else None

    async def channel_log_name(self, guild: discord.Guild, channel_id: int) -> str:
        """Return a channel label suitable for logs."""
        name = await self.channel_name(guild, channel_id)
        return (
            f"{name} ({channel_id})"
            if name is not None
            else f"unknown channel ({channel_id})"
        )

    async def role_name(self, guild: discord.Guild, role_id: int) -> str | None:
        """Return the known Discord role name."""
        role = guild.get_role(role_id)
        return role.name if role is not None else None

    async def role_log_name(self, guild: discord.Guild, role_id: int) -> str:
        """Return a role label suitable for logs."""
        name = await self.role_name(guild, role_id)
        return (
            f"{name} ({role_id})" if name is not None else f"unknown role ({role_id})"
        )

    model_type: ClassVar[type[Any]]
