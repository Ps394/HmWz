from __future__ import annotations

import subprocess
import sys
from types import SimpleNamespace
from typing import ClassVar, cast

import discord
import pytest

from hmwz.modules import (
    Contribution,
    Manager,
    ModuleConfigurationError,
    ModuleDescriptor,
    ModuleRegistry,
    bootstrap_modules,
)
from hmwz.modules.registry import resolve_module_factory
from hmwz.modules.bundled import BUNDLED_MODULE_DESCRIPTORS


class RecordingModule:
    created_guild_ids: ClassVar[list[int]] = []

    def __init__(self, guild: discord.Guild) -> None:
        self.guild = guild

    @classmethod
    async def create(cls, guild: discord.Guild, client: object) -> RecordingModule:
        cls.created_guild_ids.append(guild.id)
        return cls(guild)

    async def sync(self, startup: bool = False) -> bool:
        return True


def descriptor(
    key: str,
    **kwargs: object,
) -> ModuleDescriptor:
    return ModuleDescriptor(
        key=key,
        display_name=f"Module {key}",
        version="1.0.0",
        **kwargs,
    )


def test_descriptor_supports_only_optional_contributions() -> None:
    module = descriptor(
        "translation-only",
        i18n=(Contribution(key="translation-only", value=object()),),
    )

    registry = bootstrap_modules((module,), ModuleRegistry())

    assert registry.get("translation-only").module_factory is None
    assert registry.descriptors == (module,)


@pytest.mark.parametrize(
    "field_name",
    ModuleDescriptor.contribution_fields,
)
def test_registry_rejects_colliding_contribution_keys(field_name: str) -> None:
    registry = ModuleRegistry()
    registry.register(
        descriptor(
            "first",
            **{field_name: (Contribution(key="shared", value=object()),)},
        )
    )

    with pytest.raises(ModuleConfigurationError, match=field_name):
        registry.register(
            descriptor(
                "second",
                **{field_name: (Contribution(key="shared", value=object()),)},
            )
        )


def test_registry_rejects_duplicate_module_keys() -> None:
    registry = ModuleRegistry()
    registry.register(descriptor("duplicate"))

    with pytest.raises(ModuleConfigurationError, match="already registered"):
        registry.register(descriptor("duplicate"))


def test_bootstrap_rejects_missing_dependencies_atomically() -> None:
    registry = ModuleRegistry()
    registry.register(descriptor("existing"))

    with pytest.raises(ModuleConfigurationError, match="missing module"):
        registry.bootstrap((descriptor("dependent", dependencies=("missing",)),))

    assert registry.descriptors == (registry.get("existing"),)


def test_bootstrap_orders_dependencies_and_rejects_cycles() -> None:
    registry = ModuleRegistry()
    dependency = descriptor("dependency")
    dependent = descriptor("dependent", dependencies=("dependency",))

    registry.bootstrap((dependent, dependency))

    assert registry.descriptors == (dependency, dependent)

    cyclic = ModuleRegistry()
    with pytest.raises(ModuleConfigurationError, match="cycle"):
        cyclic.bootstrap(
            (
                descriptor("one", dependencies=("two",)),
                descriptor("two", dependencies=("one",)),
            )
        )


@pytest.mark.asyncio
async def test_manager_creates_only_contributed_module_factories() -> None:
    RecordingModule.created_guild_ids.clear()
    registry = ModuleRegistry()
    registry.bootstrap(
        (
            descriptor("empty"),
            descriptor("recording", module_factory=RecordingModule),
        )
    )
    manager = Manager(client=object(), registry=registry)
    guild = cast(discord.Guild, SimpleNamespace(id=123, name="test guild"))

    first = await manager.get_modules(guild)
    second = await manager.get_modules(guild)

    assert first is second
    assert len(first) == 1
    assert RecordingModule.created_guild_ids == [123]


def test_lazy_module_factory_can_be_resolved() -> None:
    resolved = resolve_module_factory("hmwz.modules.module:Module")

    assert resolved.__name__ == "Module"


@pytest.mark.parametrize(
    "module",
    [
        descriptor
        for descriptor in BUNDLED_MODULE_DESCRIPTORS
        if descriptor.module_factory is not None
    ],
    ids=lambda module: module.key,
)
def test_bundled_module_factories_resolve_in_a_fresh_process(
    module: ModuleDescriptor,
) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; "
            "from hmwz.modules.registry import resolve_module_factory; "
            "resolve_module_factory(sys.argv[1])",
            str(module.module_factory),
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_hades_star_is_exposed_by_one_extension_descriptor() -> None:
    hs_descriptors = [
        descriptor
        for descriptor in BUNDLED_MODULE_DESCRIPTORS
        if descriptor.key == "hs"
    ]

    assert len(hs_descriptors) == 1
    hs = hs_descriptors[0]
    assert {contribution.key for contribution in hs.donation_types} == {
        "credit",
        "crystal",
    }
    assert not {
        "hs.account",
        "hs.qs",
        "hs.wz",
    } & {descriptor.key for descriptor in BUNDLED_MODULE_DESCRIPTORS}


def test_bundled_descriptors_do_not_import_feature_packages() -> None:
    feature_packages = (
        "hmwz.modules.registration.module",
        "hmwz.modules.donation.module",
        "hmwz.modules.hs.module",
        "hmwz.modules.hs.qs.module",
        "hmwz.modules.hs.wz.module",
    )

    assert BUNDLED_MODULE_DESCRIPTORS
    assert all(package not in sys.modules for package in feature_packages)
