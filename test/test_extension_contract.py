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
from bot import AVAILABLE_MODULE_DESCRIPTORS as BUNDLED_MODULE_DESCRIPTORS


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


class ChildRecordingModule(RecordingModule):
    pass


class CompositeRecordingModule(RecordingModule):
    def __init__(self, guild: discord.Guild) -> None:
        super().__init__(guild)
        self.child = ChildRecordingModule(guild)

    @property
    def submodules(self) -> tuple[ChildRecordingModule, ...]:
        return (self.child,)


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


@pytest.mark.asyncio
async def test_manager_resolves_nested_composite_modules() -> None:
    registry = ModuleRegistry()
    registry.bootstrap(
        (descriptor("composite", module_factory=CompositeRecordingModule),)
    )
    manager = Manager(client=object(), registry=registry)
    guild = cast(discord.Guild, SimpleNamespace(id=123, name="test guild"))

    composite = (await manager.get_modules(guild))[0]

    assert isinstance(composite, CompositeRecordingModule)
    assert await manager.get_module(guild, ChildRecordingModule) is composite.child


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
    assert {contribution.key for contribution in hs.commands} == {"hs"}
    assert not {"registration", "donation", "hs.account", "hs.qs", "hs.wz"} & {
        descriptor.key for descriptor in BUNDLED_MODULE_DESCRIPTORS
    }


def test_bundled_descriptors_do_not_import_feature_packages() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; import bot; "
            "packages = ('hs.commands', 'hs.account.commands', "
            "'hs.registration.commands', 'hs.donation.commands', "
            "'hs.qs.commands', 'hs.wz.commands', 'hs.module', "
            "'hs.registration.module', 'hs.donation.module', "
            "'hs.qs.module', 'hs.wz.module'); "
            "assert not set(packages).intersection(sys.modules)",
        ],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


@pytest.mark.asyncio
async def test_hades_star_composes_all_guild_submodules(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import hs.module as hs_module
    from hmwz.modules.module import Module

    calls: list[str] = []

    class FakeAccountProvider:
        async def migrate_schema(self) -> bool:
            calls.append("account.sync")
            return True

    class FakeChild:
        def __init__(self, key: str) -> None:
            self.key = key
            self.qs = object()
            self.bases = object()
            self.publisher = object()

        async def sync(self, startup: bool = False) -> bool:
            calls.append(f"{self.key}.sync")
            return True

        async def ensure(self) -> bool:
            calls.append(f"{self.key}.ensure")
            return True

        async def on_guild_join(self, guild: discord.Guild) -> bool:
            calls.append(f"{self.key}.join")
            return True

        async def close(self) -> None:
            calls.append(f"{self.key}.close")

    def initialize(module: object, guild: discord.Guild, client: object) -> None:
        module.guild = guild  # type: ignore[attr-defined]
        module.client = client  # type: ignore[attr-defined]
        module.database = client.database  # type: ignore[attr-defined, union-attr]

    monkeypatch.setattr(Module, "__init__", initialize)
    monkeypatch.setattr(
        hs_module,
        "MemberGameAccountRepository",
        lambda database: FakeAccountProvider(),
    )
    for attribute, key in (
        ("RegistrationModule", "registration"),
        ("QsModule", "qs"),
        ("WzModule", "wz"),
        ("DonationModule", "donation"),
    ):
        monkeypatch.setattr(
            hs_module,
            attribute,
            lambda guild, client, key=key: FakeChild(key),
        )

    guild = cast(discord.Guild, SimpleNamespace(id=123, name="test guild"))
    client = SimpleNamespace(database=object(), resources=object())
    module = hs_module.HadesStarModule(guild, client)

    assert await module.sync(startup=True)
    assert await module.ensure()
    assert await module.on_guild_join(guild)
    await module.close()
    assert len(module.submodules) == 4
    assert calls == [
        "account.sync",
        "registration.sync",
        "qs.sync",
        "wz.sync",
        "donation.sync",
        "registration.ensure",
        "qs.ensure",
        "wz.ensure",
        "donation.ensure",
        "registration.join",
        "qs.join",
        "wz.join",
        "donation.join",
        "registration.close",
        "qs.close",
        "wz.close",
        "donation.close",
    ]
