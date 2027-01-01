"""QS Rush configuration workflow."""

from datetime import UTC, datetime

import discord

from .draft import DonationSetupDraft
from .view import DonationSetupKindSelect, DonationSetupView
from ..module import QsRushDonationModule

__all__ = ["DonationSetupView", "rush_setup_draft"]


async def rush_setup_draft(
    module: QsRushDonationModule,
    channel_id: int,
    owner_id: int,
    interaction: discord.Interaction,
    *,
    eruption_start: int | None = None,
) -> DonationSetupDraft:
    """Load the persisted Rush draft without exposing a Credit/Rush selector."""
    configuration = await module.donations.get_channel(
        guild=module.guild, channel_id=channel_id
    )
    donation_type = await module.donations.get_type(
        guild=module.guild, channel_id=channel_id
    )
    timezone_name = await module.client.get_guild_timezone(module.guild.id)
    selector = DonationSetupKindSelect(
        module,
        channel_id,
        owner_id,
        configuration,
        donation_type,
        timezone_name,
    )
    draft = selector.create_draft("time_reduction", interaction)
    summary = await module.donations.get_summary(
        guild=module.guild,
        channel_id=channel_id,
        cycle=configuration.current_cycle if configuration is not None else None,
    )
    if summary is not None:
        draft.accelerated_hours = summary.time_reduction_hours
    if eruption_start is not None:
        draft.target_at = datetime.fromtimestamp(eruption_start, UTC)
    return draft
