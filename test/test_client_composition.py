from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock

import discord
import pytest

from hmwz.client import Client
from hmwz.client.snapshots import (
    SnapshotDocument,
    SnapshotProcessorContribution,
    compose_snapshot_contributions,
)
from hmwz.modules import Contribution, ModuleDescriptor, ModuleRegistry


class ExampleGroup(discord.app_commands.Group):
    def __init__(self) -> None:
        super().__init__(name="example", description="Example commands.")


class RecordingProcessor:
    def __init__(self, module: object) -> None:
        self.module = module

    async def process(self, document: SnapshotDocument) -> bool:
        return document.payload.get("accepted") is True


@pytest.mark.asyncio
async def test_client_registers_exactly_active_command_contributions() -> None:
    registry = ModuleRegistry()
    registry.bootstrap(
        (
            ModuleDescriptor(
                key="example",
                display_name="Example",
                version="1.0.0",
                commands=(Contribution(key="example", value=ExampleGroup),),
            ),
        )
    )
    client = Client(module_registry=registry)

    await client.register_commands()

    assert client.CommandTree.get_command("example") is not None
    assert tuple(command.name for command in client.CommandTree.walk_commands()) == (
        "example",
    )


@pytest.mark.asyncio
async def test_client_registers_hs_commands_under_one_top_level_group() -> None:
    from bot import AVAILABLE_MODULE_DESCRIPTORS
    from hmwz.modules.bundled import HMWZ_CORE_DESCRIPTOR

    hs = next(
        descriptor
        for descriptor in AVAILABLE_MODULE_DESCRIPTORS
        if descriptor.key == "hs"
    )
    registry = ModuleRegistry()
    registry.bootstrap((HMWZ_CORE_DESCRIPTOR, hs))
    client = Client(module_registry=registry)

    await client.register_commands()

    root = client.CommandTree.get_command("hs")
    assert isinstance(root, discord.app_commands.Group)
    assert {command.name for command in client.CommandTree.get_commands()} == {
        "about-bot",
        "help",
        "hs",
        "purge",
        "roles-export-members",
        "set-timezone",
        "snapshot",
    }
    assert {command.name for command in root.commands} == {
        "account",
        "fs",
        "qs",
        "registration",
        "wz",
    }
    qs = next(command for command in root.commands if command.name == "qs")
    assert isinstance(qs, discord.app_commands.Group)
    assert tuple(command.qualified_name for command in qs.walk_commands()) == (
        "hs qs report",
        "hs qs withdraw",
        "hs qs setup",
        "hs qs remove",
        "hs qs reset",
        "hs qs rush-reset",
        "hs qs rush-remove",
        "hs qs rush-snapshot",
    )


def test_qs_command_areas_are_composed_once() -> None:
    from hs.qs.commands import QsGroup
    from hs.qs.commands.donation import DONATION_COMMANDS
    from hs.qs.commands.eruption import ERUPTION_COMMANDS

    first = QsGroup()
    second = QsGroup()

    assert {command.name for command in DONATION_COMMANDS} == {
        "rush-reset",
        "rush-remove",
        "rush-snapshot",
    }
    assert len(first.commands) == len(ERUPTION_COMMANDS) + len(DONATION_COMMANDS)
    assert len({command.name for command in first.commands}) == 8
    assert {command.name for command in second.commands} == {
        "report",
        "withdraw",
        "setup",
        "remove",
        "reset",
        "rush-reset",
        "rush-remove",
        "rush-snapshot",
    }


@pytest.mark.asyncio
async def test_client_accepts_an_empty_module_registry() -> None:
    client = Client(module_registry=ModuleRegistry())

    await client.register_commands()

    assert client.api_server is None
    assert client.registered_commands == 0
    assert tuple(client.CommandTree.walk_commands()) == ()


def test_hmwz_core_commands_are_a_descriptor_contribution() -> None:
    from hmwz.modules.bundled import HMWZ_CORE_DESCRIPTOR

    assert {item.key for item in HMWZ_CORE_DESCRIPTOR.commands} == {
        "about-bot",
        "help",
        "purge",
        "roles-export-members",
        "set-timezone",
        "snapshot",
    }


