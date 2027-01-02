"""Export the QS Rush donation history."""

from __future__ import annotations

import discord
from discord import app_commands

from hmwz.configuration import MODERATOR_ROLES
from hmwz.i18n import t
from hmwz.ui.messages import defer_interaction, send_temporary_followup

from .common import get_rush_module


@app_commands.command(
    name="rush-snapshot",
    description=app_commands.locale_str(
        "Export the QS Rush donation history as JSON",
        key="qs.donation.command.snapshot",
    ),
)
@app_commands.checks.has_any_role(*MODERATOR_ROLES)
async def snapshot(interaction: discord.Interaction) -> None:
    """Export all Rush history without changing the active cycle."""
    module = await get_rush_module(interaction)
    if module is None or interaction.channel_id is None:
        return
    configuration = await module.donations.get_channel(
        guild=module.guild, channel_id=interaction.channel_id
    )
    if not await defer_interaction(interaction):
        return
    if configuration is None:
        result_key = "qs.donation.error.not_configured"
    elif await module.export_donation_snapshot(interaction.channel_id):
        result_key = "qs.donation.success.snapshot"
    else:
        result_key = "qs.donation.error.snapshot"
    await send_temporary_followup(interaction, t(interaction, result_key))
