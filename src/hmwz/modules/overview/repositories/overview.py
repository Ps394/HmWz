"""ORM persistence for overview message state."""

from __future__ import annotations

import json
import logging
from typing import cast

import discord
from sqlalchemy import Table, delete, select, update
from sqlalchemy.exc import SQLAlchemyError

from hmwz.db.models import Overview as OverviewRecord
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction
from hmwz.modules.overview.models import Overview, OverviewButton

_logger = logging.getLogger(__name__)


class OverviewRepository(SessionRepository):
    """Store overview content and Discord message identifiers."""

    table_name = "Module_Overviews"
    model_type = OverviewRecord

    @property
    def table(self) -> str:
        """Return the legacy schema definition for compatibility."""
        return f"""
        CREATE TABLE IF NOT EXISTS {self.table_name} (
            Guild INTEGER NOT NULL,
            OverviewId TEXT NOT NULL,
            Channel INTEGER NOT NULL,
            Message INTEGER,
            Title TEXT NOT NULL,
            Description TEXT NOT NULL,
            Buttons TEXT NOT NULL DEFAULT '[]',
            PRIMARY KEY (Guild, OverviewId)
        ) WITHOUT ROWID
        """

    async def ensure_schema(self) -> bool:
        """Create the overview table."""
        try:
            async with self.engine.begin() as connection:
                await connection.run_sync(
                    lambda sync: cast(Table, OverviewRecord.__table__).create(
                        sync, checkfirst=True
                    )
                )
            return True
        except SQLAlchemyError:
            _logger.exception("Failed to ensure the overview schema.")
            return False

    async def get(self, *, guild: discord.Guild, overview_id: str) -> Overview | None:
        """Return one overview, if it exists."""
        async with self.session_factory() as session:
            row = await session.get(OverviewRecord, (guild.id, overview_id))
        return self._to_model(row) if row is not None else None

    async def get_all(self, *, guild: discord.Guild) -> tuple[Overview, ...]:
        """Return every overview owned by a guild."""
        async with self.session_factory() as session:
            rows = (
                await session.scalars(
                    select(OverviewRecord)
                    .where(OverviewRecord.guild == guild.id)
                    .order_by(OverviewRecord.overview_id)
                )
            ).all()
        return tuple(self._to_model(row) for row in rows)

    async def save(self, overview: Overview) -> bool:
        """Insert or replace overview content."""
        buttons = json.dumps(
            [
                {
                    "button_id": button.button_id,
                    "label": button.label,
                    "style": button.style.value,
                    "row": button.row,
                }
                for button in overview.buttons
            ],
            separators=(",", ":"),
        )
        try:
            async with transaction(self.session_factory) as session:
                record = await session.get(
                    OverviewRecord, (overview.guild_id, overview.overview_id)
                )
                if record is None:
                    record = OverviewRecord(
                        guild=overview.guild_id,
                        overview_id=overview.overview_id,
                        channel=overview.channel_id,
                        message=overview.message_id,
                        title=overview.title,
                        description=overview.description,
                        buttons=buttons,
                    )
                    session.add(record)
                else:
                    record.channel = overview.channel_id
                    record.message = overview.message_id
                    record.title = overview.title
                    record.description = overview.description
                    record.buttons = buttons
            return True
        except SQLAlchemyError:
            _logger.exception("Failed to save overview %s.", overview.overview_id)
            return False

    async def set_message(
        self,
        *,
        guild: discord.Guild,
        overview_id: str,
        message_id: int | None,
    ) -> bool:
        """Update the Discord message identifier for one overview."""
        try:
            async with transaction(self.session_factory) as session:
                await session.execute(
                    update(OverviewRecord)
                    .where(
                        OverviewRecord.guild == guild.id,
                        OverviewRecord.overview_id == overview_id,
                    )
                    .values(message=message_id)
                )
            return True
        except SQLAlchemyError:
            _logger.exception("Failed to update overview %s.", overview_id)
            return False

    async def remove(self, *, guild: discord.Guild, overview_id: str) -> bool:
        """Remove one overview record."""
        try:
            async with transaction(self.session_factory) as session:
                await session.execute(
                    delete(OverviewRecord).where(
                        OverviewRecord.guild == guild.id,
                        OverviewRecord.overview_id == overview_id,
                    )
                )
            return True
        except SQLAlchemyError:
            _logger.exception("Failed to remove overview %s.", overview_id)
            return False

    async def remove_guild(self, *, guild: discord.Guild) -> bool:
        """Remove all overview records owned by a guild."""
        try:
            async with transaction(self.session_factory) as session:
                await session.execute(
                    delete(OverviewRecord).where(OverviewRecord.guild == guild.id)
                )
            return True
        except SQLAlchemyError:
            _logger.exception("Failed to remove overviews for guild %s.", guild.id)
            return False

    @staticmethod
    def _to_model(row: OverviewRecord) -> Overview:
        buttons = tuple(
            OverviewButton(
                button_id=item["button_id"],
                label=item["label"],
                style=discord.ButtonStyle(item["style"]),
                row=item["row"],
            )
            for item in json.loads(row.buttons)
        )
        return Overview(
            guild_id=row.guild,
            overview_id=row.overview_id,
            channel_id=row.channel,
            message_id=row.message,
            title=row.title,
            description=row.description,
            buttons=buttons,
        )
