"""Modal for editing an unverified account name."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord

from hmwz.i18n import t
from hmwz.ui.messages import send_followup

from ..operations import rename_linked_account
from .embeds import account_embed

if TYPE_CHECKING:
    from .menu import AccountManageView


class AccountEditModal(discord.ui.Modal):
    """Rename one owned account that is not yet verified."""

    def __init__(
        self,
        view: AccountManageView,
        account: str,
        context: discord.Interaction,
    ) -> None:
        super().__init__(title=t(context, "account.manage.edit_title"))
        self.view = view
        self.account = account
        self.new_account: discord.ui.TextInput[AccountEditModal] = discord.ui.TextInput(
            label=t(context, "account.manage.account_label"),
            min_length=1,
            max_length=100,
            required=True,
            default=account,
        )
        self.add_item(self.new_account)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer()
        new_account = self.new_account.value.strip()
        if not await rename_linked_account(
            guild=self.view.guild,
            member=self.view.member,
            module=self.view.module,
            account=self.account,
            new_account=new_account,
        ):
            await send_followup(
                interaction,
                t(interaction, "account.manage.edit_failed"),
            )
            return
        await interaction.edit_original_response(
            content=None,
            embed=await account_embed(self.view, interaction),
            view=self.view,
        )
