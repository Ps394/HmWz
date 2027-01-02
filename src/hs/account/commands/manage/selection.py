"""Account selection, main assignment, and removal confirmation."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

import discord

from hmwz.i18n import t
from hmwz.ui.components.ephemeral_view import EphemeralView
from hmwz.utils.text import escape_discord_text

from ..operations import remove_linked_account
from .common import AccountEntries
from .edit import AccountEditModal
from .embeds import account_embed
from hs.account.verification import VerificationStartError, VerificationResult

if TYPE_CHECKING:
    from .menu import AccountManageView

_PAGE_SIZE = 25


class AccountSelect(discord.ui.Select):
    """Select one owned account from the current page."""

    def __init__(
        self,
        owner: AccountActionView,
        options: list[discord.SelectOption],
        context: discord.Interaction,
    ) -> None:
        super().__init__(
            placeholder=t(context, "account.manage.select_placeholder"),
            min_values=1,
            max_values=1,
            options=options,
            custom_id=f"account_manage_{owner.action}_select",
            row=0,
        )
        self.owner = owner

    async def callback(self, interaction: discord.Interaction) -> None:
        self.owner.selected_account = self.values[0]
        self.owner.confirm.disabled = False
        self.owner.update_options()
        await interaction.response.edit_message(view=self.owner)


class AccountActionView(EphemeralView):
    """Choose an account for removal or main-account assignment."""

    def __init__(
        self,
        menu: AccountManageView,
        action: str,
        accounts: AccountEntries,
        context: discord.Interaction,
    ) -> None:
        super().__init__(timeout=180)
        self.menu = menu
        self.action = action
        self.accounts = accounts
        self.owner_id = menu.owner_id
        self.page = 0
        self.selected_account: str | None = None
        self.selection = AccountSelect(self, self._options(), context)
        self.add_item(self.selection)
        self.previous.label = t(context, "account.manage.previous")
        self.next.label = t(context, "account.manage.next")
        self.previous.disabled = True
        self.next.disabled = len(accounts) <= _PAGE_SIZE
        confirm_labels = {
            "edit": "account.manage.edit_selected",
            "main": "account.manage.save_main",
            "remove": "account.manage.remove_selected",
            "verify": "account.manage.verify_selected",
        }
        self.confirm.label = t(context, confirm_labels[action])
        self.confirm.style = (
            discord.ButtonStyle.danger
            if action == "remove"
            else discord.ButtonStyle.success
        )
        self.back.label = t(context, "account.manage.back")

    def _options(self) -> list[discord.SelectOption]:
        start = self.page * _PAGE_SIZE
        return [
            discord.SelectOption(
                label=(
                    f"👑 {record.account}"[:100]
                    if record.is_main
                    else record.account[:100]
                ),
                value=record.account,
                default=record.account == self.selected_account,
            )
            for record in self.accounts[start : start + _PAGE_SIZE]
        ]

    def update_options(self) -> None:
        self.selection.options = self._options()

    def _update_page_buttons(self) -> None:
        self.previous.disabled = self.page == 0
        self.next.disabled = self.page >= math.ceil(len(self.accounts) / _PAGE_SIZE) - 1

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await self.send_temporary_response(
            interaction, t(interaction, "account.manage.owner")
        )
        return False

    @discord.ui.button(
        label="Previous",
        style=discord.ButtonStyle.secondary,
        custom_id="account_manage_previous",
        row=1,
    )
    async def previous(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        self.page = max(0, self.page - 1)
        self._update_page_buttons()
        self.update_options()
        await interaction.response.edit_message(view=self)

    @discord.ui.button(
        label="Next",
        style=discord.ButtonStyle.secondary,
        custom_id="account_manage_next",
        row=1,
    )
    async def next(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        self.page = min(math.ceil(len(self.accounts) / _PAGE_SIZE) - 1, self.page + 1)
        self._update_page_buttons()
        self.update_options()
        await interaction.response.edit_message(view=self)

    @discord.ui.button(
        label="Save",
        style=discord.ButtonStyle.success,
        custom_id="account_manage_confirm",
        disabled=True,
        row=2,
    )
    async def confirm(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if self.selected_account is None:
            return
        if self.action == "edit":
            await interaction.response.send_modal(
                AccountEditModal(self.menu, self.selected_account, interaction)
            )
            return
        if self.action == "remove":
            confirmation = AccountRemoveConfirmation(
                self.menu, self.selected_account, interaction
            )
            self.stop()
            await interaction.response.edit_message(
                content=t(
                    interaction,
                    "account.manage.remove_confirmation",
                    account=escape_discord_text(self.selected_account),
                ),
                embed=None,
                view=confirmation,
            )
            return
        if self.action == "verify":
            await interaction.response.defer()
            try:
                attempt = await self.menu.module.account_verification.start(
                    member=self.menu.member.id,
                    account=self.selected_account,
                )
            except VerificationStartError:
                await interaction.edit_original_response(
                    content=t(interaction, "account.manage.verify_unavailable"),
                    embed=None,
                    view=self.menu,
                )
                return
            await interaction.edit_original_response(
                content=t(
                    interaction,
                    "account.manage.verify_started",
                    account=escape_discord_text(self.selected_account),
                ),
                embed=None,
                view=None,
            )
            result = await attempt.wait()
            await interaction.edit_original_response(
                content=t(
                    interaction,
                    (
                        "account.manage.verify_success"
                        if result is VerificationResult.VERIFIED
                        else "account.manage.verify_conflict"
                        if result is VerificationResult.CONFLICT
                        else "account.manage.verify_expired"
                    ),
                    account=escape_discord_text(self.selected_account),
                ),
                embed=(
                    await account_embed(self.menu, interaction)
                    if result is VerificationResult.VERIFIED
                    else None
                ),
                view=self.menu,
            )
            self.stop()
            return
        await interaction.response.defer()
        if not await self.menu.module.game_accounts.set_main(
            guild=self.menu.guild,
            member=self.menu.member.id,
            account=self.selected_account,
        ):
            await interaction.edit_original_response(
                content=t(interaction, "wz.registration.account.error"),
                view=self.menu,
            )
            return
        self.stop()
        await interaction.edit_original_response(
            content=None,
            embed=await account_embed(self.menu, interaction),
            view=self.menu,
        )

    @discord.ui.button(
        label="Back",
        style=discord.ButtonStyle.secondary,
        custom_id="account_manage_back",
        row=2,
    )
    async def back(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        self.stop()
        await interaction.response.edit_message(
            content=None,
            embed=await account_embed(self.menu, interaction),
            view=self.menu,
        )


class AccountRemoveConfirmation(EphemeralView):
    """Require explicit confirmation before removing an account."""

    def __init__(
        self,
        menu: AccountManageView,
        account: str,
        context: discord.Interaction,
    ) -> None:
        super().__init__(timeout=180)
        self.menu = menu
        self.account = account
        self.owner_id = menu.owner_id
        self.confirm.label = t(context, "account.manage.confirm_remove")
        self.back.label = t(context, "account.manage.back")

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await self.send_temporary_response(
            interaction, t(interaction, "account.manage.owner")
        )
        return False

    @discord.ui.button(
        label="Remove",
        style=discord.ButtonStyle.danger,
        custom_id="account_manage_remove_confirm",
    )
    async def confirm(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await interaction.response.defer()
        if not await remove_linked_account(
            guild=self.menu.guild,
            member=self.menu.member,
            module=self.menu.module,
            account=self.account,
        ):
            await interaction.edit_original_response(
                content=t(interaction, "wz.registration.account.error"),
                embed=None,
                view=self.menu,
            )
            return
        self.stop()
        await interaction.edit_original_response(
            content=None,
            embed=await account_embed(self.menu, interaction),
            view=self.menu,
        )

    @discord.ui.button(
        label="Back",
        style=discord.ButtonStyle.secondary,
        custom_id="account_manage_remove_back",
    )
    async def back(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        self.stop()
        await interaction.response.edit_message(
            content=None,
            embed=await account_embed(self.menu, interaction),
            view=self.menu,
        )
