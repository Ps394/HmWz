"""Legacy persistence for registration-list messages."""

from __future__ import annotations

import asyncio
import logging
import typing
from dataclasses import dataclass

import discord

from hmwz import sqlite_db

_logger = logging.getLogger(__name__)


class RegistrationMessageRepository(sqlite_db.Base):
    """Deprecated legacy storage for registration-list messages.

    The standalone RegistrationModule stores these messages through OverviewModule.
    This repository remains for compatibility with older WZ/QS module instances.
    """

    table_name = "Registration_Messages"

    def __init__(self, database: sqlite_db.DatabaseBackend):
        super().__init__(database)

    @dataclass(frozen=True)
    class TableCols:
        """Column names used by the legacy message table."""

        Guild: str = "Guild"
        Channel: str = "Channel"
        Message: str = "Message"
        Title: str = "Title"
        Text: str = "Text"

    @property
    def table(self) -> str:
        """Return the SQL statement that creates the legacy message table."""
        return f"""
        CREATE TABLE IF NOT EXISTS {self.table_name} (
            {self.TableCols.Guild} INTEGER,
            {self.TableCols.Channel} INTEGER,
            {self.TableCols.Message} INTEGER,
            {self.TableCols.Title} TEXT,
            {self.TableCols.Text} TEXT,
            FOREIGN KEY ({self.TableCols.Guild}) REFERENCES Servers(Guild),
            PRIMARY KEY ({self.TableCols.Guild}, {self.TableCols.Message})
        ) WITHOUT ROWID
        """

    @dataclass(frozen=True)
    class _Data:
        guild_id: int
        channel: int
        message: int
        title: str | None
        text: str | None

    type Record = _Data | None
    type Records = tuple[_Data, ...] | None

    async def get(self, *, guild: discord.Guild, channel: int | None = None) -> Records:
        """Retrieve legacy registration messages, optionally filtered by channel."""
        try:
            query = f"""
            SELECT
                {self.TableCols.Channel},
                {self.TableCols.Message},
                {self.TableCols.Title},
                {self.TableCols.Text}
            FROM
                {self.table_name}
            WHERE
                {self.TableCols.Guild} = ?
            """
            params: tuple[int, ...] = (guild.id,)
            if channel is not None:
                query += f" AND {self.TableCols.Channel} = ?"
                params += (channel,)
            records = await self.database.fetch_all(query, params)
            if not records:
                return None

            async def resolve_record(
                rec: typing.Any,
            ) -> RegistrationMessageRepository._Data:
                """Convert a database row to a legacy message record."""
                return self._Data(
                    guild_id=guild.id,
                    channel=rec[self.TableCols.Channel],
                    message=rec[self.TableCols.Message],
                    title=rec[self.TableCols.Title],
                    text=rec[self.TableCols.Text],
                )

            out: list[RegistrationMessageRepository._Data] = await asyncio.gather(
                *(resolve_record(rec) for rec in records)
            )
            return tuple(out) if out else None
        except Exception as e:
            _logger.exception(f"{self.log_prefix(guild)} Failed to get WZ lists: {e}")
            return None

    async def add(
        self,
        *,
        guild: discord.Guild,
        channel: int,
        message: int,
        title: str,
        text: str,
    ) -> bool:
        """Store a legacy registration message record.

        Args:
            guild: Guild that owns the message.
            channel: Channel containing the message.
            message: Discord message identifier.
            title: Stored overview title.
            text: Stored overview description.

        Returns:
            Whether the database write succeeded.
        """
        try:
            channel_name = await self.channel_log_name(guild, channel)
            executed = await self.database.execute(
                f"""
                INSERT INTO {self.table_name}
                ({self.TableCols.Guild}, {self.TableCols.Channel}, {self.TableCols.Message}, {self.TableCols.Title}, {self.TableCols.Text})
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT (
                    {self.TableCols.Guild}, {self.TableCols.Message}
                ) DO UPDATE SET
                    {self.TableCols.Channel} = excluded.{self.TableCols.Channel},
                    {self.TableCols.Title} = excluded.{self.TableCols.Title},
                    {self.TableCols.Text} = excluded.{self.TableCols.Text}
                """,
                (guild.id, channel, message, title, text),
            )
            if not executed:
                return False
            _logger.debug(
                f"{self.log_prefix(guild)} Added WZ list message {message} "
                f"in channel {channel_name}."
            )
            return True
        except Exception as e:
            _logger.exception(
                f"{self.log_prefix(guild)} Failed to add WZ list message {message}: {e}"
            )
            return False

    async def remove(
        self,
        *,
        guild: discord.Guild,
        message: int | None = None,
        messages: list[int] | None = None,
        channel: int | None = None,
    ) -> bool:
        """Remove legacy message records matching the supplied filters.

        Args:
            guild: Guild whose records should be removed.
            message: Optional message identifier to remove.
            messages: Optional message identifiers to remove.
            channel: Optional channel identifier to filter by.

        Returns:
            Whether the database write succeeded.

        Raises:
            ValueError: If both ``message`` and ``messages`` are provided.
        """
        target = "lists"
        try:
            if message is not None and messages:
                raise ValueError("Cannot provide both message and messages filters.")

            query = f"DELETE FROM {self.table_name} WHERE {self.TableCols.Guild} = ?"
            params: list[typing.Any] = [guild.id]

            if channel is not None:
                query += f" AND {self.TableCols.Channel} = ?"
                params.append(channel)
            if message is not None:
                query += f" AND {self.TableCols.Message} = ?"
                params.append(message)
                target = f"message {message}"
            elif messages:
                placeholders = ",".join("?" for _ in messages)
                query += f" AND {self.TableCols.Message} IN ({placeholders})"
                params.extend(messages)
                target = f"messages {messages}"
            else:
                target = "all list messages"

            if not await self.database.execute(query, tuple(params)):
                return False
            _logger.debug(f"{self.log_prefix(guild)} Removed WZ {target}.")
            return True
        except Exception as e:
            _logger.exception(
                f"{self.log_prefix(guild)} Failed to remove WZ {target}: {e}"
            )
            return False
