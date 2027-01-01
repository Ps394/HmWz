"""ORM persistence for registration snapshot message identifiers."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import discord
from sqlalchemy import delete
from sqlalchemy.exc import SQLAlchemyError

from ..models.persistence import RegistrationSnapshotMessage
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction
from hmwz.client.snapshots.contracts import SnapshotMessageReference

_logger = logging.getLogger(__name__)


class RegistrationSnapshotMessageRepository(SessionRepository):
    """Store snapshot message IDs by source and destination channel."""

    table_name = "registration_snapshot_messages"
    model_type = RegistrationSnapshotMessage

    @dataclass(frozen=True)
    class _Data(SnapshotMessageReference):
        message_id: int

    @property
    def table(self) -> str:
        """Return the legacy schema definition for compatibility."""
        return """
        CREATE TABLE IF NOT EXISTS registration_snapshot_messages (
            guild INTEGER NOT NULL,
            source_channel INTEGER NOT NULL,
            destination_channel INTEGER NOT NULL,
            message INTEGER NOT NULL,
            PRIMARY KEY (guild, source_channel, destination_channel)
        ) WITHOUT ROWID
        """

    async def get(
        self,
        *,
        guild: discord.Guild,
        source_channel_id: int,
        destination_channel_id: int,
    ) -> _Data | None:
        """Return one stored snapshot message identifier."""
        try:
            async with self.session_factory() as session:
                row = await session.get(
                    RegistrationSnapshotMessage,
                    (guild.id, source_channel_id, destination_channel_id),
                )
            return self._Data(row.message) if row is not None else None
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to get snapshot message for channel %s.",
                self.log_prefix(guild),
                source_channel_id,
            )
            return None

    async def set(
        self,
        *,
        guild: discord.Guild,
        source_channel_id: int,
        destination_channel_id: int,
        message_id: int,
    ) -> bool:
        """Insert or update one snapshot message identifier."""
        key = (guild.id, source_channel_id, destination_channel_id)
        try:
            async with transaction(self.session_factory) as session:
                row = await session.get(RegistrationSnapshotMessage, key)
                if row is None:
                    session.add(
                        RegistrationSnapshotMessage(
                            guild=guild.id,
                            source_channel=source_channel_id,
                            destination_channel=destination_channel_id,
                            message=message_id,
                        )
                    )
                else:
                    row.message = message_id
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to store snapshot message for channel %s.",
                self.log_prefix(guild),
                source_channel_id,
            )
            return False

    async def remove(
        self,
        *,
        guild: discord.Guild,
        source_channel_id: int,
        destination_channel_id: int,
    ) -> bool:
        """Remove one snapshot message identifier."""
        try:
            async with transaction(self.session_factory) as session:
                await session.execute(
                    delete(RegistrationSnapshotMessage).where(
                        RegistrationSnapshotMessage.guild == guild.id,
                        RegistrationSnapshotMessage.source_channel == source_channel_id,
                        RegistrationSnapshotMessage.destination_channel
                        == destination_channel_id,
                    )
                )
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to remove snapshot message for channel %s.",
                self.log_prefix(guild),
                source_channel_id,
            )
            return False

    async def remove_guild(self, *, guild: discord.Guild) -> bool:
        """Remove all snapshot message identifiers for a guild."""
        try:
            async with transaction(self.session_factory) as session:
                await session.execute(
                    delete(RegistrationSnapshotMessage).where(
                        RegistrationSnapshotMessage.guild == guild.id
                    )
                )
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to remove snapshot messages.",
                self.log_prefix(guild),
            )
            return False
