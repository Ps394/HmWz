from pathlib import Path
from types import SimpleNamespace
from typing import cast

import discord
import pytest

from hmwz.i18n import t
from hmwz.i18n.loader import load_translation, load_translations


def test_load_translation_reads_utf8_and_normalizes_values(tmp_path: Path) -> None:
    translation_file = tmp_path / "de.json"
    translation_file.write_text(
        '{"greeting": "Grüß dich", "count": 2}', encoding="utf-8"
    )

    assert load_translation(translation_file) == {
        "greeting": "Grüß dich",
        "count": "2",
    }


@pytest.mark.parametrize("content", ['["not", "an", "object"]', "null", '"text"'])
def test_load_translation_rejects_non_object_json(tmp_path: Path, content: str) -> None:
    translation_file = tmp_path / "invalid.json"
    translation_file.write_text(content, encoding="utf-8")

    with pytest.raises(TypeError, match="must contain an object"):
        load_translation(translation_file)


def test_load_translations_loads_json_catalogs_in_filename_order(
    tmp_path: Path,
) -> None:
    (tmp_path / "en.json").write_text('{"greeting": "Hello"}', encoding="utf-8")
    (tmp_path / "de.json").write_text('{"greeting": "Hallo"}', encoding="utf-8")
    (tmp_path / "ignored.txt").write_text("not json", encoding="utf-8")

    assert load_translations(tmp_path) == {
        "de": {"greeting": "Hallo"},
        "en": {"greeting": "Hello"},
    }


def test_runtime_translation_reports_missing_key_once(
    caplog: pytest.LogCaptureFixture,
) -> None:
    guild = cast(
        discord.Guild,
        SimpleNamespace(preferred_locale=discord.Locale.american_english),
    )

    with caplog.at_level("WARNING"):
        assert t(guild, "test.logging.missing_translation") == (
            "test.logging.missing_translation"
        )
        assert t(guild, "test.logging.missing_translation") == (
            "test.logging.missing_translation"
        )

    assert caplog.text.count("test.logging.missing_translation") == 1


@pytest.mark.parametrize("language", ["de", "en"])
def test_registration_runtime_catalog_uses_independent_namespace(language: str) -> None:
    modules = Path(__file__).resolve().parents[1] / "src" / "hmwz" / "modules"
    catalogs = load_translations(modules / "registration" / "i18n" / "runtime")
    catalog = catalogs[language]

    assert catalog.keys() == catalogs["de"].keys() == catalogs["en"].keys()
    assert all(key.startswith("registration.") for key in catalog)
    assert not any(
        key.startswith(("qs.", "wz.", "account."))
        for key in catalog
    )
    assert {
        "registration.csv.error",
        "registration.reset.success",
        "registration.snapshot.destination",
        "registration.setup.config.back",
        "registration.setup.config.edit_export_channel",
        "registration.setup.remove.not_configured",
        "registration.setup.remove.partial_failure",
        "registration.setup.remove.success",
    } <= catalog.keys()


@pytest.mark.parametrize("language", ["de", "en"])
def test_hs_submodule_runtime_catalogs_use_independent_namespaces(
    language: str,
) -> None:
    modules = Path(__file__).resolve().parents[1] / "src" / "hmwz" / "modules"
    hs = modules / "hs"

    qs_catalog = load_translation(
        hs / "qs" / "i18n" / "runtime" / f"{language}.json"
    )
    wz_catalog = load_translation(
        hs / "wz" / "i18n" / "runtime" / f"{language}.json"
    )
    account_catalog = load_translation(
        hs / "account" / "i18n" / "runtime" / f"{language}.json"
    )

    assert all(key.startswith("qs.") for key in qs_catalog)
    assert all(key.startswith("wz.") for key in wz_catalog)
    assert all(key.startswith("account.") for key in account_catalog)
    assert not qs_catalog.keys() & wz_catalog.keys()
    assert not qs_catalog.keys() & account_catalog.keys()
    assert not wz_catalog.keys() & account_catalog.keys()


@pytest.mark.parametrize(
    ("submodule", "prefix"),
    [("qs", "qs"), ("wz", "wz"), ("account", "account")],
)
def test_hs_submodule_command_catalogs_match_languages(
    submodule: str,
    prefix: str,
) -> None:
    modules = Path(__file__).resolve().parents[1] / "src" / "hmwz" / "modules"
    catalogs = load_translations(modules / "hs" / submodule / "i18n" / "command")

    de_keys = catalogs["de"].keys()
    en_keys = catalogs["en"].keys()
    assert de_keys == en_keys
    assert all(
        f".{prefix}." in key
        for key in catalogs["de"]
    )
