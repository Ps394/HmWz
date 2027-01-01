from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path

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
