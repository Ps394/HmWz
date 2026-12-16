"""Guild-scoped shared snapshot configuration and inbound dispatch."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import discord

from hmwz.db.runtime import DatabaseBackend
from hmwz.modules.module import Module
from hmwz.modules.protocols import MessageModuleProtocol
from hmwz.modules.registry import register

from .discord_reader import DiscordJsonSnapshotReader
from .errors import SnapshotError
from .repositories import SnapshotRepository

_logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from hmwz.client import Client


@register
class SnapshotModule(Module, MessageModuleProtocol):
    """Own centrally configured channels for snapshot transport."""

    module_key = "snapshot"

    def __init__(self, guild: discord.Guild, client: Client) -> None:
        super().__init__(guild, client)
        database = self.database
        if not isinstance(database, DatabaseBackend):
            raise RuntimeError("Snapshot module requires a database.")
        self.database_backend = database
        self.repository = SnapshotRepository(database)
        self.reader = DiscordJsonSnapshotReader(guild)

    async def sync(self, startup: bool = False) -> bool:
        """Create legacy-managed snapshot tables when required."""
        del startup
        if (
            await self.database_backend.is_alembic_managed()
            or not self.database_backend.manages_schema
        ):
            return True
        return await self.repository.ensure_schema()

    async def on_message_create(self, message: discord.Message) -> bool:
        """Acknowledge inbound configured messages for later processor dispatch."""
        if message.guild is None or message.guild.id != self.guild.id:
            return True
        read_channels = await self.repository.list_channels(
            guild=self.guild, direction="read"
        )
        return message.channel.id not in {
            channel.channel for channel in read_channels
        } or not message.attachments or await self._validate_message(message)

    async def _validate_message(self, message: discord.Message) -> bool:
        try:
            await self.reader.read_by_message(
                channel_id=message.channel.id, message_id=message.id
            )
        except (SnapshotError, OSError):
            _logger.exception(
                "%s Snapshot inbound message %s could not be processed.",
                self.guild.name,
                message.id,
            )
            return False
        return True
