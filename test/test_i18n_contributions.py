from __future__ import annotations

import ast
import json
from collections.abc import Iterator
from pathlib import Path
from string import Formatter

import pytest

from hmwz.i18n import CommandLocalizations, I18nCatalog, RuntimeLocalizations
from hmwz.i18n import prepare_translation_contributions
from hmwz.i18n.loader import load_translations
from hmwz.modules import (
    Contribution,
    ModuleConfigurationError,
    ModuleDescriptor,
    ModuleRegistry,
    bootstrap_modules,
)
from bot import AVAILABLE_MODULE_DESCRIPTORS as BUNDLED_MODULE_DESCRIPTORS


@pytest.fixture(autouse=True)
def _isolate_translation_catalogs() -> Iterator[None]:
    CommandLocalizations.clear()
    RuntimeLocalizations.clear()
    yield
    CommandLocalizations.clear()
    RuntimeLocalizations.clear()


def _write_catalog(
    directory: Path,
    namespace: str,
    *,
    missing_en: bool = False,
) -> I18nCatalog:
    command_directory = directory / "command"
    runtime_directory = directory / "runtime"
    command_directory.mkdir(parents=True)
    runtime_directory.mkdir(parents=True)

    for language, description in (("de", "Beispiel"), ("en", "Example")):
        if missing_en and language == "en":
            continue
        (command_directory / f"{language}.json").write_text(
            json.dumps(
                {
                    f"command.description.{namespace}.sample": description,
                }
            ),
            encoding="utf-8",
        )
        (runtime_directory / f"{language}.json").write_text(
            json.dumps(
                {
                    f"{namespace}.sample": description,
                }
            ),
            encoding="utf-8",
        )
    return I18nCatalog(directory)


def _descriptor(
    key: str,
    namespace: str,
    catalog: I18nCatalog,
) -> ModuleDescriptor:
    return ModuleDescriptor(
        key=key,
        display_name=f"Module {key}",
        version="1.0.0",
        i18n=(Contribution(key=namespace, value=catalog),),
    )


def test_bootstrap_loads_only_activated_i18n_contributions(
    tmp_path: Path,
) -> None:
    namespace = "test_i18n_active"
    inactive_namespace = "test_i18n_inactive"
    catalog = _write_catalog(tmp_path / "active", namespace)
    inactive_catalog = _write_catalog(tmp_path / "inactive", inactive_namespace)
    inactive = _descriptor("inactive-module", inactive_namespace, inactive_catalog)
    active = _descriptor("active-module", namespace, catalog)
    registry = ModuleRegistry()

    bootstrap_modules((active,), registry)

    assert registry.get("active-module") is active
    assert RuntimeLocalizations["de"][f"{namespace}.sample"] == "Beispiel"
    assert (
        CommandLocalizations["en"][f"command.description.{namespace}.sample"]
        == "Example"
    )
    assert f"{inactive_namespace}.sample" not in RuntimeLocalizations["de"]
    with pytest.raises(LookupError):
        registry.get(inactive.key)


def test_core_catalogs_use_only_hmwz_namespace() -> None:
    source_directory = Path(__file__).parents[1] / "src" / "hmwz" / "i18n"
    runtime = load_translations(source_directory / "runtime")
    command = load_translations(source_directory / "command")

    assert runtime["de"].keys() == runtime["en"].keys()
    assert all(key.startswith("hmwz.") for key in runtime["de"])

    assert command["de"].keys() == command["en"].keys()
    assert all("hmwz" in key.split(".") for key in command["de"])


def test_core_catalogs_preserve_format_placeholders() -> None:
    source_directory = Path(__file__).parents[1] / "src" / "hmwz" / "i18n"

    for category in ("runtime", "command"):
        catalogs = load_translations(source_directory / category)
        for key in catalogs["de"]:
            de_fields = {
                field_name
                for _, field_name, _, _ in Formatter().parse(catalogs["de"][key])
                if field_name
            }
            en_fields = {
                field_name
                for _, field_name, _, _ in Formatter().parse(catalogs["en"][key])
                if field_name
            }
            assert de_fields == en_fields, key