@pytest.mark.asyncio
async def test_core_help_is_registered_on_the_command_tree() -> None:
    from hmwz.modules.bundled import HMWZ_CORE_DESCRIPTOR

    registry = ModuleRegistry()
    registry.bootstrap((HMWZ_CORE_DESCRIPTOR,))
    client = Client(module_registry=registry)

    await client.register_commands()

    assert client.CommandTree.get_command("help") is not None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("locale", "title", "description_fragment", "permissions_heading"),
    [
        ("de", "HmWz-Hilfe", "modularer Discord-Bot", "**Berechtigungen**"),
        ("en-US", "HmWz help", "modular Discord bot", "**Permissions**"),
    ],
)
async def test_help_shows_localized_core_commands_privately(
    monkeypatch: pytest.MonkeyPatch,
    locale: str,
    title: str,
    description_fragment: str,
    permissions_heading: str,
) -> None:
    from hmwz.client.commands import Help
    from hmwz.i18n import RuntimeLocalizations
    from hmwz.i18n.loader import load_translations
    from hmwz.modules.bundled import HMWZ_CORE_DESCRIPTOR

    directory = Path(__file__).parents[1] / "src" / "hmwz" / "i18n" / "runtime"
    for language, catalog in load_translations(directory).items():
        monkeypatch.setitem(RuntimeLocalizations, language, catalog)

    send_message = AsyncMock()
    interaction = cast(
        discord.Interaction,
        SimpleNamespace(
            locale=locale,
            response=SimpleNamespace(send_message=send_message),
        ),
    )

    await Help.callback(interaction)

    send_message.assert_awaited_once()
    kwargs = send_message.await_args.kwargs
    assert kwargs["ephemeral"] is True
    embeds = kwargs["embeds"]
    assert len(embeds) == 5
    assert all(isinstance(embed, discord.Embed) for embed in embeds)
    overview = embeds[0]
    assert overview.title == title
    assert overview.description is not None
    assert description_fragment in overview.description
    descriptions = {embed.title: embed.description for embed in embeds[1:]}
    assert set(descriptions) == {
        "/purge",
        "/roles-export-members",
        "/set-timezone",
        "/snapshot config",
    }
    assert {name[1:].split()[0] for name in descriptions} == {
        item.key
        for item in HMWZ_CORE_DESCRIPTOR.commands
        if item.key not in {"help", "about-bot"}
    }
    assert all(
        value and not value.startswith("hmwz.") for value in descriptions.values()
    )
    assert all(
        value
        and value.count("\n\n") >= 2
        and f"\n\n{permissions_heading}\n" in value
        and len(value) <= 4096
        for value in descriptions.values()
    )
    assert all(
        option in descriptions["/purge"]
        for option in (
            "`limit`",
            "500",
            "`ignore_bots`",
            "`ignore_pinned`",
            "`ephemeral`",
        )
    )
    assert "CSV" in descriptions["/roles-export-members"]
    assert "`Europe/Berlin`" in descriptions["/set-timezone"]
    assert sum(map(len, embeds)) <= 6000


@pytest.mark.asyncio
async def test_snapshot_processors_are_composed_with_their_guild_module() -> None:
    registry = ModuleRegistry()
    registry.bootstrap(
        (
            ModuleDescriptor(
                key="example",
                display_name="Example",
                version="1.0.0",
                snapshot_processors=(
                    Contribution(
                        key="example.recording",
                        value=SnapshotProcessorContribution(
                            snapshot_type="example.event",
                            factory=RecordingProcessor,
                        ),
                    ),
                ),
            ),
        )
    )
    module = cast(object, SimpleNamespace(name="guild module"))
    guild = cast(discord.Guild, SimpleNamespace(id=1, name="guild"))
    context = cast(object, SimpleNamespace())

    processors, _, _ = compose_snapshot_contributions(
        registry,
        module_instances={"example": cast(object, module)},
        context=cast(object, context),
        guild=guild,
    )

    processor = processors.get("example", "example.event")
    assert processor is not None
    assert processor.module is module
    assert await processor.process(
        SnapshotDocument(
            source_type="test",
            source_id="1",
            payload={"accepted": True},
            guild_id=1,
        )
    )


def test_inactive_lazy_snapshot_contribution_is_not_imported() -> None:
    inactive = ModuleDescriptor(
        key="inactive",
        display_name="Inactive",
        version="1.0.0",
        snapshot_processors=(
            Contribution(
                key="inactive.event",
                value="missing.snapshot.module:Processor",
            ),
        ),
    )
    registry = ModuleRegistry()
    registry.bootstrap(())

    processors, _, _ = compose_snapshot_contributions(
        registry,
        module_instances={},
        context=cast(object, SimpleNamespace()),
        guild=cast(discord.Guild, SimpleNamespace(id=1, name="guild")),
    )

    assert inactive.snapshot_processors
    assert processors.module_keys() == ()


def test_snapshot_processor_collisions_are_rejected() -> None:
    first = RecordingProcessor(SimpleNamespace())
    second = RecordingProcessor(SimpleNamespace())
    registry = ModuleRegistry()
    registry.bootstrap(
        (
            ModuleDescriptor(
                key="example",
                display_name="Example",
                version="1.0.0",
                snapshot_processors=(
                    Contribution(
                        key="first",
                        value=SnapshotProcessorContribution(
                            snapshot_type="example.event",
                            processor=first,
                        ),
                    ),
                    Contribution(
                        key="second",
                        value=SnapshotProcessorContribution(
                            snapshot_type="example.event",
                            processor=second,
                        ),
                    ),
                ),
            ),
        )
    )

    with pytest.raises(
        RuntimeError,
        match="more than once",
    ):
        compose_snapshot_contributions(
            registry,
            module_instances={},
            context=cast(object, SimpleNamespace()),
            guild=cast(discord.Guild, SimpleNamespace(id=1, name="guild")),
        )
