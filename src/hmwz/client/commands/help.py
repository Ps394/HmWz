"""Help application command for the HmWz core."""

import discord
from discord.app_commands import command, locale_str

from hmwz.i18n import CommandLocalizations, t
from hmwz.ui.embeds import DEFAULT_EMBED_COLOR, create_embed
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
    embeds = [
        create_embed(
            title=t(interaction, "hmwz.help.title"),
            description=t(interaction, "hmwz.help.description"),
            footer_text=None,
        )
    ]
    descriptions = (
        ("/purge", t(interaction, "hmwz.help.purge")),
        ("/roles-export-members", t(interaction, "hmwz.help.roles_export_members")),
        ("/set-timezone", t(interaction, "hmwz.help.set_timezone")),
        ("/snapshot config", t(interaction, "hmwz.help.snapshot_config")),
    )
    embeds.extend(
        discord.Embed(title=name, description=description, color=DEFAULT_EMBED_COLOR)
        for name, description in descriptions
    )
    await send_initial_response(interaction, embeds=embeds, ephemeral=True)
