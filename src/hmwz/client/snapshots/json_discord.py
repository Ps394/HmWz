"""Client-owned Discord delivery backend for JSON snapshots."""

from __future__ import annotations

import io
import json
import logging

import discord

from hmwz.client.resources import DiscordResources, MessageSpec, resources_for
from hmwz.db.repository import SessionRepository
from hmwz.ui.messages import send_message
from hmwz.utils.loaders import fetch_channel

from . import Snapshot
from .contracts import SnapshotMessageStore

_logger = logging.getLogger(__name__)


class DiscordJsonSnapshotExporter:
    """Send snapshots as JSON attachments to Discord channels."""

    def __init__(
        self,
        guild: discord.Guild,
        snapshot_messages: SnapshotMessageStore | None = None,
        resources: DiscordResources | None = None,
    ) -> None:
        self.guild = guild
        self.snapshot_messages = snapshot_messages
        self.resources = resources

    async def export(self, snapshot: Snapshot) -> bool:
        """Serialize and deliver one snapshot as a JSON attachment."""
        channel = await fetch_channel(self.guild, snapshot.destination_channel_id)
        if channel is None:
            _logger.error(
                "%s Snapshot destination channel %s is unavailable.",
                SessionRepository.log_prefix(self.guild),
                snapshot.destination_channel_id,
            )
            return False
        tracks_startup_snapshot = (
            self._is_startup_snapshot(snapshot) and self.snapshot_messages is not None
        )
        if tracks_startup_snapshot and not isinstance(
            channel, (discord.TextChannel, discord.Thread)
        ):
            _logger.error(
                "%s Snapshot destination channel %s does not support messages.",
                SessionRepository.log_prefix(self.guild),
                snapshot.destination_channel_id,
            )
            return False

        data = json.dumps(snapshot.payload, ensure_ascii=False, indent=2).encode(
            "utf-8"
        )
        try:
            if tracks_startup_snapshot:
                if not isinstance(channel, (discord.TextChannel, discord.Thread)):
                    return False
                source_channel_id = snapshot.payload["channel-id"]
                if not isinstance(source_channel_id, int):
                    _logger.error(
                        "%s Startup snapshot %s has no valid source channel ID.",
                        SessionRepository.log_prefix(self.guild),
                        snapshot.filename,
                    )
                    return False
                existing = await self._startup_message(
                    channel,
                    source_channel_id=source_channel_id,
                    destination_channel_id=snapshot.destination_channel_id,
                )

                async def write_message_id(message_id: int | None) -> bool:
                    if self.snapshot_messages is None:
                        return False
                    if message_id is None:
                        return await self.snapshot_messages.remove(
                            guild=self.guild,
                            source_channel_id=source_channel_id,
                            destination_channel_id=snapshot.destination_channel_id,
                        )
                    return await self.snapshot_messages.set(
                        guild=self.guild,
                        source_channel_id=source_channel_id,
                        destination_channel_id=snapshot.destination_channel_id,
                        message_id=message_id,
                    )

                await (self.resources or resources_for(self)).publish_message(
                    key=(
                        f"snapshot:{self.guild.id}:{source_channel_id}:"
                        f"{snapshot.destination_channel_id}"
                    ),
                    target=channel,
                    message_id=existing.id
                    if existing is not None and not isinstance(existing, int)
                    else existing,
                    spec=MessageSpec(attachment=(snapshot.filename, data)),
                    write_id=write_message_id,
                    known_message=existing
                    if not isinstance(existing, int) and existing is not None
                    else None,
                )
                return True

            file = discord.File(io.BytesIO(data), filename=snapshot.filename)
            if await send_message(channel, file=file) is None:
                _logger.error(
                    "%s Failed to send snapshot %s to channel %s.",
                    SessionRepository.log_prefix(self.guild),
                    snapshot.filename,
                    snapshot.destination_channel_id,
                )
                return False
            return True
        except (discord.HTTPException, RuntimeError):
            _logger.exception(
                "%s Failed to send snapshot %s to channel %s.",
                SessionRepository.log_prefix(self.guild),
                snapshot.filename,
                snapshot.destination_channel_id,
            )
            return False

    async def _startup_message(
        self,
        channel: discord.TextChannel | discord.Thread,
        source_channel_id: int,
        destination_channel_id: int,
    ) -> discord.Message | int | None:
        if self.snapshot_messages is None:
            return None
        saved_message = await self.snapshot_messages.get(
            guild=self.guild,
            source_channel_id=source_channel_id,
            destination_channel_id=destination_channel_id,
        )
        if saved_message is not None:
            return saved_message.message_id

        return await self._find_legacy_startup_message(
            channel,
            source_channel_id=source_channel_id,
        )

    async def _find_legacy_startup_message(
        self,
        channel: discord.TextChannel | discord.Thread,
        *,
        source_channel_id: int,
    ) -> discord.Message | None:
        bot_member = self.guild.me
        if bot_member is None:
            return None

        legacy_filenames = {
            f"{module_key}-{source_channel_id}-sync.json" for module_key in ("wz", "qs")
        }
        async for message in channel.history(limit=100):
            if message.author.id != bot_member.id:
                continue
            if any(
                attachment.filename in legacy_filenames
                for attachment in message.attachments
            ):
                return message
        return None

    @staticmethod
    def _is_startup_snapshot(snapshot: Snapshot) -> bool:
        return snapshot.payload.get("type") == "sync"
