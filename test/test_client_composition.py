from __future__ import annotations

from types import SimpleNamespace
from typing import cast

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
        "purge",
        "roles-export-members",
        "set-timezone",
        "snapshot",
    }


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
