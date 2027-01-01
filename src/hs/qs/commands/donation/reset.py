"""Start a new QS Rush donation cycle."""

from __future__ import annotations

import discord
from discord import app_commands

from hmwz.configuration import MODERATOR_ROLES
from hmwz.i18n import t
from hmwz.ui.messages import send_temporary_response

from ...donation.type.rush.reset import DonationRushResetModal
from .common import get_rush_module


@app_commands.command(
    name="rush-reset",
    description=app_commands.locale_str(
        "Start a new QS Rush donation cycle",
        key="qs.donation.command.reset",
    ),
)
@app_commands.checks.has_any_role(*MODERATOR_ROLES)
async def reset(interaction: discord.Interaction) -> None:
    """Collect the next Rush start while preserving all-time history."""
    module = await get_rush_module(interaction)
    if module is None or interaction.channel_id is None:
        return
    configuration = await module.donations.get_channel(
        guild=module.guild, channel_id=interaction.channel_id
    )
    if configuration is None:
        await send_temporary_response(
            interaction, t(interaction, "qs.donation.error.not_configured")
        )
        return
    timezone_name = await module.client.get_guild_timezone(module.guild.id)
    await interaction.response.send_modal(
        DonationRushResetModal(
            module,
            interaction.channel_id,
            interaction.user.id,
            timezone_name=timezone_name,
        )
    )
