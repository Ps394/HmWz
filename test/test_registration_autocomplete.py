from __future__ import annotations

from unittest.mock import AsyncMock
from types import SimpleNamespace
from unittest.mock import Mock
from typing import cast

import discord
import pytest

from hmwz.modules.hs.account.commands import list as account_list_commands
from hmwz.modules.hs.account.commands import remove as account_remove_commands
from hmwz.modules.hs.account.commands import AccountGroup
from hmwz.modules.hs.account.commands.manage import (
    AccountManageView,
    _main_affirmative,
    account_manage,
)
from hmwz.i18n import CommandLocalizations
from hmwz.modules.registration.commands.autocomplete import (
    linked_accounts,
    registered_accounts,
    registration_roles,
)
from hmwz.modules.registration.commands.deregister import deregister
from hmwz.modules.registration.commands.register import register

account_list = account_list_commands.account_list
account_remove = account_remove_commands.account_remove


def test_account_commands_have_an_independent_root_group() -> None:
    group = AccountGroup()

    assert group.name == "account"
    assert (
        CommandLocalizations["de"]["group.description.account.group"]
        == "Account-Befehle"
    )
    assert {command.name for command in group.commands} == {
        "account-add",
        "account-import",
        "account-list",
        "account-remove",
        "manage",
    }


@pytest.fixture
def autocomplete_interaction() -> discord.Interaction:
    member = Mock(spec=discord.Member)
    member.id = 123
    member.display_name = "Player One"
    roles = {
        10: SimpleNamespace(id=10, name="Raid"),
        20: SimpleNamespace(id=20, name="Casual"),
    }
    server_guild = Mock(spec=discord.Guild)
    server_guild.get_role.side_effect = roles.get

    class ModuleManager:
        async def get_module(
            self, _guild: discord.Guild, _module_type: type
        ) -> SimpleNamespace:
            return module

    class Accounts:
        async def get(
            self,
            *,
            guild: discord.Guild,
            member: int,
        ) -> tuple[SimpleNamespace, ...]:
            assert guild is server_guild
            assert member == 123
            return (
                SimpleNamespace(account="Main Account", is_main=True),
                SimpleNamespace(account="Alt Account", is_main=False),
            )

    class Registrations:
        async def get(
            self,
            *,
            guild: discord.Guild,
            member: int,
            channel_id: int | None = None,
        ) -> tuple[SimpleNamespace, ...]:
            assert guild is server_guild
            assert member == 123
            assert channel_id == 456
            return (
                SimpleNamespace(account="", role=20),
                SimpleNamespace(account="Alt Account", role=10),
            )

    class Roles:
        async def get(
            self, *, guild: discord.Guild, channel_id: int | None = None
        ) -> tuple[SimpleNamespace, ...]:
            assert guild is server_guild
            assert channel_id == 456
            return (
                SimpleNamespace(role=10),
                SimpleNamespace(role=20),
                SimpleNamespace(role=30),
            )

    module = SimpleNamespace(
        game_accounts=Accounts(),
        registrations=Registrations(),
        roles=Roles(),
    )
    interaction = Mock(spec=discord.Interaction)
    interaction.guild = server_guild
    interaction.channel_id = 456
    interaction.user = member
    interaction.client = SimpleNamespace(module_manager=ModuleManager())
    return cast(discord.Interaction, interaction)


@pytest.mark.asyncio
async def test_account_autocomplete_is_scoped_to_registration_state(
    autocomplete_interaction: discord.Interaction,
) -> None:
    linked = await linked_accounts(autocomplete_interaction, "")
    registered = await registered_accounts(autocomplete_interaction, "alt")

    assert [choice.value for choice in linked] == ["Main Account", "Alt Account"]
    assert [choice.name for choice in linked] == [
        "Main Account",
        "Alt Account",
    ]
    assert [choice.value for choice in registered] == ["Alt Account"]
    assert registered[0].name == "Alt Account"
    registered_by_display_name = await registered_accounts(
        autocomplete_interaction, "player"
    )
    assert registered_by_display_name == []
    linked_by_display_name = await linked_accounts(autocomplete_interaction, "player")
    assert linked_by_display_name == []


@pytest.mark.asyncio
async def test_registration_role_autocomplete_only_offers_configured_roles(
    autocomplete_interaction: discord.Interaction,
) -> None:
    choices = await registration_roles(autocomplete_interaction, "rai")

    assert [(choice.name, choice.value) for choice in choices] == [("Raid", "10")]


