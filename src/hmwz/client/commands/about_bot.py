"""About-bot application command."""

from discord import Interaction
from discord.app_commands import command, describe, locale_str

from hmwz.ui.messages import send_initial_response
from hmwz.i18n import CommandLocalizations, t

__all__ = ["AboutBot"]


@command(
    name="about-bot",
    description=locale_str(
        CommandLocalizations.get("en", {}).get(
            "command.description.hmwz.about", "About the bot"
        ),
        key="hmwz.about.description",
    ),
)
@describe(
    ephemeral=locale_str(
        CommandLocalizations.get("en", {}).get(
            "parameter.description.hmwz.ephemeral", "-"
        ),
        key="hmwz.ephemeral.description",
    )
)
async def AboutBot(interaction: Interaction, ephemeral: bool = True):
    """Show information about the bot.

    Args:
        interaction: The interaction that invoked the command.
        ephemeral: Whether to show the response only to the invoking user.
    """
    bot_name = (
        interaction.client.user.name
        if interaction.client and interaction.client.user
        else "Bot"
    )
    message = "\n".join(
        [
            t(interaction, "hmwz.about.title", bot_name=bot_name),
            t(interaction, "hmwz.about.text"),
            t(interaction, "hmwz.about.link"),
        ]
    )
    await send_initial_response(interaction, message, ephemeral=ephemeral)
