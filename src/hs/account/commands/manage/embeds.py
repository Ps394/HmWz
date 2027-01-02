"""Embed rendering for account management."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord

from hmwz.i18n import t
from hmwz.ui.embeds import create_embed
from hmwz.utils.text import escape_discord_text

from .common import account_records

if TYPE_CHECKING:
    from .menu import AccountManageView


async def account_embed(
    view: AccountManageView, context: discord.Interaction
) -> discord.Embed:
    """Build the current account list with the main account highlighted."""
    accounts = await account_records(view)
    lines = [
        t(
            context,
            (
                "account.manage.main_verified_entry"
                if record.account_id is not None
                else "account.manage.main_entry"
            )
            if record.is_main
            else (
                "account.manage.verified_entry"
                if record.account_id is not None
                else "account.manage.account_entry"
            ),
            account=escape_discord_text(record.account),
        )
        for record in accounts
    ]
    description = "\n".join(lines) if lines else t(context, "account.manage.none")
    return create_embed(
        title=t(context, "account.manage.title"),
        description=description,
        color=view.member.color if view.member.color.value else discord.Color.blurple(),
        client_avatar=view.member.display_avatar,
    )
