"""Contracts for extension-provided configuration."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

type ConfigurationValues = dict[str, Any]
type ConfigurationValidator = Callable[[ConfigurationValues], ConfigurationValues]


@dataclass(frozen=True, slots=True)
class ConfigurationSchema:
    """Describe defaults and validation for one configuration namespace."""

    defaults: Mapping[str, Any]
    validator: ConfigurationValidator | None = None


@dataclass(frozen=True, slots=True)
class ConfigurationContribution:
    """Expose a schema while keeping its implementation lazily importable."""

    schema: ConfigurationSchema | str
    legacy_paths: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Reject empty contribution paths."""
        if not all(
            path and all(part and part == part.strip() for part in path.split("."))
            for path in self.legacy_paths
        ):
            raise ValueError(
                "Legacy configuration paths must be dotted non-empty keys."
            )
