from __future__ import annotations

import logging

import discord
from discord import Interaction, app_commands

from hmwz.ui.messages import send_followup
from hmwz.i18n import CommandLocalizations, t
from hmwz.utils.interactions import log_interaction

from hmwz.modules.registration.commands.autocomplete import linked_accounts
from .common import command_description, get_member_context
from .operations import remove_linked_account

logger = logging.getLogger(__name__)


@app_commands.command(
    name="account-remove",
    description=command_description(
        "command.description.wz.registration.account_remove",
        "Unlink one of your in-game accounts",
    ),
)
@app_commands.describe(
    account=app_commands.locale_str(
        CommandLocalizations.get("en", {}).get(
            "parameter.description.wz.registration.account", "In-game account name"
        ),
        key="wz.registration.account.description",
    )
)
@app_commands.checks.cooldown(1, 10, key=lambda interaction: interaction.user.id)
@app_commands.autocomplete(account=linked_accounts)
async def account_remove(interaction: Interaction, account: str) -> None:
    await interaction.response.defer(ephemeral=True)
    try:
        context = await get_member_context(interaction)
        if context is None:
            await send_followup(
                interaction,
                t(interaction, "wz.registration.account.error"),
                ephemeral=True,
            )
            return
        guild, member, module = context
        if not await module.game_accounts.get(
            guild=guild, member=member.id, account=account.strip()
        ):
            await send_followup(
                interaction,
                t(interaction, "wz.registration.account.not_found"),
                ephemeral=True,
            )
            return

        linked_account = account.strip()
        if not await remove_linked_account(
            guild=guild,
            member=member,
            module=module,
            account=linked_account,
        ):
            await send_followup(
                interaction,
                t(interaction, "wz.registration.account.error"),
                ephemeral=True,
            )
            return

        await send_followup(
            interaction,
            t(
                interaction,
                "wz.registration.account.removed",
                account=linked_account,
            ),
            ephemeral=True,
        )
    except discord.HTTPException:
        logger.exception(
            "%s Failed to remove Discord roles for game account %r.",
            log_interaction(interaction),
            account,
        )
        await send_followup(
            interaction, t(interaction, "wz.registration.account.error"), ephemeral=True
        )
    except Exception:
        logger.exception(
            "%s Failed to unlink game account %r.",
            log_interaction(interaction),
            account,
        )
        await send_followup(
            interaction, t(interaction, "wz.registration.account.error"), ephemeral=True
        )
