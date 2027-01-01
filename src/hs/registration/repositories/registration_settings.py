"""Persistence for registration channel configuration."""

from __future__ import annotations

import logging
import typing
import asyncio
from dataclasses import dataclass

import discord
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError

from ..models.persistence import RegistrationSettings
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

_logger = logging.getLogger(__name__)


class RegistrationSettingsRepository(SessionRepository):
    """Store registration channel settings for each guild."""

    table_name = "hs_registration_settings"
    model_type = RegistrationSettings

    def __init__(self, database: object):
        super().__init__(database)
        self._write_lock = asyncio.Lock()

    @dataclass(frozen=True)
    class TableCols:
        """Column names used by the registration settings table."""

        Guild: str = "guild"
        Channel: str = "channel"
        Message: str = "message"
        Title: str = "title"
        Description: str = "description"
        ShowLockEmojis: str = "show_lock_emojis"

    @property
    def table(self) -> str:
        """Return the SQL statement that creates the settings table."""
        return f"""
        CREATE TABLE IF NOT EXISTS {self.table_name} (
            {self.TableCols.Guild} INTEGER NOT NULL,
            {self.TableCols.Channel} INTEGER,
            {self.TableCols.Message} INTEGER,
            {self.TableCols.Title} TEXT,
            {self.TableCols.Description} TEXT,
            {self.TableCols.ShowLockEmojis} INTEGER NOT NULL DEFAULT 1,
            PRIMARY KEY ({self.TableCols.Guild}, {self.TableCols.Channel}),
            FOREIGN KEY ({self.TableCols.Guild}) REFERENCES servers(guild)
        )
        """

    async def migrate_schema(self) -> bool:
        """Migrate legacy registration settings to channel-scoped records."""
        if not await self._migrate_channel_key():
            return False
        if not await self._migrate_show_lock_emojis():
            return False
        return await self.drop_columns(("GuildName", "ChannelName"))

    async def _migrate_channel_key(self) -> bool:
        """Rebuild the legacy guild-only table with one row per registration channel."""
        try:
            async with self.database.connect() as connection:
                await connection.execute("BEGIN IMMEDIATE")
                cursor = await connection.execute(
                    f'PRAGMA table_info("{self.table_name}")'
                )
                columns = await cursor.fetchall()
                channel_column = next(
                    (
                        column
                        for column in columns
                        if column["name"].casefold() == "channel"
                    ),
                    None,
                )
                guild_column = next(
                    (
                        column
                        for column in columns
                        if column["name"].casefold() == "guild"
                    ),
                    None,
                )
                if (
                    channel_column is not None
                    and channel_column["pk"] > 0
                    and guild_column is not None
                    and guild_column["pk"] > 0
                ):
                    await connection.commit()
                    return True

                column_names = {
                    column["name"].casefold(): column["name"]
                    for column in columns
                }
                def source(name: str, fallback: str = "NULL") -> str:
                    actual = column_names.get(name.casefold())
                    return f'"{actual}"' if actual is not None else fallback

                copy_columns = (
                    f"{source('Guild')} AS guild, "
                    f"{source('Channel', '0')} AS channel, "
                    f"{source('Message')} AS message, "
                    f"{source('Title')} AS title, "
                    f"{source('Description')} AS description"
                )
                copy_show_lock_emojis = (
                    source("show_lock_emojis")
                    if column_names.get("show_lock_emojis") is not None
                    else source("ShowLockEmojis")
                    if column_names.get("showlockemojis") is not None
                    else "1"
                )
                await connection.execute(
                    f'ALTER TABLE "{self.table_name}" RENAME TO "{self.table_name}_legacy"'
                )
                await connection.execute(self.table)
                await connection.execute(
                    f"""
                    INSERT OR IGNORE INTO "{self.table_name}"
                        (guild, channel, message, title, description, show_lock_emojis)
                    SELECT {copy_columns}, {copy_show_lock_emojis}
                    FROM "{self.table_name}_legacy"
                    """
                )
                await connection.execute(f'DROP TABLE "{self.table_name}_legacy"')
                await connection.commit()
            return True
        except Exception:
            _logger.exception(
                "%s Failed to migrate WZ registration settings to channel keys.",
                self.log_prefix(),
            )
            return False

    async def _migrate_show_lock_emojis(self) -> bool:
        """Add the optional lock-emoji display setting to existing tables."""
        try:
            async with self.database.connect() as connection:
                cursor = await connection.execute(
                    f'PRAGMA table_info("{self.table_name}")'
                )
                columns = await cursor.fetchall()
                if any(
                    column["name"].casefold() == "show_lock_emojis"
                    for column in columns
                ):
                    return True
                legacy_column = next(
                    (
                        column["name"]
                        for column in columns
                        if column["name"].casefold() == "showlockemojis"
                    ),
                    None,
                )
                if legacy_column is not None:
                    await connection.execute(
                        f'ALTER TABLE "{self.table_name}" '
                        f'RENAME COLUMN "{legacy_column}" TO "show_lock_emojis"'
                    )
                    await connection.commit()
                    return True
                await connection.execute(
                    f"""
                    ALTER TABLE "{self.table_name}"
                    ADD COLUMN ShowLockEmojis INTEGER NOT NULL DEFAULT 1
                    """
                )
                await connection.commit()
            return True
        except Exception:
            _logger.exception(
                "%s Failed to add the lock-emoji display setting.",
                self.log_prefix(),
            )
            return False

    @dataclass(frozen=True)
    class _Data:
        guild_id: int
        channel: int | None
        message: int | None
        title: str | None
        description: str | None
        show_lock_emojis: bool

        @property
        def has_channel(self) -> bool:
            """Whether this record has a channel assigned."""
            return self.channel is not None

        @property
        def has_message(self) -> bool:
            """Whether this record has a message assigned."""
            return self.message is not None

        @property
        def has_title(self) -> bool:
            """Whether this record has a non-empty title."""
            return self.title is not None and self.title != ""

        @property
        def has_description(self) -> bool:
            """Whether this record has a non-empty description."""
            return self.description is not None and self.description != ""

    type Record = _Data | None
    type Records = tuple[_Data, ...] | None

    @staticmethod
    def _record(guild_id: int, record: typing.Any) -> _Data:
        return RegistrationSettingsRepository._Data(
            guild_id=guild_id,
            channel=record["Channel"],
            message=record["Message"],
            title=record["Title"],
            description=record["Description"],
            show_lock_emojis=bool(record["ShowLockEmojis"]),
        )

    async def get_all(self, *, guild: discord.Guild) -> Records:
        """Return every configured WZ registration for a guild."""
        try:
            async with self.session_factory() as session:
                rows = (
                    await session.scalars(
                        select(RegistrationSettings)
                        .where(RegistrationSettings.guild == guild.id)
                        .order_by(RegistrationSettings.channel)
                    )
                ).all()
            return (
                tuple(
                    self._Data(
                        guild_id=row.guild,
                        channel=row.channel,
                        message=row.message,
                        title=row.title,
                        description=row.description,
                        show_lock_emojis=bool(row.show_lock_emojis),
                    )
                    for row in rows
                )
                or None
            )
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to list WZ registrations.", self.log_prefix(guild)
            )
            return None

    async def get(
        self, *, guild: discord.Guild, channel_id: int | None = None
    ) -> Record:
        """Retrieve one registration configuration for a guild.

        Args:
            guild: Guild whose configuration should be retrieved.
            channel_id: Optional registration channel identifier.

        Returns:
            The matching record, or ``None`` if unavailable.
        """
        try:
            statement = select(RegistrationSettings).where(
                RegistrationSettings.guild == guild.id
            )
            if channel_id is not None:
                statement = statement.where(RegistrationSettings.channel == channel_id)
            async with self.session_factory() as session:
                records = (await session.scalars(statement)).all()
            if len(records) > 1:
                raise ValueError(
                    "A channel ID is required when a guild has multiple WZ registrations."
                )
            record = records[0] if records else None
            if record is None:
                return None

            return self._Data(
                guild_id=record.guild,
                channel=record.channel,
                message=record.message,
                title=record.title,
                description=record.description,
                show_lock_emojis=bool(record.show_lock_emojis),
            )
        except (SQLAlchemyError, ValueError) as e:
            _logger.exception(
                f"{self.log_prefix(guild)} Failed to get WZ registration: {e}"
            )
            return None

    async def upsert(
        self,
        *,
        guild: discord.Guild,
        channel_id: int,
        message_id: int | None = None,
        title: str | None = None,
        description: str | None = None,
        show_lock_emojis: bool | None = None,
    ) -> bool:
        """Insert or update registration settings for a channel.

        Args:
            guild: Guild that owns the configuration.
            channel_id: Registration channel identifier.
            message_id: Optional overview message identifier.
            title: Optional overview title.
            description: Optional overview description.
            show_lock_emojis: Whether lock emojis should appear in registration lists.

        Returns:
            Whether the database write succeeded.
        """
        try:
            async with transaction(self.session_factory) as session:
                record = await session.get(RegistrationSettings, (guild.id, channel_id))
                if record is None:
                    record = RegistrationSettings(
                        guild=guild.id,
                        channel=channel_id,
                    )
                    session.add(record)
                if message_id is not None:
                    record.message = message_id
                if title is not None:
                    record.title = title
                if description is not None:
                    record.description = description
                if show_lock_emojis is not None:
                    record.show_lock_emojis = int(show_lock_emojis)
            _logger.debug(
                "%s Registration upserted for channel %s.",
                self.log_prefix(guild),
                channel_id,
            )
            return True
        except SQLAlchemyError as e:
            _logger.exception(
                f"{self.log_prefix(guild)} Failed to upsert WZ registration "
                f"for channel {channel_id}: {e}"
            )
            return False

    async def create(self, *, guild: discord.Guild, channel_id: int) -> bool:
        """Create a registration only if the guild/channel pair is unused."""
        try:
            async with self._write_lock:
                async with transaction(self.session_factory) as session:
                    if (
                        await session.get(RegistrationSettings, (guild.id, channel_id))
                        is not None
                    ):
                        return False
                    session.add(
                        RegistrationSettings(
                            guild=guild.id,
                            channel=channel_id,
                        )
                    )
            created = True
            if created:
                _logger.debug(
                    "%s Created registration for channel %s.",
                    self.log_prefix(guild),
                    channel_id,
                )
            return created
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to create registration for channel %s.",
                self.log_prefix(guild),
                channel_id,
            )
            return False

    async def remove(
        self, *, guild: discord.Guild, channel_id: int | None = None
    ) -> bool:
        """Remove one channel configuration or all configurations for a guild."""
        try:
            async with transaction(self.session_factory) as session:
                statement = delete(RegistrationSettings).where(
                    RegistrationSettings.guild == guild.id
                )
                if channel_id is not None:
                    statement = statement.where(
                        RegistrationSettings.channel == channel_id
                    )
                await session.execute(statement)
            _logger.debug("%s Removed registration records.", self.log_prefix(guild))
            return True
        except SQLAlchemyError as e:
            _logger.exception(
                f"{self.log_prefix(guild)} Failed to remove WZ registration records: {e}"
            )
            return False
