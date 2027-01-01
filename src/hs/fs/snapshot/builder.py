"""Build complete donation snapshots from persisted cycle data."""

from __future__ import annotations

import logging
from typing import Literal

import discord

from hmwz.client.snapshots import Snapshot

from ..models import DonationChannel
from ..repositories import FsRepository

DonationEventType = Literal["cycle-reset", "credit-donation"]
_logger = logging.getLogger(__name__)


class FsSnapshotBuilder:
    """Build JSON-compatible snapshots of the complete all-time history."""

    def __init__(self, *, guild: discord.Guild, donations: FsRepository) -> None:
        self.guild = guild
        self.donations = donations

    async def build(
        self,
        *,
        configuration: DonationChannel,
        destination_channel_id: int,
        event_type: DonationEventType,
    ) -> Snapshot | None:
        """Build an all-time snapshot, rejecting failed queries or incomplete history."""
        channel_id = configuration.channel_id
        cycle = configuration.current_cycle
        records = await self.donations.get_donations_for_export(
            guild=self.guild, channel_id=channel_id
        )
        summary = await self.donations.get_summary(
            guild=self.guild, channel_id=channel_id
        )
        if records is None or summary is None or len(records) != summary.donation_count:
            _logger.error(
                "%s Cannot export all donations for channel %s.",
                self.guild.name,
                channel_id,
            )
            return None

        name = configuration.title
        if not name:
            channel = self.guild.get_channel_or_thread(channel_id)
            name = channel.name if channel is not None else str(channel_id)
        donations: list[dict[str, int | str]] = []
        for record in records:
            donation: dict[str, int | str] = {
                "member_id": record.member_id,
                "member_name": record.member_name,
                "amount": format(record.amount, "f"),
                "unit": record.unit,
                "created_at": record.created_at,
            }
            if record.cycle is not None:
                donation["cycle"] = record.cycle
            donations.append(donation)

        filename = f"donation-{channel_id}-cycle-{cycle}"
        if event_type != "cycle-reset":
            filename += f"-{event_type}"
        payload: dict[str, object] = {
            "type": event_type,
            "name": name,
            "channel-id": channel_id,
            "cycle": cycle,
            "donations": donations,
        }
        return Snapshot(
            destination_channel_id=destination_channel_id,
            filename=f"{filename}.json",
            payload=payload,
        )
