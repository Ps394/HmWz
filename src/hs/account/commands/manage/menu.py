"""Main private panel for account management."""

from __future__ import annotations

import discord

from hmwz.i18n import t
from hs.module import HadesStarModule
from hmwz.ui.components.ephemeral_view import EphemeralView
from hmwz.ui.messages import send_modal

from .add import AccountAddModal
from .common import account_records
from .selection import AccountActionView


class AccountManageView(EphemeralView):
    """Private account overview with add, remove, and main-account actions."""

    def __init__(
        self,
        *,
        guild: discord.Guild,
        member: discord.Member,
        module: HadesStarModule,
        context: discord.Interaction,
    ) -> None:
        super().__init__(timeout=300)
        self.guild = guild
        self.member = member
        self.module = module
        self.owner_id = member.id
        labels = {
            "account_manage_add": "account.manage.add",
            "account_manage_edit": "account.manage.edit",
            "account_manage_remove": "account.manage.remove",
            "account_manage_main": "account.manage.set_main",
            "account_manage_verify": "account.manage.verify",
        }
        for item in self.children:
            if isinstance(item, discord.ui.Button) and item.custom_id in labels:
                item.label = t(context, labels[item.custom_id])

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await self.send_temporary_response(
            interaction, t(interaction, "account.manage.owner")
        )
        return False

    @discord.ui.button(
        label="Add account",
        style=discord.ButtonStyle.primary,
        custom_id="account_manage_add",
        emoji="➕",
    )
    async def add(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await send_modal(interaction, AccountAddModal(self, interaction))

    async def open_action(self, interaction: discord.Interaction, action: str) -> None:
        accounts = await account_records(self)
        if action in ("edit", "verify"):
            accounts = tuple(record for record in accounts if record.account_id is None)
        if not accounts:
            key = (
                "account.manage.none_editable"
                if action in ("edit", "verify")
                else "account.manage.none"
            )
            await self.send_temporary_response(interaction, t(interaction, key))
            return
        view = AccountActionView(self, action, accounts, interaction)
        labels = {
            "edit": "account.manage.select_edit",
            "main": "account.manage.select_main",
            "remove": "account.manage.select_remove",
            "verify": "account.manage.select_verify",
        }
        await interaction.response.edit_message(
            content=t(interaction, labels[action]),
            embed=None,
            view=view,
        )

    @discord.ui.button(
        label="Edit account",
        style=discord.ButtonStyle.secondary,
        custom_id="account_manage_edit",
        emoji="✏️",
    )
    async def edit(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.open_action(interaction, "edit")

    @discord.ui.button(
        label="Remove account",
        style=discord.ButtonStyle.danger,
        custom_id="account_manage_remove",
        emoji="➖",
    )
    async def remove(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.open_action(interaction, "remove")

    @discord.ui.button(
        label="Set main",
        style=discord.ButtonStyle.success,
        custom_id="account_manage_main",
        emoji="👑",
    )
    async def main(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.open_action(interaction, "main")

    @discord.ui.button(
        label="Verify account",
        style=discord.ButtonStyle.success,
        custom_id="account_manage_verify",
        emoji="✅",
    )
    async def verify(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.open_action(interaction, "verify")
