"""Hades Star configuration schemas contributed to HmWz."""

from __future__ import annotations

from typing import Any

from hmwz.configuration_contracts import ConfigurationSchema


def _validate_registration(
    values: dict[str, Any],
    *,
    require_minimum: bool,
) -> dict[str, Any]:
    minimum = int(values.get("min_registration_roles", 1))
    maximum = int(values["max_registration_roles"])
    if require_minimum and minimum < 0:
        raise ValueError("min_registration_roles must not be negative.")
    if maximum < (minimum if require_minimum else 1):
        raise ValueError(
            "max_registration_roles must be greater than or equal to the minimum."
        )
    for key in ("default_title", "default_description"):
        if not str(values[key]).strip():
            raise ValueError(f"{key} must not be empty.")
    return values


def _validate_wz(values: dict[str, Any]) -> dict[str, Any]:
    return _validate_registration(values, require_minimum=True)


def _validate_qs(values: dict[str, Any]) -> dict[str, Any]:
    return _validate_registration(values, require_minimum=False)


WZ_CONFIGURATION = ConfigurationSchema(
    defaults={
        "max_registration_roles": 4,
        "min_registration_roles": 1,
        "default_title": "Anmeldung",
        "default_description": "Klicke zum An-/Abmelden eine der Schaltflächen unten!",
    },
    validator=_validate_wz,
)

QS_CONFIGURATION = ConfigurationSchema(
    defaults={
        "max_registration_roles": 4,
        "default_title": "QS-Anmeldung",
        "default_description": (
            "Melde dich über eine der Schaltflächen an. "
            "Die Übersicht dient der Planung."
        ),
    },
    validator=_validate_qs,
)
