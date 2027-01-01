"""ORM persistence for Discord guild metadata and timezones."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import cast

import discord
from sqlalchemy import MetaData, Table, delete, inspect, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from hmwz.db.models import Server
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction
from hmwz.utils.timezones import DEFAULT_GUILD_TIMEZONE, validate_iana_timezone

_logger = logging.getLogger(__name__)


class ServerRepository(SessionRepository):
    """Store Discord guild names and configured IANA timezones."""

    table_name = "servers"
    model_type = Server

    @dataclass(frozen=True)
    class TableCols:
        Guild: str = "guild"
        Name: str = "name"
        TimeZone: str = "timezone"

    @property
    def table(self) -> str:
        """Return the legacy schema definition for compatibility."""
        return f"""
        CREATE TABLE IF NOT EXISTS {self.table_name} (
            {self.TableCols.Guild} INTEGER PRIMARY KEY,
            {self.TableCols.Name} TEXT,
            {self.TableCols.TimeZone} TEXT NOT NULL
                DEFAULT '{DEFAULT_GUILD_TIMEZONE}'
        ) WITHOUT ROWID
        """

    async def ensure_schema(self) -> bool:
        """Create the table and add the timezone column to legacy schemas."""
        try:
            async with self.engine.begin() as connection:
                await connection.run_sync(
                    lambda sync: cast(Table, Server.__table__).create(
                        sync, checkfirst=True
                    )
                )
                columns = await connection.run_sync(
                    lambda sync: {
                        column["name"]
                        for column in inspect(sync).get_columns(
                            cast(Table, Server.__table__).name
                        )
                    }
                )
                if self.TableCols.TimeZone.casefold() not in {
                    name.casefold() for name in columns
                }:
                    await connection.exec_driver_sql(
                        'ALTER TABLE "servers" ADD COLUMN "timezone" '
                        f"TEXT NOT NULL DEFAULT '{DEFAULT_GUILD_TIMEZONE}'"
                    )
            return True
        except SQLAlchemyError:
            _logger.exception("Failed to ensure the server schema.")
            return False

    async def get_timezone(self, guild_id: int) -> str:
        """Return a guild's timezone or the shared default."""
        try:
            async with self.session_factory() as session:
                server = await session.get(Server, guild_id)
            return server.timezone if server is not None else DEFAULT_GUILD_TIMEZONE
        except SQLAlchemyError:
            _logger.exception("Failed to read timezone for guild %s.", guild_id)
            return DEFAULT_GUILD_TIMEZONE

    async def set_timezone(self, guild: discord.Guild, timezone_name: str) -> bool:
        """Persist a validated IANA timezone for a guild."""
        timezone_name = validate_iana_timezone(timezone_name)
        try:
            async with transaction(self.session_factory) as session:
                server = await session.get(Server, guild.id)
                if server is None:
                    server = Server(
                        guild=guild.id, name=guild.name, timezone=timezone_name
                    )
                    session.add(server)
                else:
                    server.name = guild.name
                    server.timezone = timezone_name
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to save guild timezone %s.",
                self.log_prefix(guild),
                timezone_name,
            )
            return False

    async def add(self, *, guild: discord.Guild) -> bool:
        """Insert a guild or update its stored name."""
        try:
            async with transaction(self.session_factory) as session:
                server = await session.get(Server, guild.id)
                if server is None:
                    session.add(Server(guild=guild.id, name=guild.name))
                else:
                    server.name = guild.name
            _logger.debug("%s Added/updated server.", self.log_prefix(guild))
            return True
        except SQLAlchemyError:
            _logger.exception("%s Failed to add/update server.", self.log_prefix(guild))
            return False

    async def migrate_legacy_servers(self) -> bool:
        """Copy and remove rows from the legacy singular ``Server`` table."""
        try:
            async with self.engine.begin() as connection:
                names = await connection.run_sync(
                    lambda sync: inspect(sync).get_table_names()
                )
                if "Server" not in names:
                    return True
                legacy = await connection.run_sync(
                    lambda sync: Table("Server", MetaData(), autoload_with=sync)
                )
                values = (
                    await connection.execute(select(legacy.c.Guild, legacy.c.Name))
                ).all()
                for guild_id, name in values:
                    existing = (
                        await connection.execute(
                            select(Server.__table__).where(Server.guild == guild_id)
                        )
                    ).first()
                    if existing is None:
                        await connection.execute(
                            cast(Table, Server.__table__)
                            .insert()
                            .values(guild=guild_id, name=name)
                        )
                await connection.exec_driver_sql('DROP TABLE "Server"')
            return True
        except SQLAlchemyError:
            _logger.exception("Failed to migrate legacy server rows.")
            return False

    async def remove(self, *, guild: discord.Guild) -> bool:
        """Remove a guild and let configured foreign keys cascade."""
        try:
            async with transaction(self.session_factory) as session:
                await session.execute(delete(Server).where(Server.guild == guild.id))
            return True
        except (IntegrityError, SQLAlchemyError):
            _logger.exception("%s Failed to remove server.", self.log_prefix(guild))
            return False
