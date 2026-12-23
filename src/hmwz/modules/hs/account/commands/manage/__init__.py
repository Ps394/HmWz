"""Interactive account-management command."""

from __future__ import annotations

import logging
import math

import discord
from discord import Interaction, app_commands

from hmwz.i18n import t
from hmwz.modules.registration.module import RegistrationModule
from hmwz.ui.components.ephemeral_view import EphemeralView
from hmwz.ui.embeds import create_embed
from hmwz.ui.messages import (
    send_followup,
    send_interaction_response,
    send_modal,
)
from hmwz.utils.interactions import log_interaction
from hmwz.utils.text import escape_discord_text

from ..common import command_description, get_member_context
from ..operations import remove_linked_account

_logger = logging.getLogger(__name__)
_PAGE_SIZE = 25


def _main_affirmative(value: str) -> bool | None:
    normalized = value.strip().casefold()
    if normalized in {"", "no", "nein", "false", "0"}:
        return False
    if normalized in {"yes", "ja", "true", "1"}:
        return True
    return None


async def _account_records(
    view: AccountManageView,
) -> tuple[tuple[str, bool], ...]:
    records = await view.module.game_accounts.get(
        guild=view.guild, member=view.member.id
    )
    return tuple(
        (record.account, record.is_main) for record in records or ()
    )


async def account_embed(
    view: AccountManageView, context: discord.Interaction
) -> discord.Embed:
    """Build the current account list with the main account highlighted."""
    accounts = await _account_records(view)
    lines = [
        t(
            context,
            "account.manage.main_entry"
            if is_main
            else "account.manage.account_entry",
            account=escape_discord_text(account),
        )
        for account, is_main in accounts
    ]
    description = "\n".join(lines) if lines else t(context, "account.manage.none")
    return create_embed(
        title=t(context, "account.manage.title"),
        description=description,
        color=view.member.color
        if view.member.color.value
        else discord.Color.blurple(),
        client_avatar=view.member.display_avatar,
    )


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
        is_main = _main_affirmative(self.make_main.value)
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
        accounts: tuple[tuple[str, bool], ...],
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
        confirm_label = (
            "account.manage.save_main"
            if action == "main"
            else "account.manage.remove_selected"
        )
        self.confirm.label = t(context, confirm_label)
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
                label=f"👑 {account}"[:100] if is_main else account[:100],
                value=account,
                default=account == self.selected_account,
            )
            for account, is_main in self.accounts[start : start + _PAGE_SIZE]
        ]

    def update_options(self) -> None:
        self.selection.options = self._options()

    def _update_page_buttons(self) -> None:
        self.previous.disabled = self.page == 0
        self.next.disabled = (
            self.page >= math.ceil(len(self.accounts) / _PAGE_SIZE) - 1
        )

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
        self.page = min(
            math.ceil(len(self.accounts) / _PAGE_SIZE) - 1, self.page + 1
        )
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


class AccountManageView(EphemeralView):
    """Private account overview with add, remove, and main-account actions."""

    def __init__(
        self,
        *,
        guild: discord.Guild,
        member: discord.Member,
        module: RegistrationModule,
        context: discord.Interaction,
    ) -> None:
        super().__init__(timeout=300)
        self.guild = guild
        self.member = member
        self.module = module
        self.owner_id = member.id
        labels = {
            "account_manage_add": "account.manage.add",
            "account_manage_remove": "account.manage.remove",
            "account_manage_main": "account.manage.set_main",
        }
        for item in self.children:
            if (
                isinstance(item, discord.ui.Button)
                and item.custom_id in labels
            ):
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
    async def add(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await send_modal(interaction, AccountAddModal(self, interaction))

    async def open_action(
        self, interaction: discord.Interaction, action: str
    ) -> None:
        accounts = await _account_records(self)
        if not accounts:
            await self.send_temporary_response(
                interaction, t(interaction, "account.manage.none")
            )
            return
        view = AccountActionView(self, action, accounts, interaction)
        self.stop()
        await interaction.response.edit_message(
            content=t(
                interaction,
                "account.manage.select_main"
                if action == "main"
                else "account.manage.select_remove",
            ),
            embed=None,
            view=view,
        )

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


__all__ = ["account_manage"]
