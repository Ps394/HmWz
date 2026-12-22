"""Client-level transport and adapter contracts for snapshots."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Literal, Protocol

import discord

SnapshotDirection = Literal["read", "write"]


@dataclass(frozen=True, slots=True)
class SnapshotDocument:
    """Downloaded snapshot plus source metadata without domain interpretation."""

    source_type: str
    source_id: str
    payload: Mapping[str, object]
    guild_id: int
    channel_id: int | None = None
    message_id: int | None = None
    attachment_id: int | None = None
    filename: str | None = None
    downloaded_at: datetime | None = None
    sha256: str | None = None
    size: int | None = None


class SnapshotReader(Protocol):
    """Read snapshots from one transport backend."""

    async def read_by_message(
        self, *, channel_id: int, message_id: int
    ) -> SnapshotDocument:
        """Read and validate a snapshot from one message."""
        ...

    async def read_all_by_message(
        self, *, channel_id: int, message_id: int
    ) -> tuple[SnapshotDocument, ...]:
        """Read and validate all snapshots from one message."""
        ...

    async def read_latest(self, *, channel_id: int) -> SnapshotDocument:
        """Read and validate the latest snapshot in a channel."""
        ...


class SnapshotProcessor(Protocol):
    """Process a transport document in a domain module."""

    async def process(self, document: SnapshotDocument) -> bool:
        """Validate and apply a snapshot document."""
        ...


@dataclass(frozen=True, slots=True)
class SnapshotMessageReference:
    """Persisted Discord identifier for a managed snapshot message."""

    message_id: int


class SnapshotMessageStore(Protocol):
    """Persistence boundary for managed outbound snapshot messages."""

    async def get(
        self,
        *,
        guild: discord.Guild,
        source_channel_id: int,
        destination_channel_id: int,
    ) -> SnapshotMessageReference | None:
        """Return a persisted message identifier."""
        ...

    async def set(
        self,
        *,
        guild: discord.Guild,
        source_channel_id: int,
        destination_channel_id: int,
        message_id: int,
    ) -> bool:
        """Persist a message identifier."""
        ...

    async def remove(
        self,
        *,
        guild: discord.Guild,
        source_channel_id: int,
        destination_channel_id: int,
    ) -> bool:
        """Clear a persisted message identifier."""
        ...


class TemporarySnapshotStorage(Protocol):
    """Temporarily retain a validated snapshot payload."""

    async def save(self, guild_id: int, *, filename: str, content: bytes) -> str:
        """Save content and return its storage path."""
        ...

    async def remove(self, storage_path: str) -> bool:
        """Remove stored content."""
        ...
