"""Guild-scoped shared snapshot configuration and inbound dispatch."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import discord

from hmwz.db.runtime import DatabaseBackend
from .discord_reader import DiscordJsonSnapshotReader
from .errors import SnapshotError
from .processing import SnapshotProcessing
from .repositories import SnapshotRepository
from .registries import SnapshotProcessorRegistry

_logger = logging.getLogger(__name__)
_STARTUP_LOOKBACK = timedelta(hours=4)

if TYPE_CHECKING:
    from hmwz.client import Client


class SnapshotService:
    """Client-owned guild service for snapshot transport and processing."""

    def __init__(self, guild: discord.Guild, client: Client) -> None:
        self.guild = guild
        self.client = client
        database = getattr(client, "_database", None)
        if not isinstance(database, DatabaseBackend):
            raise RuntimeError("Snapshot service requires a database.")
        self.database_backend = database
        self.repository = SnapshotRepository(database)
        self.reader = DiscordJsonSnapshotReader(guild)
        self.processor_registry = SnapshotProcessorRegistry()
        self.processing = SnapshotProcessing(self.processor_registry)

    async def sync(self, startup: bool = False) -> bool:
        """Create legacy-managed snapshot tables when required."""
        del startup
        if (
            await self.database_backend.is_alembic_managed()
            or not self.database_backend.manages_schema
        ):
            return True
        return await self.repository.ensure_schema()

    async def ensure(self) -> bool:
        """Create temporary storage, purge expired downloads, and process the startup window."""
        self.reader.storage.ensure_root(self.guild.id)
        await self.reader.storage.purge_expired()
        success = True
        cutoff = datetime.now(UTC) - _STARTUP_LOOKBACK
        read_channels = await self.repository.list_channels(
            guild=self.guild, direction="read"
        )
        for channel_record in read_channels:
            channel = self.guild.get_channel_or_thread(channel_record.channel)
            if not isinstance(channel, (discord.TextChannel, discord.Thread)):
                continue
            try:
                async for message in channel.history(limit=100):
                    created_at = getattr(message, "created_at", None)
                    if created_at is not None and created_at < cutoff:
                        break
                    if not message.attachments:
                        continue
                    if await self._validate_message(message) is False:
                        success = False
            except discord.HTTPException:
                _logger.exception(
                    "%s Failed to catch up snapshot channel %s.",
                    self.guild.name,
                    channel_record.channel,
                )
                success = False
        return success

    async def on_message_create(self, message: discord.Message) -> bool:
        """Acknowledge inbound configured messages for later processor dispatch."""
        if message.guild is None or message.guild.id != self.guild.id:
            return True
        read_channels = await self.repository.list_channels(
            guild=self.guild, direction="read"
        )
        return (
            message.channel.id not in {channel.channel for channel in read_channels}
            or not message.attachments
            or await self._validate_message(message)
        )

    async def _validate_message(self, message: discord.Message) -> bool:
        try:
            documents = await self.reader.read_all_by_message(
                channel_id=message.channel.id, message_id=message.id
            )
            success = True
            for document in documents:
                if not await self.processing.process(document):
                    success = False
            return success
        except (SnapshotError, OSError):
            _logger.exception(
                "%s Snapshot inbound message %s could not be processed.",
                self.guild.name,
                message.id,
            )
            return False