def test_core_runtime_translation_references_are_catalogued() -> None:
    source_directory = Path(__file__).parents[1] / "src" / "hmwz"
    catalogs = load_translations(source_directory / "i18n" / "runtime")
    keys = set(catalogs["de"])
    missing: set[str] = set()

    for path in source_directory.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for call in (node for node in ast.walk(tree) if isinstance(node, ast.Call)):
            if not isinstance(call.func, ast.Name) or call.func.id != "t":
                continue
            if len(call.args) < 2 or not isinstance(call.args[1], ast.Constant):
                continue
            key = call.args[1].value
            if isinstance(key, str) and key not in keys:
                missing.add(key)

    assert not missing


def test_core_locale_str_references_are_catalogued() -> None:
    source_directory = Path(__file__).parents[1] / "src" / "hmwz"
    catalogs = load_translations(source_directory / "i18n" / "command")
    keys = set(catalogs["de"])
    missing: set[str] = set()

    for path in source_directory.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for call in (node for node in ast.walk(tree) if isinstance(node, ast.Call)):
            is_locale_str = (
                isinstance(call.func, ast.Name) and call.func.id == "locale_str"
            ) or (
                isinstance(call.func, ast.Attribute) and call.func.attr == "locale_str"
            )
            if not is_locale_str:
                continue
            key_keyword = next(
                (keyword.value for keyword in call.keywords if keyword.arg == "key"),
                None,
            )
            assert isinstance(key_keyword, ast.Constant), path
            key = key_keyword.value
            assert isinstance(key, str), path
            suffix = ".description" if key.endswith(".description") else ".name"
            normalized = key.removesuffix(suffix)
            candidates = {
                f"command{suffix}.{normalized}",
                f"group{suffix}.{normalized}",
                f"parameter{suffix}.{normalized}",
                f"choice{suffix}.{normalized}",
            }
            if not keys.intersection(candidates):
                missing.add(key)

    assert not missing


def test_bundled_catalog_contributions_are_complete() -> None:
    contributions = (
        (contribution.key, contribution.value)
        for descriptor in BUNDLED_MODULE_DESCRIPTORS
        for contribution in descriptor.i18n
    )

    prepared = prepare_translation_contributions(contributions)

    assert prepared.command
    assert prepared.runtime


def test_bootstrap_rejects_incomplete_language_coverage(
    tmp_path: Path,
) -> None:
    namespace = "test_i18n_incomplete"
    catalog = _write_catalog(tmp_path / "incomplete", namespace, missing_en=True)
    registry = ModuleRegistry()

    with pytest.raises(ModuleConfigurationError, match="lacks command language"):
        bootstrap_modules(
            (_descriptor("incomplete-module", namespace, catalog),),
            registry,
        )

    assert len(registry) == 0
    assert f"{namespace}.sample" not in RuntimeLocalizations.get("de", {})


def test_bootstrap_rejects_overlapping_namespaces_atomically(
    tmp_path: Path,
) -> None:
    parent_namespace = "test_i18n_overlap"
    child_namespace = f"{parent_namespace}.child"
    parent_catalog = _write_catalog(tmp_path / "parent", parent_namespace)
    child_catalog = _write_catalog(tmp_path / "child", child_namespace)
    registry = ModuleRegistry()

    with pytest.raises(ModuleConfigurationError, match="namespaces"):
        bootstrap_modules(
            (
                _descriptor("parent-module", parent_namespace, parent_catalog),
                _descriptor("child-module", child_namespace, child_catalog),
            ),
            registry,
        )

    assert len(registry) == 0
    assert f"{parent_namespace}.sample" not in RuntimeLocalizations.get("de", {})
    assert f"{child_namespace}.sample" not in RuntimeLocalizations.get("de", {})


def test_bootstrap_rejects_duplicate_keys_in_json_catalog(
    tmp_path: Path,
) -> None:
    namespace = "test_i18n_duplicate_json"
    catalog = _write_catalog(tmp_path / "duplicate", namespace)
    duplicate_key = f"{namespace}.sample"
    runtime_file = catalog.directory / "runtime" / "de.json"
    runtime_file.write_text(
        f'{{"{duplicate_key}": "first", "{duplicate_key}": "second"}}',
        encoding="utf-8",
    )
    registry = ModuleRegistry()

    with pytest.raises(ModuleConfigurationError, match="duplicate key"):
        bootstrap_modules(
            (_descriptor("duplicate-json-module", namespace, catalog),),
            registry,
        )

    assert len(registry) == 0
    assert duplicate_key not in RuntimeLocalizations.get("de", {})
