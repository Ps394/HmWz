from __future__ import annotations

import discord
from discord import app_commands
from discord.app_commands import locale_str

from hmwz.configuration import MODERATOR_ROLES
from hmwz.ui.messages import send_initial_response
from hmwz.i18n import CommandLocalizations, t
from hs.fs.module import FsModule
from hmwz.ui.messages import send_temporary_response as _send_temporary_response
from .view import DonationSetupView, create_setup_draft
from .configuration_message import donation_setup_panel


@app_commands.command(
    name="setup",
    description=locale_str(
        CommandLocalizations.get("en", {}).get(
            "command.description.fs.setup",
            "Configure donations and their overview in this channel",
        ),
        key="command.description.fs.setup",
    ),
)
@app_commands.checks.has_any_role(*MODERATOR_ROLES)
@app_commands.checks.bot_has_permissions(
    view_channel=True,
    send_messages=True,
    read_message_history=True,
    embed_links=True,
)
async def setup(interaction: discord.Interaction) -> None:
    """Open the guided configuration menu for the current text channel."""
    guild = interaction.guild
    channel = interaction.channel
    manager = getattr(interaction.client, "module_manager", None)
    if guild is None or manager is None or not isinstance(channel, discord.TextChannel):
        await _send_temporary_response(
            interaction, t(interaction, "fs.error.text_channel_only")
        )
        return

    module: FsModule = await manager.get_module(guild, FsModule)
    if not await module.sync():
        await _send_temporary_response(
            interaction, t(interaction, "fs.error.setup_save")
        )
        return

    configuration = await module.donations.get_channel(
        guild=guild, channel_id=channel.id
    )
    donation_type = await module.donations.get_type(guild=guild, channel_id=channel.id)
    draft = create_setup_draft(
        module,
        channel.id,
        interaction.user.id,
        configuration,
        donation_type,
        await module.client.get_guild_timezone(guild.id),
        interaction,
    )
    await send_initial_response(
        interaction,
        embed=donation_setup_panel(draft, interaction),
        view=DonationSetupView(draft),
        ephemeral=True,
    )
