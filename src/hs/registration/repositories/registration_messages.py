"""ORM compatibility persistence for legacy registration-list messages."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import discord
from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError

from ..models.persistence import RegistrationMessage
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

_logger = logging.getLogger(__name__)


class RegistrationMessageRepository(SessionRepository):
    """Store legacy list-message references still used during migration."""

    table_name = "hs_registration_messages"
    model_type = RegistrationMessage

    @property
    def table(self) -> str:
        """Return the legacy schema definition for compatibility."""
        return f"""
        CREATE TABLE IF NOT EXISTS {self.table_name} (
            guild INTEGER,
            channel INTEGER,
            message INTEGER,
            title TEXT,
            text TEXT,
            FOREIGN KEY (guild) REFERENCES servers(guild),
            PRIMARY KEY (guild, message)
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
        """Retrieve legacy messages, optionally filtered by channel."""
        try:
            statement = select(RegistrationMessage).where(
                RegistrationMessage.guild == guild.id
            )
            if channel is not None:
                statement = statement.where(RegistrationMessage.channel == channel)
            async with self.session_factory() as session:
                rows = (await session.scalars(statement)).all()
            return (
                tuple(
                    self._Data(
                        guild_id=row.guild,
                        channel=row.channel,
                        message=row.message,
                        title=row.title,
                        text=row.text,
                    )
                    for row in rows
                    if row.channel is not None
                )
                or None
            )
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to get registration lists.", self.log_prefix(guild)
            )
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
        """Store or update one legacy list message."""
        try:
            async with transaction(self.session_factory) as session:
                row = await session.get(RegistrationMessage, (guild.id, message))
                if row is None:
                    session.add(
                        RegistrationMessage(
                            guild=guild.id,
                            channel=channel,
                            message=message,
                            title=title,
                            text=text,
                        )
                    )
                else:
                    row.channel = channel
                    row.title = title
                    row.text = text
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to store registration list message %s.",
                self.log_prefix(guild),
                message,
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
        """Remove legacy message records matching optional filters."""
        if message is not None and messages:
            raise ValueError("Cannot provide both message and messages filters.")
        try:
            async with transaction(self.session_factory) as session:
                statement = delete(RegistrationMessage).where(
                    RegistrationMessage.guild == guild.id
                )
                if channel is not None:
                    statement = statement.where(RegistrationMessage.channel == channel)
                if message is not None:
                    statement = statement.where(RegistrationMessage.message == message)
                elif messages:
                    statement = statement.where(
                        RegistrationMessage.message.in_(messages)
                    )
                await session.execute(statement)
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to remove registration list messages.",
                self.log_prefix(guild),
            )
            return False
