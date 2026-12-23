"""Modal flow for adding an owned in-game account."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord

from hmwz.i18n import t
from hmwz.ui.messages import send_followup

from .common import parse_main_preference
from .embeds import account_embed

if TYPE_CHECKING:
    from .menu import AccountManageView


class AccountAddModal(discord.ui.Modal):
    """Collect a new in-game account and optional main-account preference."""

    def __init__(self, view: AccountManageView, context: discord.Interaction) -> None:
        super().__init__(title=t(context, "account.manage.add_title"))
        self.view = view
        self.account: discord.ui.TextInput[AccountAddModal] = discord.ui.TextInput(
            label=t(context, "account.manage.account_label"),
            placeholder=t(context, "account.manage.account_placeholder"),
            min_length=1,
            max_length=100,
            required=True,
        )
        self.make_main: discord.ui.TextInput[AccountAddModal] = discord.ui.TextInput(
            label=t(context, "account.manage.main_label"),
            placeholder=t(context, "account.manage.main_placeholder"),
            min_length=0,
            max_length=5,
            required=False,
            default="no",
        )
        self.add_item(self.account)
        self.add_item(self.make_main)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        account = self.account.value.strip()
        is_main = parse_main_preference(self.make_main.value)
        if not account or is_main is None:
            await send_followup(
                interaction, t(interaction, "account.manage.invalid_add")
            )
            return
        existing = await self.view.module.game_accounts.get(
            guild=self.view.guild, account=account
        )
        if existing:
            key = (
                "wz.registration.account.already_linked"
                if existing[0].member == self.view.member.id
                else "wz.registration.account.owned_by_other"
            )
            await send_followup(interaction, t(interaction, key))
            return
        if not await self.view.module.game_accounts.add(
            guild=self.view.guild,
            member=self.view.member.id,
            member_name=self.view.member.name,
            account=account,
            is_main=is_main,
        ):
            await send_followup(
                interaction, t(interaction, "wz.registration.account.error")
            )
            return
        await interaction.edit_original_response(
            content=None,
            embed=await account_embed(self.view, interaction),
            view=self.view,
        )
