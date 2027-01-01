"""Help application command for the HmWz core."""

import discord
from discord.app_commands import command, locale_str

from hmwz.i18n import CommandLocalizations, t
from hmwz.ui.embeds import create_embed
from hmwz.ui.messages import send_initial_response

__all__ = ["Help"]


@command(
    name="help",
    description=locale_str(
        CommandLocalizations.get("en", {}).get(
            "command.description.hmwz.help", "Show help for the bot"
        ),
        key="hmwz.help.description",
    ),
)
async def Help(interaction: discord.Interaction) -> None:
    """Show a private overview of the HmWz core and its commands."""
    embed = create_embed(
        title=t(interaction, "hmwz.help.title"),
        description=t(interaction, "hmwz.help.description"),
        footer_text=None,
    )
    embed.add_field(
        name="/purge", value=t(interaction, "hmwz.help.purge"), inline=False
    )
    embed.add_field(
        name="/roles-export-members",
        value=t(interaction, "hmwz.help.roles_export_members"),
        inline=False,
    )
    embed.add_field(
        name="/set-timezone",
        value=t(interaction, "hmwz.help.set_timezone"),
        inline=False,
    )
    embed.add_field(
        name="/snapshot config",
        value=t(interaction, "hmwz.help.snapshot_config"),
        inline=False,
    )
    await send_initial_response(interaction, embed=embed, ephemeral=True)
