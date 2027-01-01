"""ORM persistence for the registration snapshot destination."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import cast

import discord
from sqlalchemy import MetaData, Table, delete, inspect, select
from sqlalchemy.exc import SQLAlchemyError

from ..models.persistence import RegistrationEventChannel
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

_logger = logging.getLogger(__name__)


class RegistrationSnapshotChannelRepository(SessionRepository):
    """Store each guild's registration snapshot destination channel."""

    table_name = "hs_registration_snapshot_channel"
    legacy_table_name = "Registration_Event_Channel"
    model_type = RegistrationEventChannel

    @dataclass(frozen=True)
    class TableCols:
        Guild: str = "Guild"
        Channel: str = "Channel"

    @property
    def table(self) -> str:
        """Return the legacy schema definition for compatibility."""
        return f"""
        CREATE TABLE IF NOT EXISTS {self.table_name} (
            {self.TableCols.Guild} INTEGER PRIMARY KEY,
            {self.TableCols.Channel} INTEGER NOT NULL
        )
        """

    async def migrate_schema(self) -> bool:
        """Absorb the former snapshot destination table."""
        try:
            async with self.engine.begin() as connection:
                await connection.run_sync(
                    lambda sync: cast(Table, RegistrationEventChannel.__table__).create(
                        sync, checkfirst=True
                    )
                )
                names = await connection.run_sync(
                    lambda sync: inspect(sync).get_table_names()
                )
                if self.legacy_table_name not in names:
                    return True
                legacy = await connection.run_sync(
                    lambda sync: Table(
                        self.legacy_table_name,
                        MetaData(),
                        autoload_with=sync,
                    )
                )
                rows = (
                    await connection.execute(select(legacy.c.Guild, legacy.c.Channel))
                ).all()
                existing = set(
                    (await connection.execute(select(RegistrationEventChannel.guild)))
                    .scalars()
                    .all()
                )
                for guild_id, channel_id in rows:
                    if guild_id not in existing:
                        await connection.execute(
                            cast(Table, RegistrationEventChannel.__table__)
                            .insert()
                            .values(guild=guild_id, channel=channel_id)
                        )
                await connection.exec_driver_sql(
                    f'DROP TABLE "{self.legacy_table_name}"'
                )
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to migrate the registration snapshot channel table.",
                self.log_prefix(),
            )
            return False

    async def get(self, *, guild: discord.Guild) -> int | None:
        """Return the configured destination channel identifier."""
        try:
            async with self.session_factory() as session:
                row = await session.get(RegistrationEventChannel, guild.id)
            return row.channel if row is not None else None
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to get the registration event channel.",
                self.log_prefix(guild),
            )
            return None

    async def set(self, *, guild: discord.Guild, channel_id: int) -> bool:
        """Set or replace the guild's destination channel."""
        try:
            async with transaction(self.session_factory) as session:
                row = await session.get(RegistrationEventChannel, guild.id)
                if row is None:
                    session.add(
                        RegistrationEventChannel(guild=guild.id, channel=channel_id)
                    )
                else:
                    row.channel = channel_id
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to set registration event channel %s.",
                self.log_prefix(guild),
                channel_id,
            )
            return False

    async def remove(self, *, guild: discord.Guild) -> bool:
        """Remove the guild's destination channel."""
        try:
            async with transaction(self.session_factory) as session:
                await session.execute(
                    delete(RegistrationEventChannel).where(
                        RegistrationEventChannel.guild == guild.id
                    )
                )
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to remove registration event channel.",
                self.log_prefix(guild),
            )
            return False

    async def remove_channel(self, *, guild: discord.Guild, channel_id: int) -> bool:
        """Remove the destination only when it matches the supplied channel."""
        try:
            async with transaction(self.session_factory) as session:
                await session.execute(
                    delete(RegistrationEventChannel).where(
                        RegistrationEventChannel.guild == guild.id,
                        RegistrationEventChannel.channel == channel_id,
                    )
                )
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to remove registration event channel %s.",
                self.log_prefix(guild),
                channel_id,
            )
            return False


RegistrationEventChannelRepository = RegistrationSnapshotChannelRepository
