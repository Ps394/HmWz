"""Explicit export of the all-time donation history."""

from __future__ import annotations

import discord
from discord import app_commands

from hmwz.configuration import MODERATOR_ROLES
from hmwz.i18n import CommandLocalizations, t
from hmwz.ui.messages import (
    defer_interaction,
    send_temporary_followup,
    send_temporary_response,
)

from ..module import FsModule


@app_commands.command(
    name="snapshot",
    description=app_commands.locale_str(
        CommandLocalizations.get("en", {}).get(
            "command.description.fs.snapshot",
            "Export the all-time donation history as JSON",
        ),
        key="command.description.fs.snapshot",
    ),
)
@app_commands.checks.has_any_role(*MODERATOR_ROLES)
async def snapshot(interaction: discord.Interaction) -> None:
    """Export the all-time donation history without resetting the cycle."""
    guild = interaction.guild
    channel_id = interaction.channel_id
    manager = getattr(interaction.client, "module_manager", None)
    if guild is None or channel_id is None or manager is None:
        await send_temporary_response(
            interaction, t(interaction, "fs.error.not_configured")
        )
        return

    if not await defer_interaction(interaction):
        return
    module: FsModule = await manager.get_module(guild, FsModule)
    configuration = await module.donations.get_channel(
        guild=guild, channel_id=channel_id
    )
    if configuration is None:
        result_key = "fs.error.not_configured"
    elif configuration.export_channel_id is None:
        result_key = "fs.error.snapshot_destination"
    elif await module.export_donation_snapshot(channel_id):
        result_key = "fs.success.snapshot"
    else:
        result_key = "fs.error.snapshot"
    await send_temporary_followup(interaction, t(interaction, result_key))
