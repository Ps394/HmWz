from __future__ import annotations

import json
import asyncio
import logging
from decimal import Decimal, InvalidOperation
from typing import cast

import discord
from sqlalchemy import delete, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

from ..models import (
    DonationChannel,
    DonationInputMode,
    DonationRank,
    DonationRecord,
    DonationSummary,
    DonationType,
)
from ..models.persistence import (
    Donation as DonationEntry,
    DonationChannel as DonationChannelRecord,
    DonationType as DonationTypeRecord,
)

_logger = logging.getLogger(__name__)


class FsRepository(SessionRepository):
    """Stores channel setup and donation entries."""

    channel_table_name = "hs_fs_channels"
    type_table_name = "hs_fs_donation_types"
    entry_table_name = "hs_fs_donations"
    model_type = DonationChannelRecord

    def __init__(self, database: object) -> None:
        super().__init__(database)
        self._donation_lock = asyncio.Lock()

    @property
    def tables(self) -> tuple[str, ...]:
        """Return all schema statements required by the donation module."""
        return (
            f"""
            CREATE TABLE IF NOT EXISTS {self.channel_table_name} (
                guild INTEGER NOT NULL,
                channel INTEGER NOT NULL,
                message INTEGER,
                ranking_message INTEGER,
                summary_message INTEGER,
                title TEXT NOT NULL DEFAULT 'Donations',
                description TEXT NOT NULL DEFAULT '',
                recent_limit INTEGER NOT NULL DEFAULT 20,
                show_ranking INTEGER NOT NULL DEFAULT 0,
                current_cycle INTEGER NOT NULL DEFAULT 1,
                timezone TEXT NOT NULL DEFAULT 'UTC',
                show_donations INTEGER NOT NULL DEFAULT 1,
                donations_enabled INTEGER NOT NULL DEFAULT 1,
                export_channel INTEGER,
                ranking_channel INTEGER,
                PRIMARY KEY (guild, channel)
            ) WITHOUT ROWID
            """,
            f"""
            CREATE TABLE IF NOT EXISTS {self.type_table_name} (
                guild INTEGER NOT NULL,
                channel INTEGER NOT NULL,
                name TEXT NOT NULL,
                unit TEXT NOT NULL,
                input_mode TEXT NOT NULL,
                choices TEXT NOT NULL DEFAULT '[]',
                PRIMARY KEY (guild, channel)
            ) WITHOUT ROWID
            """,
            f"""
            CREATE TABLE IF NOT EXISTS {self.entry_table_name} (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild INTEGER NOT NULL,
                channel INTEGER NOT NULL,
                member INTEGER NOT NULL,
                member_name TEXT NOT NULL DEFAULT '',
                member_display_name TEXT NOT NULL DEFAULT '',
                type_name TEXT NOT NULL,
                amount TEXT NOT NULL,
                unit TEXT NOT NULL,
                cycle INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """,
            f"""
            CREATE INDEX IF NOT EXISTS IX_Fs_Donations_Guild_Channel
            ON {self.entry_table_name} (guild, channel, id DESC)
            """,
        )

    async def ensure_schema(self) -> bool:
        """Create the schema and add columns required by earlier releases."""
        for statement in self.tables:
            if not await self.database.execute(statement):
                _logger.error("Failed to create donation schema.")
                return False

        schema_ready = (
            await self.ensure_columns_for(
                self.channel_table_name,
                (
                    ("ranking_message", "INTEGER"),
                    ("summary_message", "INTEGER"),
                    ("title", "TEXT NOT NULL DEFAULT 'Donations'"),
                    ("description", "TEXT NOT NULL DEFAULT ''"),
                    ("recent_limit", "INTEGER NOT NULL DEFAULT 20"),
                    ("show_ranking", "INTEGER NOT NULL DEFAULT 0"),
                    ("current_cycle", "INTEGER NOT NULL DEFAULT 1"),
                    ("timezone", "TEXT NOT NULL DEFAULT 'UTC'"),
                    ("show_donations", "INTEGER NOT NULL DEFAULT 1"),
                    ("donations_enabled", "INTEGER NOT NULL DEFAULT 1"),
                    ("export_channel", "INTEGER"),
                    ("ranking_channel", "INTEGER"),
                ),
            )
            and await self.ensure_columns_for(
                self.entry_table_name,
                (
                    ("unit", "TEXT"),
                    ("cycle", "INTEGER NOT NULL DEFAULT 1"),
                    ("member_display_name", "TEXT NOT NULL DEFAULT ''"),
                ),
            )
            and await self.database.execute(
                f"UPDATE {self.entry_table_name} "
                f"SET unit = type_name WHERE unit IS NULL"
            )
        )
        if not schema_ready:
            return False
        return await self.database.execute(
            f"""
            CREATE INDEX IF NOT EXISTS IX_Fs_Donations_Guild_Channel_Cycle
            ON {self.entry_table_name} (guild, channel, cycle, id DESC)
            """
        )

    async def ensure_columns_for(
        self, table_name: str, columns: tuple[tuple[str, str], ...]
    ) -> bool:
        """Add schema columns without dropping previously stored donations."""
        rows = await self.database.fetch_all(f'PRAGMA table_info("{table_name}")')
        existing = {row["name"] for row in rows}
        for name, definition in columns:
            if name not in existing and not await self.database.execute(
                f'ALTER TABLE "{table_name}" ADD COLUMN "{name}" {definition}'
            ):
                _logger.error(
                    "Failed to add %s to donation table %s.", name, table_name
                )
                return False
        return True

    async def configure_channel(
        self,
        *,
        connection: AsyncSession | None = None,
        guild: discord.Guild,
        channel_id: int,
        title: str,
        description: str,
        recent_limit: int = 20,
        show_ranking: bool = False,
        timezone_name: str = "UTC",
        show_donations: bool = True,
        donations_enabled: bool = True,
        export_channel_id: int | None = None,
        ranking_channel_id: int | None = None,
    ) -> bool:
        """Create or update the channel's donation-system settings."""
        if not 1 <= recent_limit <= 20:
            _logger.error("Donation recent limit must be between 1 and 20.")
            return False

        async def save(session: AsyncSession) -> None:
            row = await session.get(DonationChannelRecord, (guild.id, channel_id))
            if row is None:
                row = DonationChannelRecord(guild=guild.id, channel=channel_id)
                session.add(row)
            row.title = title
            row.description = description
            row.recent_limit = recent_limit
            row.show_ranking = int(show_ranking)
            row.timezone = timezone_name
            row.show_donations = int(show_donations)
            row.donations_enabled = int(donations_enabled)
            row.export_channel = export_channel_id
            row.ranking_channel = ranking_channel_id

        try:
            if connection is not None:
                await save(connection)
            else:
                async with transaction(self.session_factory) as session:
                    await save(session)
            return True
        except SQLAlchemyError:
            if connection is not None:
                raise
            _logger.exception(
                "%s Failed to configure donation channel %s.",
                self.log_prefix(guild),
                channel_id,
            )
            return False

    async def configure_type(
        self,
        *,
        connection: AsyncSession | None = None,
        guild: discord.Guild,
        channel_id: int,
        donation_type: DonationType,
    ) -> bool:
        """Set the channel's only donation unit and its entry options."""

        async def save(session: AsyncSession) -> None:
            row = await session.get(DonationTypeRecord, (guild.id, channel_id))
            if row is None:
                row = DonationTypeRecord(guild=guild.id, channel=channel_id)
                session.add(row)
            row.name = donation_type.name
            row.unit = donation_type.unit
            row.input_mode = donation_type.input_mode
            row.choices = json.dumps(donation_type.choices, ensure_ascii=False)

        try:
            if connection is not None:
                await save(connection)
            else:
                async with transaction(self.session_factory) as session:
                    await save(session)
            return True
        except SQLAlchemyError:
            if connection is not None:
                raise
            _logger.exception(
                "%s Failed to configure donation type in channel %s.",
                self.log_prefix(guild),
                channel_id,
            )
            return False

    async def get_channels(self, *, guild: discord.Guild) -> tuple[int, ...]:
        """Return channels with complete donation configuration."""
        try:
            async with self.session_factory() as session:
                values = (
                    await session.scalars(
                        select(DonationChannelRecord.channel)
                        .join(
                            DonationTypeRecord,
                            (DonationChannelRecord.guild == DonationTypeRecord.guild)
                            & (
                                DonationChannelRecord.channel
                                == DonationTypeRecord.channel
                            ),
                        )
                        .where(DonationChannelRecord.guild == guild.id)
                        .order_by(DonationChannelRecord.channel)
                    )
                ).all()
            return tuple(values)
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to list donation channels.", self.log_prefix(guild)
            )
            return ()

    _CHANNEL_COLUMNS = """
                    channel, message, ranking_message, summary_message, title,
                    description, recent_limit, show_ranking, current_cycle, timezone,
                    show_donations, donations_enabled, export_channel, ranking_channel
    """

    def _row_to_channel(self, row: DonationChannelRecord) -> DonationChannel:
        """Map a channel settings row onto the immutable configuration model."""
        return DonationChannel(
            channel_id=row.channel,
            overview_message_id=row.message,
            ranking_message_id=row.ranking_message,
            history_message_id=row.summary_message,
            title=row.title,
            description=row.description,
            recent_limit=row.recent_limit,
            show_ranking=bool(row.show_ranking),
            current_cycle=row.current_cycle,
            show_donations=bool(row.show_donations),
            donations_enabled=bool(row.donations_enabled),
            export_channel_id=row.export_channel,
            ranking_channel_id=row.ranking_channel,
        )

    async def get_channel(
        self, *, guild: discord.Guild, channel_id: int
    ) -> DonationChannel | None:
        """Return a channel's persistent overview settings."""
        try:
            async with self.session_factory() as session:
                row = await session.get(DonationChannelRecord, (guild.id, channel_id))
            if row is None:
                return None
            return self._row_to_channel(row)
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to load donation channel %s.",
                self.log_prefix(guild),
                channel_id,
            )
            return None

    async def set_message(
        self,
        *,
        guild: discord.Guild,
        channel_id: int,
        message_id: int | None,
        ranking: bool = False,
        history: bool = False,
    ) -> bool:
        """Save or clear one of the channel's public message IDs."""
        if ranking and history:
            raise ValueError("A donation message cannot be both ranking and history.")
        try:
            async with transaction(self.session_factory) as session:
                values = (
                    {"ranking_message": message_id}
                    if ranking
                    else {"summary_message": message_id}
                    if history
                    else {"message": message_id}
                )
                await session.execute(
                    update(DonationChannelRecord)
                    .where(
                        DonationChannelRecord.guild == guild.id,
                        DonationChannelRecord.channel == channel_id,
                    )
                    .values(**values)
                )
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to store donation message for channel %s.",
                self.log_prefix(guild),
                channel_id,
            )
            return False

    async def get_type(
        self, *, guild: discord.Guild, channel_id: int
    ) -> DonationType | None:
        """Return the one configured donation type for a channel."""
        try:
            async with self.session_factory() as session:
                row = await session.get(DonationTypeRecord, (guild.id, channel_id))
            if row is None:
                return None
            return DonationType(
                name=row.name,
                unit=row.unit,
                input_mode=cast(DonationInputMode, row.input_mode),
                choices=tuple(json.loads(row.choices)),
            )
        except (ValueError, TypeError, json.JSONDecodeError):
            _logger.exception(
                "%s Invalid donation configuration in channel %s.",
                self.log_prefix(guild),
                channel_id,
            )
            return None

    async def add_donation(
        self,
        *,
        guild: discord.Guild,
        channel_id: int,
        member: discord.Member,
        donation_type: DonationType,
        amount: Decimal,
        cycle: int = 1,
    ) -> bool:
        """Serialize validation and writes so simultaneous donations cannot overshoot."""
        async with self._donation_lock:
            return await self._add_donation(
                guild=guild,
                channel_id=channel_id,
                member=member,
                donation_type=donation_type,
                amount=amount,
                cycle=cycle,
            )

    async def _add_donation(
        self,
        *,
        guild: discord.Guild,
        channel_id: int,
        member: discord.Member,
        donation_type: DonationType,
        amount: Decimal,
        cycle: int,
    ) -> bool:
        """Persist a numeric donation and its optional time reduction."""
        if not amount.is_finite() or amount <= 0 or cycle < 1:
            return False
        configuration = await self.get_channel(guild=guild, channel_id=channel_id)
        if (
            configuration is None
            or configuration.current_cycle != cycle
            or not configuration.donations_enabled
        ):
            return False
        try:
            async with transaction(self.session_factory) as session:
                session.add(
                    DonationEntry(
                        guild=guild.id,
                        channel=channel_id,
                        member=member.id,
                        member_name=member.display_name,
                        type_name=donation_type.name,
                        amount=str(amount),
                        unit=donation_type.unit,
                        cycle=cycle,
                    )
                )
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to save donation for member %s in channel %s.",
                self.log_prefix(guild),
                member.id,
                channel_id,
            )
            return False

    async def get_donations(
        self,
        *,
        guild: discord.Guild,
        channel_id: int,
        limit: int | None = 20,
        cycle: int | None = None,
    ) -> tuple[DonationRecord, ...]:
        """Return donations in a channel, optionally limiting the result count."""
        records = await self._get_donations(
            guild=guild,
            channel_id=channel_id,
            limit=limit,
            cycle=cycle,
        )
        return records or ()

    async def get_donations_for_export(
        self,
        *,
        guild: discord.Guild,
        channel_id: int,
        cycle: int | None = None,
    ) -> tuple[DonationRecord, ...] | None:
        """Return the all-time history (or one cycle), preserving failures as None."""
        return await self._get_donations(
            guild=guild,
            channel_id=channel_id,
            limit=None,
            cycle=cycle,
        )

    async def _get_donations(
        self,
        *,
        guild: discord.Guild,
        channel_id: int,
        limit: int | None,
        cycle: int | None,
    ) -> tuple[DonationRecord, ...] | None:
        try:
            statement = (
                select(DonationEntry)
                .where(
                    DonationEntry.guild == guild.id,
                    DonationEntry.channel == channel_id,
                )
                .order_by(DonationEntry.id.desc())
            )
            if cycle is not None:
                statement = statement.where(DonationEntry.cycle == cycle)
            if limit is not None:
                statement = statement.limit(limit)
            async with self.session_factory() as session:
                rows = (await session.scalars(statement)).all()
            records: list[DonationRecord] = []
            for row in rows:
                try:
                    amount = Decimal(row.amount)
                except InvalidOperation:
                    _logger.warning(
                        "%s Skipping invalid legacy donation amount in channel %s.",
                        self.log_prefix(guild),
                        channel_id,
                    )
                    continue
                if not amount.is_finite():
                    _logger.warning(
                        "%s Skipping non-finite donation amount in channel %s.",
                        self.log_prefix(guild),
                        channel_id,
                    )
                    continue
                records.append(
                    DonationRecord(
                        member_id=row.member,
                        member_name=row.member_name,
                        amount=amount,
                        unit=row.unit,
                        created_at=row.created_at,
                        cycle=row.cycle,
                    )
                )
            return tuple(records)
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to list donations in channel %s.",
                self.log_prefix(guild),
                channel_id,
            )
            return None

    async def get_summary(
        self,
        *,
        guild: discord.Guild,
        channel_id: int,
        cycle: int | None = None,
    ) -> DonationSummary | None:
        """Return the donation count for a cycle or all-time history."""
        try:
            statement = select(DonationEntry.id).where(
                DonationEntry.guild == guild.id,
                DonationEntry.channel == channel_id,
            )
            if cycle is not None:
                statement = statement.where(DonationEntry.cycle == cycle)
            async with self.session_factory() as session:
                rows = (await session.scalars(statement)).all()
            return DonationSummary(donation_count=len(rows))
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to summarize donations in channel %s.",
                self.log_prefix(guild),
                channel_id,
            )
            return None

    async def get_ranking(
        self,
        *,
        guild: discord.Guild,
        channel_id: int,
        unit: str,
        limit: int = 10,
    ) -> tuple[DonationRank, ...]:
        """Aggregate donors across every cycle for the channel's single unit."""
        try:
            async with self.session_factory() as session:
                rows = (
                    await session.scalars(
                        select(DonationEntry).where(
                            DonationEntry.guild == guild.id,
                            DonationEntry.channel == channel_id,
                            DonationEntry.unit == unit,
                        )
                    )
                ).all()
            totals: dict[int, tuple[str, Decimal, int]] = {}
            for row in rows:
                member_id = row.member
                name, total, count = totals.get(
                    member_id, (row.member_name, Decimal(0), 0)
                )
                try:
                    amount = Decimal(row.amount)
                except InvalidOperation:
                    _logger.warning(
                        "%s Skipping invalid amount in donation ranking for channel %s.",
                        self.log_prefix(guild),
                        channel_id,
                    )
                    continue
                if not amount.is_finite():
                    continue
                totals[member_id] = (
                    name,
                    total + amount,
                    count + 1,
                )
            ranked = sorted(
                (
                    DonationRank(member_id, name, total, count)
                    for member_id, (name, total, count) in totals.items()
                ),
                key=lambda donor: (-donor.amount, donor.member_name.casefold()),
            )
            return tuple(ranked[:limit])
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to calculate donation ranking for channel %s.",
                self.log_prefix(guild),
                channel_id,
            )
            return ()

    async def get_history_units(
        self, *, guild: discord.Guild, channel_id: int
    ) -> tuple[str, ...] | None:
        """Return units already represented in this channel's donation history."""
        try:
            async with self.session_factory() as session:
                rows = (
                    await session.scalars(
                        select(DonationEntry.unit)
                        .where(
                            DonationEntry.guild == guild.id,
                            DonationEntry.channel == channel_id,
                        )
                        .distinct()
                    )
                ).all()
            return tuple(unit for unit in rows if unit)
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to inspect donation units in channel %s.",
                self.log_prefix(guild),
                channel_id,
            )
            return None

    async def reset_cycle(
        self,
        *,
        guild: discord.Guild,
        channel_id: int,
    ) -> bool:
        """Start a new current cycle while retaining all-time donation history."""
        try:
            async with transaction(self.session_factory) as session:
                row = await session.get(DonationChannelRecord, (guild.id, channel_id))
                if row is None:
                    return False
                row.current_cycle += 1
                row.donations_enabled = 1
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to reset donation cycle in channel %s.",
                self.log_prefix(guild),
                channel_id,
            )
            return False

    async def clear_ranking_channel(
        self, *, guild: discord.Guild, ranking_channel_id: int
    ) -> tuple[int, ...] | None:
        """Detach a deleted ranking channel and return affected donation channels."""
        try:
            async with transaction(self.session_factory) as session:
                rows = (
                    await session.scalars(
                        select(DonationChannelRecord.channel).where(
                            DonationChannelRecord.guild == guild.id,
                            DonationChannelRecord.ranking_channel == ranking_channel_id,
                        )
                    )
                ).all()
                if not rows:
                    return ()
                await session.execute(
                    update(DonationChannelRecord)
                    .where(
                        DonationChannelRecord.guild == guild.id,
                        DonationChannelRecord.ranking_channel == ranking_channel_id,
                    )
                    .values(ranking_channel=None, ranking_message=None)
                )
            return tuple(rows)
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to detach donation ranking channel %s.",
                self.log_prefix(guild),
                ranking_channel_id,
            )
            return None

    async def remove_channel(self, *, guild: discord.Guild, channel_id: int) -> bool:
        """Remove a donation system and all associated history and rankings."""
        return await self.delete_channel(guild=guild, channel_id=channel_id)

    async def delete_channel(self, *, guild: discord.Guild, channel_id: int) -> bool:
        """Permanently delete a channel's donation entries and configuration."""
        try:
            async with transaction(self.session_factory) as session:
                for model in (
                    DonationEntry,
                    DonationTypeRecord,
                    DonationChannelRecord,
                ):
                    await session.execute(
                        delete(model).where(
                            model.guild == guild.id,
                            model.channel == channel_id,
                        )
                    )
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to delete donation data in channel %s.",
                self.log_prefix(guild),
                channel_id,
            )
            return False

    async def remove_guild(self, *, guild: discord.Guild) -> bool:
        """Remove all donation data when the bot leaves a guild."""
        try:
            async with transaction(self.session_factory) as session:
                for model in (
                    DonationEntry,
                    DonationTypeRecord,
                    DonationChannelRecord,
                ):
                    await session.execute(delete(model).where(model.guild == guild.id))
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to delete donation data for guild.",
                self.log_prefix(guild),
            )
            return False
