"""Remove one QS Rush donation setup and its persisted history."""

from __future__ import annotations

import discord
from discord import app_commands

from hmwz.configuration import MODERATOR_ROLES
from hmwz.i18n import t
from hmwz.ui.messages import send_initial_response, send_temporary_response

from ...donation.views import DonationDeleteConfirmationView
from .common import get_rush_module


@app_commands.command(
    name="rush-remove",
    description=app_commands.locale_str(
        "Permanently remove this QS Rush setup and its donation history",
        key="qs.donation.command.remove",
    ),
)
@app_commands.checks.has_any_role(*MODERATOR_ROLES)
@app_commands.checks.has_permissions(manage_messages=True)
async def remove(interaction: discord.Interaction) -> None:
    """Confirm permanent deletion of the current channel's QS Rush data."""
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
    view = DonationDeleteConfirmationView(
        module=module,
        channel_id=interaction.channel_id,
        owner_id=interaction.user.id,
        context=interaction,
    )
    await send_initial_response(
        interaction,
        t(interaction, "qs.donation.delete.prompt"),
        view=view,
        ephemeral=True,
    )
    view.message = await interaction.original_response()
