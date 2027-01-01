from __future__ import annotations

import ast
from pathlib import Path

import discord
import pytest

from hmwz.api import create_app
from hmwz.client.composition import compose_commands
from hmwz.database_contracts import prepare_database_manifest
from hmwz.emojis import prepare_emoji_contributions
from hmwz.modules import Contribution, ModuleDescriptor, ModuleRegistry
from hmwz.modules.bundled import HMWZ_CORE_DESCRIPTOR
from bot import AVAILABLE_MODULE_DESCRIPTORS as BUNDLED_MODULE_DESCRIPTORS


SOURCE_DIRECTORY = Path(__file__).parents[1] / "src" / "hmwz"


def _imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def test_hmwz_core_never_imports_hades_star_packages() -> None:
    scanned_paths = (
        *(SOURCE_DIRECTORY / "client").rglob("*.py"),
        *(SOURCE_DIRECTORY / "api").rglob("*.py"),
        *(SOURCE_DIRECTORY / "db").rglob("*.py"),
        *(SOURCE_DIRECTORY / "emojis").rglob("*.py"),
        *(SOURCE_DIRECTORY / "i18n").rglob("*.py"),
    )
    scanned_paths = (*scanned_paths, SOURCE_DIRECTORY / "modules" / "registry.py")
    scanned_paths = (*scanned_paths, SOURCE_DIRECTORY / "modules" / "manager.py")

    forbidden_imports: dict[str, set[str]] = {}
    for path in scanned_paths:
        imports = {
            module
            for module in _imported_modules(path)
            if module == "hs"
            or module.startswith("hs.")
            or module == "hmwz.modules.hs"
            or module.startswith("hs.")
        }
        if imports:
            forbidden_imports[str(path.relative_to(SOURCE_DIRECTORY))] = imports

    assert forbidden_imports == {}


def test_core_infrastructure_has_no_domain_model_or_asset_definitions() -> None:
    forbidden_source_terms = {
        SOURCE_DIRECTORY / "api": ("Qs", "HsQs"),
        SOURCE_DIRECTORY / "db": ("HsQs", "HsWz", "MemberGameAccount"),
        SOURCE_DIRECTORY / "emojis": ("Credit", "Crystal", "Cristall", "qs-station"),
        SOURCE_DIRECTORY / "client": ("HsQs", "HsWz", "MemberGameAccount"),
    }

    violations: dict[str, list[str]] = {}
    for directory, terms in forbidden_source_terms.items():
        for path in directory.rglob("*.py"):
            content = path.read_text(encoding="utf-8")
            found = [term for term in terms if term in content]
            if found:
                violations[str(path.relative_to(SOURCE_DIRECTORY))] = found

    assert violations == {}


def test_hm_models_package_and_references_are_removed() -> None:
    assert not (SOURCE_DIRECTORY / "hm_models").exists()

    references: list[str] = []
    for path in (SOURCE_DIRECTORY.parent.parent / "src").rglob("*.py"):
        content = path.read_text(encoding="utf-8")
        if "hmwz.hm_models" in content or "hm_models" in path.parts:
            references.append(str(path))
    assert references == []


def test_hades_star_code_is_outside_the_hmwz_package() -> None:
    assert not (SOURCE_DIRECTORY / "modules" / "hs").exists()
    assert not (SOURCE_DIRECTORY / "modules" / "registration").exists()
    assert not (SOURCE_DIRECTORY / "modules" / "donation").exists()
    extension_root = SOURCE_DIRECTORY.parent / "hs"
    assert not (extension_root / "donation").exists()
    assert {
        "account",
        "registration",
        "fs",
        "qs",
        "wz",
    } <= {path.name for path in extension_root.iterdir()}


def test_hs_production_code_has_no_shared_donation_imports() -> None:
    source_root = SOURCE_DIRECTORY.parent.parent / "src"
    offenders = [
        path
        for path in source_root.rglob("*.py")
        if "hs.donation" in path.read_text(encoding="utf-8")
    ]
    assert offenders == []


def test_empty_registry_starts_as_core_only() -> None:
    registry = ModuleRegistry()

    assert registry.bootstrap((HMWZ_CORE_DESCRIPTOR,)) == (HMWZ_CORE_DESCRIPTOR,)
    command_names = {command.name for command in compose_commands(registry)}
    assert command_names
    assert "hs" not in command_names
    assert prepare_database_manifest(registry.descriptors).models == ()
    assert prepare_emoji_contributions(registry.descriptors).assets == ()


def test_artificial_module_contributes_only_its_own_contracts() -> None:
    class ExampleGroup(discord.app_commands.Group):
        def __init__(self) -> None:
            super().__init__(name="example", description="Example commands.")

    descriptor = ModuleDescriptor(
        key="example",
        display_name="Example",
        version="1.0.0",
        commands=(Contribution(key="example", value=ExampleGroup),),
    )
    registry = ModuleRegistry()

    registry.bootstrap((HMWZ_CORE_DESCRIPTOR, descriptor))

    names = {command.name for command in compose_commands(registry)}
    assert "example" in names
    assert "hs" not in {item.key for item in registry}


