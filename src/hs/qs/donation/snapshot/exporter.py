"""Coordinate donation snapshot creation and delivery."""

from __future__ import annotations

import logging

import discord

from hmwz.client.snapshots import SnapshotExporter
from hmwz.client.snapshots.json_discord import DiscordJsonSnapshotExporter
from hmwz.client.snapshots.repositories import SnapshotRepository

from ..repositories import QsRushDonationRepository
from .builder import DonationEventType, QsRushDonationSnapshotBuilder

_logger = logging.getLogger(__name__)


class QsRushDonationSnapshotExporter:
    """Export the all-time donation history to its channel-specific destination."""

    def __init__(
        self,
        *,
        guild: discord.Guild,
        donations: QsRushDonationRepository,
        snapshot_repository: SnapshotRepository | None = None,
        exporter: SnapshotExporter | None = None,
    ) -> None:
        self.guild = guild
        self.donations = donations
        self.snapshot_repository = snapshot_repository
        self.snapshot_builder = QsRushDonationSnapshotBuilder(
            guild=guild, donations=donations
        )
        self.exporter = (
            exporter if exporter is not None else DiscordJsonSnapshotExporter(guild)
        )

    async def export(self, channel_id: int, event_type: DonationEventType) -> bool:
        """Deliver a snapshot; an unconfigured destination only permits resets."""
        configuration = await self.donations.get_channel(
            guild=self.guild, channel_id=channel_id
        )
        if configuration is None:
            _logger.error(
                "%s Donation channel %s is not configured.",
                self.guild.name,
                channel_id,
            )
            return False
        destinations = await self._destination_ids(
            channel_id, configuration.export_channel_id
        )
        if not destinations:
            if event_type == "cycle-reset":
                return True
            _logger.error(
                "%s Donation channel %s has no snapshot destination.",
                self.guild.name,
                channel_id,
            )
            return False
        results: list[bool] = []
        for destination in destinations:
            snapshot = await self.snapshot_builder.build(
                configuration=configuration,
                destination_channel_id=destination,
                event_type=event_type,
            )
            if snapshot is None:
                return False
            results.append(await self.exporter.export(snapshot))
        if not all(results):
            _logger.error(
                "%s Failed to export donation history from channel %s.",
                self.guild.name,
                channel_id,
            )
        return all(results)

    async def _destination_ids(
        self, source_channel_id: int, legacy_destination: int | None
    ) -> tuple[int, ...]:
        if self.snapshot_repository is not None:
            routes = await self.snapshot_repository.list_routes(
                guild=self.guild,
                module_key="qs",
                direction="write",
                source_channel_id=source_channel_id,
            )
            routed = {route.channel for route in routes}
            if routed:
                return tuple(routed)
        return (legacy_destination,) if legacy_destination is not None else ()
