"""Persistence for centrally configured snapshot channels and routes."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import cast

import discord
from sqlalchemy import Table, delete, select
from sqlalchemy.exc import SQLAlchemyError

from hmwz.db.models import SnapshotChannel, SnapshotRoute
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

from .contracts import SnapshotDirection

_logger = logging.getLogger(__name__)


class SnapshotRepository(SessionRepository):
    """Store channels and module-specific routes atomically."""

    model_type = SnapshotChannel
    table_name = "snapshot_channels"

    async def ensure_schema(self) -> bool:
        """Create snapshot tables for unmanaged legacy databases."""
        try:
            async with self.engine.begin() as connection:
                await connection.run_sync(
                    lambda sync: cast(Table, SnapshotChannel.__table__).create(
                        sync, checkfirst=True
                    )
                )
                await connection.run_sync(
                    lambda sync: cast(Table, SnapshotRoute.__table__).create(
                        sync, checkfirst=True
                    )
                )
            return True
        except SQLAlchemyError:
            _logger.exception("Failed to create snapshot tables.")
            return False

    async def add_channel(
        self,
        *,
        guild: discord.Guild,
        channel_id: int,
        direction: SnapshotDirection,
        name: str | None = None,
    ) -> bool:
        """Enable one channel in one direction."""
        key = (guild.id, channel_id, direction)
        try:
            async with transaction(self.session_factory) as session:
                row = await session.get(SnapshotChannel, key)
                if row is None:
                    session.add(
                        SnapshotChannel(
                            guild=guild.id,
                            channel=channel_id,
                            direction=direction,
                            name=name,
                            enabled=True,
                        )
                    )
                else:
                    row.enabled = True
                    row.name = name
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to add snapshot %s channel %s.",
                self.log_prefix(guild),
                direction,
                channel_id,
            )
            return False

    async def add_channels(
        self,
        *,
        guild: discord.Guild,
        channels: Sequence[tuple[int, str | None]],
        direction: SnapshotDirection,
    ) -> bool:
        """Enable multiple channels in one atomic transaction."""
        try:
            async with transaction(self.session_factory) as session:
                for channel_id, name in channels:
                    key = (guild.id, channel_id, direction)
                    row = await session.get(SnapshotChannel, key)
                    if row is None:
                        session.add(
                            SnapshotChannel(
                                guild=guild.id,
                                channel=channel_id,
                                direction=direction,
                                name=name,
                                enabled=True,
                            )
                        )
                    else:
                        row.enabled = True
                        row.name = name
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to add multiple snapshot %s channels.",
                self.log_prefix(guild),
                direction,
            )
            return False

    async def remove_channel(
        self,
        *,
        guild: discord.Guild,
        channel_id: int,
        direction: SnapshotDirection,
    ) -> bool:
        """Remove one channel assignment and every route targeting it."""
        try:
            async with transaction(self.session_factory) as session:
                await session.execute(
                    delete(SnapshotRoute).where(
                        SnapshotRoute.guild == guild.id,
                        SnapshotRoute.channel == channel_id,
                        SnapshotRoute.direction == direction,
                    )
                )
                await session.execute(
                    delete(SnapshotChannel).where(
                        SnapshotChannel.guild == guild.id,
                        SnapshotChannel.channel == channel_id,
                        SnapshotChannel.direction == direction,
                    )
                )
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to remove snapshot %s channel %s.",
                self.log_prefix(guild),
                direction,
                channel_id,
            )
            return False

    async def remove_channels(
        self,
        *,
        guild: discord.Guild,
        channel_ids: Sequence[int],
        direction: SnapshotDirection,
    ) -> bool:
        """Remove multiple channels and their routes atomically."""
        ids = set(channel_ids)
        if not ids:
            return True
        try:
            async with transaction(self.session_factory) as session:
                await session.execute(
                    delete(SnapshotRoute).where(
                        SnapshotRoute.guild == guild.id,
                        SnapshotRoute.channel.in_(ids),
                        SnapshotRoute.direction == direction,
                    )
                )
                await session.execute(
                    delete(SnapshotChannel).where(
                        SnapshotChannel.guild == guild.id,
                        SnapshotChannel.channel.in_(ids),
                        SnapshotChannel.direction == direction,
                    )
                )
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to remove multiple snapshot %s channels.",
                self.log_prefix(guild),
                direction,
            )
            return False

    async def list_channels(
        self, *, guild: discord.Guild, direction: SnapshotDirection
    ) -> tuple[SnapshotChannel, ...]:
        """Return enabled configured channels for one direction."""
        try:
            async with self.session_factory() as session:
                result = await session.scalars(
                    select(SnapshotChannel).where(
                        SnapshotChannel.guild == guild.id,
                        SnapshotChannel.direction == direction,
                        SnapshotChannel.enabled.is_(True),
                    )
                )
                return tuple(result.all())
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to list snapshot %s channels.",
                self.log_prefix(guild),
                direction,
            )
            return ()

    async def set_route(
        self,
        *,
        guild: discord.Guild,
        module_key: str,
        source_channel_id: int,
        channel_id: int,
        direction: SnapshotDirection,
    ) -> bool:
        """Create one route to an enabled central channel."""
        channel_key = (guild.id, channel_id, direction)
        route_key = (
            guild.id,
            module_key,
            source_channel_id,
            channel_id,
            direction,
        )
        try:
            async with transaction(self.session_factory) as session:
                configured = await session.get(SnapshotChannel, channel_key)
                if configured is None or not configured.enabled:
                    return False
                route = await session.get(SnapshotRoute, route_key)
                if route is None:
                    session.add(
                        SnapshotRoute(
                            guild=guild.id,
                            module_key=module_key,
                            source_channel=source_channel_id,
                            channel=channel_id,
                            direction=direction,
                            enabled=True,
                        )
                    )
                else:
                    route.enabled = True
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to set snapshot route for %s.",
                self.log_prefix(guild),
                module_key,
            )
            return False

    async def replace_routes(
        self,
        *,
        guild: discord.Guild,
        module_key: str,
        source_channel_id: int,
        channel_ids: Sequence[int],
        direction: SnapshotDirection,
    ) -> bool:
        """Atomically replace one module source's route set."""
        desired = set(channel_ids)
        try:
            async with transaction(self.session_factory) as session:
                if desired:
                    configured = set(
                        (
                            await session.scalars(
                                select(SnapshotChannel.channel).where(
                                    SnapshotChannel.guild == guild.id,
                                    SnapshotChannel.direction == direction,
                                    SnapshotChannel.channel.in_(desired),
                                    SnapshotChannel.enabled.is_(True),
                                )
                            )
                        ).all()
                    )
                    if configured != desired:
                        return False
                await session.execute(
                    delete(SnapshotRoute).where(
                        SnapshotRoute.guild == guild.id,
                        SnapshotRoute.module_key == module_key,
                        SnapshotRoute.source_channel == source_channel_id,
                        SnapshotRoute.direction == direction,
                    )
                )
                session.add_all(
                    SnapshotRoute(
                        guild=guild.id,
                        module_key=module_key,
                        source_channel=source_channel_id,
                        channel=channel_id,
                        direction=direction,
                        enabled=True,
                    )
                    for channel_id in desired
                )
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to replace snapshot routes for %s.",
                self.log_prefix(guild),
                module_key,
            )
            return False

    async def list_routes(
        self,
        *,
        guild: discord.Guild,
        direction: SnapshotDirection,
        module_key: str | None = None,
        source_channel_id: int | None = None,
    ) -> tuple[SnapshotRoute, ...]:
        """Return active routes, optionally falling back to guild scope."""
        statement = select(SnapshotRoute).where(
            SnapshotRoute.guild == guild.id,
            SnapshotRoute.direction == direction,
            SnapshotRoute.enabled.is_(True),
        )
        if module_key is not None:
            statement = statement.where(SnapshotRoute.module_key == module_key)
        if source_channel_id is not None:
            statement = statement.where(
                SnapshotRoute.source_channel.in_((0, source_channel_id))
            )
        try:
            async with self.session_factory() as session:
                result = await session.scalars(statement)
                return tuple(result.all())
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to list snapshot routes for %s.",
                self.log_prefix(guild),
                module_key,
            )
            return ()
