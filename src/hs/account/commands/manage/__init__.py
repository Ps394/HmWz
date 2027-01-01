"""Interactive account-management command."""

from __future__ import annotations

import logging

from discord import Interaction, app_commands

from hmwz.i18n import t
from hmwz.ui.messages import send_followup, send_interaction_response
from hmwz.utils.interactions import log_interaction

from ..common import command_description, get_member_context
from .common import parse_main_preference
from .embeds import account_embed
from .menu import AccountManageView

_logger = logging.getLogger(__name__)

_main_affirmative = parse_main_preference


@app_commands.command(
    name="manage",
    description=command_description(
        "command.description.account.manage", "Manage your in-game accounts"
    ),
)
async def account_manage(interaction: Interaction) -> None:
    """Open the private account-management panel."""
    try:
        context = await get_member_context(interaction)
        if context is None:
            await send_interaction_response(
                interaction, t(interaction, "wz.registration.account.error")
            )
            return
        guild, member, module = context
        view = AccountManageView(
            guild=guild, member=member, module=module, context=interaction
        )
        view.message = await send_interaction_response(
            interaction,
            embed=await account_embed(view, interaction),
            view=view,
        )
    except Exception:
        _logger.exception(
            "%s Failed to open account management.", log_interaction(interaction)
        )
        if interaction.response.is_done():
            await send_followup(
                interaction, t(interaction, "wz.registration.account.error")
            )
        else:
            await send_interaction_response(
                interaction, t(interaction, "wz.registration.account.error")
            )


__all__ = [
    "AccountManageView",
    "_main_affirmative",
    "account_embed",
    "account_manage",
]
