"""Create and deliver registration snapshots."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord

from hmwz.client.snapshots import SnapshotExporter
from hmwz.client.snapshots.json_discord import DiscordJsonSnapshotExporter
from hmwz.client.snapshots.repositories import SnapshotRepository
from hmwz.modules.protocols import ApplicationContext

from .builder import (
    RegistrationEventType,
    RegistrationSnapshotBuilder,
)

if TYPE_CHECKING:
    from hmwz.modules.registration.repositories import (
        MemberRegistrationRepository,
        RegistrationEventChannelRepository,
        RegistrationSnapshotMessageRepository,
        RegistrationSettingsRepository,
    )


class RegistrationSnapshotExporter:
    """Coordinate registration snapshot creation and delivery."""

    def __init__(
        self,
        *,
        client: ApplicationContext,
        guild: discord.Guild,
        module_key: str,
        event_channel: RegistrationEventChannelRepository,
        registration: RegistrationSettingsRepository,
        registrations: MemberRegistrationRepository,
        snapshot_messages: RegistrationSnapshotMessageRepository | None = None,
        snapshot_repository: SnapshotRepository | None = None,
        exporter: SnapshotExporter | None = None,
    ) -> None:
        self.client = client
        self.guild = guild
        self.event_channel = event_channel
        self.registration = registration
        self.snapshot_messages = snapshot_messages
        self.snapshot_repository = snapshot_repository
        self.exporter = (
            exporter
            if exporter is not None
            else DiscordJsonSnapshotExporter(
                guild,
                snapshot_messages,
                resources=getattr(client, "resources", None),
            )
        )
        self.snapshot_builder = RegistrationSnapshotBuilder(
            guild=guild,
            module_key=module_key,
            registration=registration,
            registrations=registrations,
        )

    async def export(self, channel_id: int, event_type: RegistrationEventType) -> bool:
        """Export the current registration snapshot to its configured destination."""
        destination_ids = await self._destination_ids(channel_id)
        if not destination_ids:
            return True
        results = [
            await self._export_to_destination(
                channel_id=channel_id,
                destination_channel_id=destination_channel_id,
                event_type=event_type,
            )
            for destination_channel_id in destination_ids
        ]
        return all(results)

    async def _destination_ids(self, source_channel_id: int) -> tuple[int, ...]:
        if self.snapshot_repository is not None:
            routes = await self.snapshot_repository.list_routes(
                guild=self.guild,
                module_key="registration",
                direction="write",
                source_channel_id=source_channel_id,
            )
            routed = {route.channel for route in routes}
            if routed:
                return tuple(routed)
        legacy = await self.event_channel.get(guild=self.guild)
        return (legacy,) if legacy is not None else ()

    async def _export_to_destination(
        self,
        *,
        channel_id: int,
        destination_channel_id: int,
        event_type: RegistrationEventType,
    ) -> bool:
        snapshot = await self.snapshot_builder.build(
            channel_id=channel_id,
            destination_channel_id=destination_channel_id,
            event_type=event_type,
        )
        return await self.exporter.export(snapshot)


__all__ = ["RegistrationEventType", "RegistrationSnapshotExporter"]
