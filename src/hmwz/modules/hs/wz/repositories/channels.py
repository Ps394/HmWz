"""ORM persistence for guild-wide WZ cleanup channels."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import cast

import discord
from sqlalchemy import MetaData, Table, delete, func, inspect, select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError

from ..models.persistence import HsWzChannel
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

from ..models import channels

_logger = logging.getLogger(__name__)


class ChannelRepository(SessionRepository):
    """Store cleanup channels independently of registration configuration."""

    table_name = "hs_wz_channels"
    model_type = HsWzChannel

    @dataclass(frozen=True)
    class TableCols:
        Guild: str = "guild"
        Channel: str = "channel"

    def __init__(self, source: object) -> None:
        super().__init__(source)
        self._write_lock = asyncio.Lock()

    @property
    def table(self) -> str:
        """Return the legacy schema definition for compatibility with old tests."""
        return f"""
        CREATE TABLE IF NOT EXISTS {self.table_name} (
            {self.TableCols.Guild} INTEGER NOT NULL,
            {self.TableCols.Channel} INTEGER NOT NULL,
            PRIMARY KEY (
                {self.TableCols.Guild}, {self.TableCols.Channel}
            ),
            FOREIGN KEY ({self.TableCols.Guild}) REFERENCES servers(guild)
        ) WITHOUT ROWID
        """

    async def migrate_schema(self) -> bool:
        """Create the ORM table, absorb legacy rows, and remove cached columns."""
        legacy_table_name = "WzPurgeChannels"
        try:
            async with self.engine.begin() as connection:
                table_names = await connection.run_sync(
                    lambda sync: {
                        name.casefold(): name
                        for name in inspect(sync).get_table_names()
                    }
                )
                legacy_current = table_names.get("hswzchannels")
                if (
                    legacy_current is not None
                    and legacy_current != HsWzChannel.__table__.name
                ):
                    preparer = connection.dialect.identifier_preparer
                    await connection.exec_driver_sql(
                        f"ALTER TABLE {preparer.quote(legacy_current)} "
                        f"RENAME TO {preparer.quote(HsWzChannel.__table__.name)}"
                    )
                await connection.run_sync(
                    lambda sync: cast(Table, HsWzChannel.__table__).create(
                        sync, checkfirst=True
                    )
                )
                columns = await connection.run_sync(
                    lambda sync: {
                        column["name"].casefold(): column["name"]
                        for column in inspect(sync).get_columns(
                            HsWzChannel.__table__.name
                        )
                    }
                )
                preparer = connection.dialect.identifier_preparer
                for column in ("RegistrationChannel", "GuildName", "ChannelName"):
                    actual = columns.get(column.casefold())
                    if actual is not None:
                        await connection.exec_driver_sql(
                            f"ALTER TABLE "
                            f"{preparer.quote(HsWzChannel.__table__.name)} "
                            f"DROP COLUMN {preparer.quote(actual)}"
                        )
                table_names = await connection.run_sync(
                    lambda sync: inspect(sync).get_table_names()
                )
                if legacy_table_name in table_names:
                    legacy = await connection.run_sync(
                        lambda sync: Table(
                            legacy_table_name,
                            MetaData(),
                            autoload_with=sync,
                        )
                    )
                    values = (
                        await connection.execute(
                            select(legacy.c.Guild, legacy.c.Channel)
                        )
                    ).all()
                    if values:
                        insert = (
                            sqlite_insert(HsWzChannel)
                            if connection.dialect.name == "sqlite"
                            else postgres_insert(HsWzChannel)
                        )
                        await connection.execute(
                            insert.on_conflict_do_nothing(),
                            [
                                {"guild": guild_id, "channel": channel_id}
                                for guild_id, channel_id in values
                            ],
                        )
                    await connection.exec_driver_sql(
                        f"DROP TABLE {preparer.quote(legacy_table_name)}"
                    )
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to migrate WZ channel settings from %s.",
                self.log_prefix(),
                legacy_table_name,
            )
            return False

    type Records = tuple[channels.Channel, ...] | None

    async def get(self, *, guild: discord.Guild) -> Records:
        """Return all configured cleanup channels for one guild."""
        try:
            async with self.session_factory() as session:
                values = (
                    await session.scalars(
                        select(HsWzChannel.channel)
                        .where(HsWzChannel.guild == guild.id)
                        .order_by(HsWzChannel.channel)
                    )
                ).all()
            return (
                tuple(
                    channels.Channel(guild_id=guild.id, channel_id=value)
                    for value in values
                )
                or None
            )
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to get WZ cleanup channels.", self.log_prefix(guild)
            )
            return None

    async def count(self, *, guild: discord.Guild) -> int:
        """Return the configured cleanup-channel count for one guild."""
        try:
            async with self.session_factory() as session:
                return (
                    await session.scalar(
                        select(func.count())
                        .select_from(HsWzChannel)
                        .where(HsWzChannel.guild == guild.id)
                    )
                    or 0
                )
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to count WZ cleanup channels.", self.log_prefix(guild)
            )
            return 0

    async def add(
        self,
        *,
        guild: discord.Guild,
        channel_id: int,
    ) -> bool:
        """Add a cleanup channel without exceeding the guild limit."""
        channel_name = await self.channel_name(guild, channel_id)
        label = (
            f"{channel_name} ({channel_id})"
            if channel_name is not None
            else f"unknown channel ({channel_id})"
        )
        async with self._write_lock:
            try:
                async with transaction(self.session_factory) as session:
                    if (
                        await session.get(HsWzChannel, (guild.id, channel_id))
                        is not None
                    ):
                        return True
                    count = await session.scalar(
                        select(func.count())
                        .select_from(HsWzChannel)
                        .where(HsWzChannel.guild == guild.id)
                    )
                    if (count or 0) >= channels.Channel.MAX_PER_GUILD:
                        _logger.warning(
                            "%s Cannot add cleanup channel %s: guild limit reached.",
                            self.log_prefix(guild),
                            label,
                        )
                        return False
                    session.add(HsWzChannel(guild=guild.id, channel=channel_id))
                _logger.debug(
                    "%s Added WZ cleanup channel %s.",
                    self.log_prefix(guild),
                    label,
                )
                return True
            except SQLAlchemyError:
                _logger.exception(
                    "%s Failed to add WZ cleanup channel %s.",
                    self.log_prefix(guild),
                    label,
                )
                return False

    async def remove(
        self,
        *,
        guild: discord.Guild,
        channel_id: int | None = None,
    ) -> bool:
        """Remove one or all cleanup channels for a guild."""
        target = (
            f"channel unknown ({channel_id})" if channel_id is not None else "channels"
        )
        try:
            async with transaction(self.session_factory) as session:
                statement = delete(HsWzChannel).where(HsWzChannel.guild == guild.id)
                if channel_id is not None:
                    statement = statement.where(HsWzChannel.channel == channel_id)
                await session.execute(statement)
            if channel_id is not None:
                target = f"channel {await self.channel_log_name(guild, channel_id)}"
            _logger.debug("%s Removed WZ cleanup %s.", self.log_prefix(guild), target)
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to remove WZ cleanup %s.", self.log_prefix(guild), target
            )
            return False
