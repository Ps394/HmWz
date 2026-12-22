"""Client Discord message and attachment reader for JSON snapshots."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

import discord

from hmwz.utils.loaders import fetch_channel, fetch_message

from .contracts import SnapshotDocument
from .errors import (
    SnapshotConfigurationError,
    SnapshotDownloadError,
    SnapshotPermissionError,
    SnapshotValidationError,
)
from .storage import TemporarySnapshotStore


class DiscordJsonSnapshotReader:
    """Download and validate JSON attachments from configured channels."""

    def __init__(
        self,
        guild: discord.Guild,
        *,
        max_size: int = 10 * 1024 * 1024,
        storage: TemporarySnapshotStore | None = None,
    ) -> None:
        self.guild = guild
        self.max_size = max_size
        self.storage = storage or TemporarySnapshotStore()

    async def read_by_message(
        self, *, channel_id: int, message_id: int
    ) -> SnapshotDocument:
        """Read one matching JSON attachment from a message."""
        documents = await self.read_all_by_message(
            channel_id=channel_id, message_id=message_id
        )
        if len(documents) > 1:
            raise SnapshotValidationError(
                "The message has multiple JSON attachments; selection is ambiguous."
            )
        return documents[0]

    async def read_all_by_message(
        self, *, channel_id: int, message_id: int
    ) -> tuple[SnapshotDocument, ...]:
        """Read all matching JSON attachments from a message."""
        channel = await self._channel(channel_id)
        try:
            message = await fetch_message(channel, message_id, raise_on_error=True)
        except discord.NotFound as error:
            raise SnapshotDownloadError("Snapshot message was not found.") from error
        except discord.Forbidden as error:
            raise SnapshotPermissionError(
                "The bot cannot read the snapshot message."
            ) from error
        if message is None:
            raise SnapshotDownloadError("Snapshot message could not be fetched.")
        return await self._read_message_documents(
            channel_id=channel_id, message=message
        )

    async def read_latest(self, *, channel_id: int) -> SnapshotDocument:
        """Return the newest message containing one supported JSON attachment."""
        channel = await self._channel(channel_id)
        try:
            async for message in channel.history(limit=100):
                if any(
                    self._is_json_filename(attachment.filename)
                    for attachment in message.attachments
                ):
                    return await self._read_message(
                        channel_id=channel_id, message=message
                    )
        except discord.Forbidden as error:
            raise SnapshotPermissionError(
                "The bot cannot read the snapshot channel history."
            ) from error
        except discord.HTTPException as error:
            raise SnapshotDownloadError(
                "Discord failed while reading snapshot history.",
                retryable=error.status == 429,
            ) from error
        raise SnapshotValidationError(
            "The channel contains no supported JSON attachment."
        )

    async def _channel(self, channel_id: int) -> discord.TextChannel | discord.Thread:
        channel = await fetch_channel(self.guild, channel_id)
        if not isinstance(channel, (discord.TextChannel, discord.Thread)):
            raise SnapshotConfigurationError(
                f"Snapshot channel {channel_id} is unavailable."
            )
        bot_member = self.guild.me
        if bot_member is None:
            raise SnapshotPermissionError("The bot member is unavailable.")
        permissions = channel.permissions_for(bot_member)
        if not permissions.view_channel or not permissions.read_message_history:
            raise SnapshotPermissionError(
                f"The bot cannot read snapshot channel {channel_id}."
            )
        return channel

    async def _read_message(
        self, *, channel_id: int, message: discord.Message
    ) -> SnapshotDocument:
        documents = await self._read_message_documents(
            channel_id=channel_id, message=message
        )
        if len(documents) > 1:
            raise SnapshotValidationError(
                "The message has multiple JSON attachments; selection is ambiguous."
            )
        return documents[0]

    async def _read_message_documents(
        self, *, channel_id: int, message: discord.Message
    ) -> tuple[SnapshotDocument, ...]:
        attachments = [
            attachment
            for attachment in message.attachments
            if self._is_json_filename(attachment.filename)
        ]
        if not attachments:
            raise SnapshotValidationError("The message has no JSON attachment.")
        return tuple(
            [
                await self._read_attachment(
                    channel_id=channel_id,
                    message=message,
                    attachment=attachment,
                )
                for attachment in attachments
            ]
        )

    async def _read_attachment(
        self,
        *,
        channel_id: int,
        message: discord.Message,
        attachment: discord.Attachment,
    ) -> SnapshotDocument:
        existing = self.storage.find_by_source(
            self.guild.id,
            message_id=message.id,
            attachment_id=attachment.id,
        )
        if existing is not None:
            content = existing.read_bytes()
            return self._build_document(
                channel_id=channel_id,
                message=message,
                attachment=attachment,
                content=content,
            )
        if attachment.size > self.max_size:
            raise SnapshotValidationError(
                f"The snapshot exceeds the {self.max_size}-byte limit."
            )
        try:
            content = await attachment.read()
        except discord.NotFound as error:
            raise SnapshotDownloadError("Snapshot attachment was not found.") from error
        except discord.Forbidden as error:
            raise SnapshotPermissionError(
                "The bot cannot download the snapshot attachment."
            ) from error
        except discord.HTTPException as error:
            raise SnapshotDownloadError(
                "Discord failed to download the snapshot attachment.",
                retryable=error.status == 429,
            ) from error
        digest = hashlib.sha256(content).hexdigest()
        await self.storage.save(
            self.guild.id,
            filename=f"m{message.id}-a{attachment.id}-{digest}-{attachment.filename}",
            content=content,
            message_id=message.id,
            attachment_id=attachment.id,
        )
        return self._build_document(
            channel_id=channel_id,
            message=message,
            attachment=attachment,
            content=content,
        )

    def _build_document(
        self,
        *,
        channel_id: int,
        message: discord.Message,
        attachment: discord.Attachment,
        content: bytes,
    ) -> SnapshotDocument:
        try:
            decoded = json.loads(content.decode("utf-8"))
        except UnicodeDecodeError as error:
            raise SnapshotValidationError(
                "Snapshot attachment is not valid UTF-8."
            ) from error
        except json.JSONDecodeError as error:
            raise SnapshotValidationError(
                "Snapshot attachment is not valid JSON."
            ) from error
        if not isinstance(decoded, dict):
            raise SnapshotValidationError("Snapshot payload must be a JSON object.")
        digest = hashlib.sha256(content).hexdigest()
        return SnapshotDocument(
            source_type="discord",
            source_id=str(message.id),
            guild_id=self.guild.id,
            channel_id=channel_id,
            message_id=message.id,
            attachment_id=attachment.id,
            filename=attachment.filename,
            payload=_validated_mapping(decoded),
            downloaded_at=datetime.now(UTC),
            sha256=digest,
            size=len(content),
        )

    @staticmethod
    def _is_json_filename(filename: str) -> bool:
        suffix = filename.rsplit(".", 1)[-1].lower()
        return "." in filename and suffix == "json"


def _validated_mapping(value: dict[str, Any]) -> Mapping[str, object]:
    return value
