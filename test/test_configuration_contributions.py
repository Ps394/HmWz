from __future__ import annotations

import json
from pathlib import Path

import pytest

from hmwz.configuration import (
    ConfigurationError,
    configure_runtime,
    resolve_configuration,
)
from hmwz.configuration_contracts import (
    ConfigurationContribution,
    ConfigurationSchema,
)
from bot import AVAILABLE_MODULE_DESCRIPTORS as BUNDLED_MODULE_DESCRIPTORS
from hs.configuration import migrate_hadesstar_activation
from hmwz.modules.protocols import Contribution, ModuleDescriptor
from hmwz.token_storage import Token


def _descriptor(
    key: str,
    *,
    contribution: ConfigurationContribution | None = None,
    dependencies: tuple[str, ...] = (),
) -> ModuleDescriptor:
    contributions = (
        (Contribution(key=key, value=contribution),) if contribution is not None else ()
    )
    return ModuleDescriptor(
        key=key,
        display_name=key,
        version="1.0.0",
        dependencies=dependencies,
        configuration=contributions,
    )


def test_core_configuration_starts_without_extensions() -> None:
    resolved = resolve_configuration(
        {
            "hmwz": {},
            "extensions": {},
        },
        BUNDLED_MODULE_DESCRIPTORS,
    )

    assert resolved["hmwz"]["extensions"] == []
    assert resolved["extensions"] == {}
    assert resolved["hmwz"]["bot"]["token_env"] == "HMWZ_BOT_TOKEN"
    assert "hs" not in resolved["hmwz"]


def test_active_extension_uses_defaults_and_namespaced_overrides() -> None:
    extension = _descriptor(
        "example",
        contribution=ConfigurationContribution(
            ConfigurationSchema(defaults={"limit": 2, "enabled": True})
        ),
    )

    resolved = resolve_configuration(
        {
            "hmwz": {"extensions": ["example"]},
            "extensions": {"example": {"limit": 7}},
        },
        (extension,),
    )

    assert resolved["extensions"]["example"] == {"limit": 7, "enabled": True}


def test_legacy_extension_configuration_is_migrated_and_dependencies_are_active() -> (
    None
):
    resolved = resolve_configuration(
        {
            "wz_registration": {
                "max_registration_roles": 8,
                "min_registration_roles": 2,
                "default_title": "Legacy",
                "default_description": "Legacy text",
            }
        },
        BUNDLED_MODULE_DESCRIPTORS,
    )

    assert resolved["extensions"]["hs.wz"]["max_registration_roles"] == 8
    assert set(resolved["hmwz"]["extensions"]) == {"hs"}


@pytest.mark.parametrize(
    ("raw", "match"),
    [
        (
            {
                "hmwz": {"extensions": ["example"]},
                "extensions": {"example": {"unknown": True}},
            },
            "Unknown configuration field",
        ),
        (
            {
                "hmwz": {"extensions": []},
                "extensions": {"example": {}},
            },
            "inactive module",
        ),
        (
            {
                "hmwz": {"extensions": ["unknown"]},
                "extensions": {},
            },
            "Unknown active extension",
        ),
    ],
)
def test_invalid_extension_configuration_is_reported(
    raw: dict[str, object],
    match: str,
) -> None:
    extension = _descriptor(
        "example",
        contribution=ConfigurationContribution(
            ConfigurationSchema(defaults={"enabled": True})
        ),
    )

    with pytest.raises(ConfigurationError, match=match):
        resolve_configuration(raw, (extension,))


def test_configure_runtime_with_empty_extension_list(tmp_path: Path) -> None:
    path = tmp_path / "configuration.json"
    path.write_text(
        json.dumps({"hmwz": {"extensions": []}, "extensions": {}}),
        encoding="utf-8",
    )

    active = configure_runtime(BUNDLED_MODULE_DESCRIPTORS, path)

    assert active == ()


def test_legacy_full_activation_is_migrated_to_hs(tmp_path: Path) -> None:
    path = tmp_path / "configuration.json"
    path.write_text(
        json.dumps(
            {
                "hmwz": {"extensions": ["registration", "donation", "hs"]},
                "extensions": {},
            }
        ),
        encoding="utf-8",
    )

    active = configure_runtime(
        BUNDLED_MODULE_DESCRIPTORS,
        path,
        normalizer=migrate_hadesstar_activation,
    )

    assert [descriptor.key for descriptor in active] == ["hs"]


@pytest.mark.parametrize(
    "active",
    [
        ["registration"],
        ["donation"],
        ["registration", "donation"],
        ["registration", "hs"],
        ["donation", "hs"],
    ],
)
def test_ambiguous_legacy_activation_is_rejected(active: list[str]) -> None:
    with pytest.raises(
        ConfigurationError,
        match="Unsupported legacy Hades Star activation combination",
    ):
        migrate_hadesstar_activation({"hmwz": {"extensions": active}, "extensions": {}})


def test_bot_token_supports_legacy_environment_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("HMWZ_BOT_TOKEN", raising=False)
    monkeypatch.setenv("WZ_BOT_TOKEN", "legacy-token")

    assert Token().get_environment_token() == "legacy-token"


def test_custom_token_does_not_fall_back_to_bot_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("HMWZ_API_TOKEN", raising=False)
    monkeypatch.setenv("WZ_BOT_TOKEN", "bot-token")

    assert (
        Token(name="HMWZ_API_TOKEN", fallback_names=()).get_environment_token() is None
    )
