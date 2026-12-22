"""Resolve client-configured routes and deliver a snapshot to each destination."""

from __future__ import annotations

import logging

import discord

from . import Snapshot, SnapshotExporter
from .repositories import SnapshotRepository

_logger = logging.getLogger(__name__)


class RoutedSnapshotExporter:
    """Apply central destination routes while preserving the domain payload."""

    def __init__(
        self,
        *,
        guild: discord.Guild,
        module_key: str,
        repository: SnapshotRepository,
        exporter: SnapshotExporter,
    ) -> None:
        self.guild = guild
        self.module_key = module_key
        self.repository = repository
        self.exporter = exporter

    async def export(
        self, source_channel_id: int, snapshot: Snapshot
    ) -> tuple[bool, int]:
        """Export to every active route and return overall success and count."""
        routes = await self.repository.list_routes(
            guild=self.guild,
            module_key=self.module_key,
            direction="write",
            source_channel_id=source_channel_id,
        )
        destinations = {route.channel for route in routes}
        if not destinations:
            return True, 0
        results: list[bool] = []
        for destination in destinations:
            routed = Snapshot(
                destination_channel_id=destination,
                filename=snapshot.filename,
                payload=snapshot.payload,
            )
            results.append(await self.exporter.export(routed))
        if not all(results):
            _logger.error(
                "%s Failed to export %s snapshot to one or more routes.",
                self.guild.name,
                self.module_key,
            )
        return all(results), len(destinations)