def test_register_and_deregister_expose_autocomplete_options() -> None:
    assert register._params["account"].autocomplete is not None
    assert register._params["role"].autocomplete is not None
    assert register._params["role"].type.name == "string"
    assert deregister._params["account"].autocomplete is not None
    assert set(deregister._params) == {"account"}
    assert account_remove._params["account"].autocomplete is not None


@pytest.mark.asyncio
async def test_account_list_embed_lists_only_linked_accounts_and_main() -> None:
    member = Mock(spec=discord.Member)
    member.id = 123
    member.display_name = "Player One"
    member.display_avatar = None
    member.color = discord.Color.blurple()
    guild = Mock(spec=discord.Guild)

    class GameAccounts:
        async def get(
            self, *, guild: discord.Guild, member: int
        ) -> tuple[SimpleNamespace, ...]:
            assert member == 123
            return (
                SimpleNamespace(account="Main Account", is_main=True),
                SimpleNamespace(account="Alt Account", is_main=False),
            )

    class ModuleManager:
        async def get_module(
            self, _guild: discord.Guild, _module_type: type
        ) -> SimpleNamespace:
            return SimpleNamespace(game_accounts=GameAccounts())

    interaction = Mock(spec=discord.Interaction)
    interaction.guild = guild
    interaction.user = member
    interaction.client = SimpleNamespace(module_manager=ModuleManager())
    interaction.response.defer = AsyncMock()
    interaction.followup.send = AsyncMock()

    await account_list.callback(interaction)

    embed = interaction.followup.send.await_args.kwargs["embed"]
    assert "Player One" not in embed.description
    assert "Discord-Anzeigename" not in embed.description
    assert "👑 **Main:** Main Account" in embed.description
    assert "Alt Account" in embed.description
    assert interaction.followup.send.await_args.kwargs["ephemeral"] is True


@pytest.mark.asyncio
async def test_register_rejects_unlinked_pseudo_display_name() -> None:
    member = Mock(spec=discord.Member)
    member.id = 123
    member.display_name = "Player One"
    guild = Mock(spec=discord.Guild)
    module = SimpleNamespace(
        game_accounts=SimpleNamespace(get=AsyncMock(return_value=None)),
        roles=SimpleNamespace(get=AsyncMock(return_value=(SimpleNamespace(role=456),))),
    )

    class ModuleManager:
        async def get_module(
            self, _guild: discord.Guild, _module_type: type
        ) -> SimpleNamespace:
            return module

    interaction = Mock(spec=discord.Interaction)
    interaction.guild = guild
    interaction.user = member
    interaction.client = SimpleNamespace(module_manager=ModuleManager())
    interaction.response.defer = AsyncMock()
    interaction.followup.send = AsyncMock()

    await register.callback(interaction, member.display_name, "456")

    module.game_accounts.get.assert_awaited_once_with(
        guild=guild, member=member.id, account=member.display_name
    )
    interaction.response.defer.assert_awaited_once_with(ephemeral=True)
    assert "zuerst" in interaction.followup.send.await_args.args[0]


@pytest.mark.asyncio
async def test_account_manage_opens_private_panel_and_highlights_main() -> None:
    member = Mock(spec=discord.Member)
    member.id = 123
    member.name = "player"
    member.display_avatar = None
    member.color = discord.Color.blurple()
    guild = Mock(spec=discord.Guild)
    module = SimpleNamespace(
        game_accounts=SimpleNamespace(
            get=AsyncMock(
                return_value=(
                    SimpleNamespace(account="Main", is_main=True),
                    SimpleNamespace(account="Alt", is_main=False),
                )
            )
        )
    )

    class ModuleManager:
        async def get_module(
            self, _guild: discord.Guild, _module_type: type
        ) -> SimpleNamespace:
            return module

    interaction = Mock(spec=discord.Interaction)
    interaction.guild = guild
    interaction.user = member
    interaction.client = SimpleNamespace(module_manager=ModuleManager())
    interaction.response.send_message = AsyncMock()
    interaction.original_response = AsyncMock(return_value=Mock(spec=discord.Message))

    await account_manage.callback(interaction)

    kwargs = interaction.response.send_message.await_args.kwargs
    assert kwargs["ephemeral"] is True
    assert isinstance(kwargs["view"], AccountManageView)
    assert "👑 **Main:** Main" in kwargs["embed"].description
    assert "Alt" in kwargs["embed"].description


def test_account_main_input_is_optional_and_bilingual() -> None:
    assert _main_affirmative("") is False
    assert _main_affirmative("nein") is False
    assert _main_affirmative("yes") is True
    assert _main_affirmative("ja") is True
    assert _main_affirmative("perhaps") is None