def test_hs_extension_contributions_are_enabled_only_when_active() -> None:
    hs = next(
        descriptor
        for descriptor in BUNDLED_MODULE_DESCRIPTORS
        if descriptor.key == "hs"
    )
    core_registry = ModuleRegistry()
    core_registry.bootstrap((HMWZ_CORE_DESCRIPTOR,))
    hs_registry = ModuleRegistry()
    hs_registry.bootstrap((HMWZ_CORE_DESCRIPTOR, hs))

    core_manifest = prepare_database_manifest(core_registry.descriptors)
    hs_manifest = prepare_database_manifest(hs_registry.descriptors)
    core_emojis = prepare_emoji_contributions(core_registry.descriptors)
    hs_emojis = prepare_emoji_contributions(hs_registry.descriptors)

    assert "hs_qs_events" not in core_manifest.metadata.tables
    assert "hs_qs_events" in hs_manifest.metadata.tables
    with pytest.raises(KeyError):
        core_emojis.get("credit")
    assert hs_emojis.get("credit").name == "credit"


def test_hs_commands_are_available_only_under_one_extension_group() -> None:
    hs = next(
        descriptor
        for descriptor in BUNDLED_MODULE_DESCRIPTORS
        if descriptor.key == "hs"
    )
    registry = ModuleRegistry()
    registry.bootstrap((HMWZ_CORE_DESCRIPTOR, hs))

    command_roots = compose_commands(registry)
    root_names = {command.name for command in command_roots}
    hs_command = next(command for command in command_roots if command.name == "hs")

    assert root_names.isdisjoint({"account", "fs", "qs", "registration", "wz"})
    assert isinstance(hs_command, discord.app_commands.Group)

    commands_by_group = {
        group.name: {command.name for command in group.commands}
        for group in hs_command.commands
        if isinstance(group, discord.app_commands.Group)
    }
    assert all(
        isinstance(group, discord.app_commands.Group) for group in hs_command.commands
    )
    assert commands_by_group == {
        "account": {
            "account-add",
            "account-import",
            "account-remove",
            "account-list",
            "manage",
        },
        "fs": {"setup", "remove", "reset", "snapshot"},
        "qs": {
            "report",
            "withdraw",
            "setup",
            "remove",
            "reset",
            "rush-reset",
            "rush-remove",
            "rush-snapshot",
        },
        "registration": {
            "register",
            "deregister",
            "reset",
            "csv",
            "snapshot",
            "setup",
            "remove",
        },
        "wz": {"setup", "reset-channels", "reset-roles"},
    }
    qs_group = next(
        group
        for group in hs_command.commands
        if isinstance(group, discord.app_commands.Group) and group.name == "qs"
    )
    assert {command.qualified_name for command in qs_group.walk_commands()} == {
        "hs qs report",
        "hs qs withdraw",
        "hs qs setup",
        "hs qs remove",
        "hs qs reset",
        "hs qs rush-reset",
        "hs qs rush-remove",
        "hs qs rush-snapshot",
    }
    assert {
        command.callback.__module__
        for command in qs_group.commands
        if isinstance(command, discord.app_commands.Command)
    } == {
        "hs.qs.commands.eruption.remove",
        "hs.qs.commands.eruption.report",
        "hs.qs.commands.eruption.reset",
        "hs.qs.commands.eruption.setup",
        "hs.qs.commands.eruption.withdraw",
        "hs.qs.commands.donation.remove",
        "hs.qs.commands.donation.reset",
        "hs.qs.commands.donation.snapshot",
    }
    fs_group = next(
        group
        for group in hs_command.commands
        if isinstance(group, discord.app_commands.Group) and group.name == "fs"
    )
    assert {command.qualified_name for command in fs_group.walk_commands()} == {
        "hs fs setup",
        "hs fs remove",
        "hs fs reset",
        "hs fs snapshot",
    }
    assert {
        command.callback.__module__
        for command in fs_group.commands
        if isinstance(command, discord.app_commands.Command)
    } == {
        "hs.fs.commands.setup.config.command",
        "hs.fs.commands.setup.remove",
        "hs.fs.commands.reset",
        "hs.fs.commands.snapshot",
    }
    assert all(
        isinstance(command, discord.app_commands.Command)
        for group in hs_command.commands
        for command in group.commands
    )


def test_hs_api_router_is_available_only_with_active_extension() -> None:
    hs = next(
        descriptor
        for descriptor in BUNDLED_MODULE_DESCRIPTORS
        if descriptor.key == "hs"
    )
    inactive_registry = ModuleRegistry()
    inactive_registry.bootstrap((HMWZ_CORE_DESCRIPTOR,))
    active_registry = ModuleRegistry()
    active_registry.bootstrap((HMWZ_CORE_DESCRIPTOR, hs))

    class ApplicationStub:
        is_ready = staticmethod(lambda: True)

        @staticmethod
        def get_guild(guild_id: int) -> None:
            del guild_id
            return None

    inactive_app = create_app(
        ApplicationStub(),
        token="test-token",
        module_registry=inactive_registry,
    )
    active_app = create_app(
        ApplicationStub(),
        token="test-token",
        module_registry=active_registry,
    )

    assert "/v1/qs/guilds/{guild_id}/events" not in inactive_app.openapi()["paths"]
    assert "/v1/qs/guilds/{guild_id}/events" in active_app.openapi()["paths"]
