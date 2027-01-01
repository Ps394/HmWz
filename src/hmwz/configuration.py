"""Load, validate, and compose HmWz and extension configuration."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from copy import deepcopy
from importlib import import_module
from pathlib import Path
from typing import Any

from .configuration_contracts import (
    ConfigurationContribution,
    ConfigurationSchema,
    ConfigurationValues,
)
from .modules.protocols import ModuleDescriptor

_logger = logging.getLogger(__name__)

_DEFAULT_MODERATOR_ROLES = (
    "Offiziere",
    "offiziere",
    "Moderator",
    "moderator",
    "officier",
    "Officier",
)
_HMWZ_DEFAULTS: ConfigurationValues = {
    "bot": {
        "prefix": "!",
        "delay_seconds": 0.1,
        "token_env": "HMWZ_BOT_TOKEN",
    },
    "moderator_roles": list(_DEFAULT_MODERATOR_ROLES),
    "database": {
        "backend": "sqlite",
        "folder": "data",
        "filename": "data.db",
        "url": "sqlite+aiosqlite:///data/data.db",
        "url_env": "HMWZ_DATABASE_URL",
        "manage_schema": True,
    },
    "monitoring": {
        "enabled": True,
        "interval_seconds": 60,
        "cpu_threshold": 90.0,
        "memory_threshold": 80.0,
        "disk_threshold": 90.0,
        "temperature_threshold": 80.0,
    },
    "api": {
        "enabled": False,
        "host": "127.0.0.1",
        "port": 8765,
        "token_env": "HMWZ_API_TOKEN",
    },
    "extensions": [],
}


class ConfigurationError(ValueError):
    """Raised when application or extension configuration is invalid."""


def default_hmwz_configuration() -> ConfigurationValues:
    """Return a fresh neutral HmWz core configuration."""
    return deepcopy(_HMWZ_DEFAULTS)


def _load_configuration_file(path: str | Path) -> ConfigurationValues:
    configuration_path = Path(path)
    defaults = {"hmwz": default_hmwz_configuration(), "extensions": {}}
    try:
        with configuration_path.open(encoding="utf-8") as file:
            loaded = json.load(file)
    except FileNotFoundError:
        _logger.error("Configuration file not found: %s", configuration_path)
        try:
            with configuration_path.open("w", encoding="utf-8") as file:
                json.dump(defaults, file, indent=4)
            _logger.info(
                "Default configuration file generated at: %s", configuration_path
            )
        except OSError as error:
            _logger.error(
                "Failed to generate default configuration file: %s",
                error,
                exc_info=True,
            )
        return defaults
    except (json.JSONDecodeError, OSError) as error:
        _logger.error(
            "Invalid configuration file %s; using built-in defaults: %s",
            configuration_path,
            error,
        )
        return defaults

    if not isinstance(loaded, dict):
        raise ConfigurationError("Configuration file must contain a JSON object.")
    return loaded


def _require_mapping(value: object, path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ConfigurationError(f"Configuration key {path!r} must be an object.")
    return value


def _matches_default_type(value: object, default: object) -> bool:
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, int):
        return isinstance(value, int) and not isinstance(value, bool)
    if isinstance(default, float):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, type(default))


def _merge_mapping(
    defaults: dict[str, Any],
    overrides: dict[str, Any],
    *,
    path: str,
) -> ConfigurationValues:
    unknown = sorted(overrides.keys() - defaults.keys())
    if unknown:
        raise ConfigurationError(
            f"Unknown configuration field(s) under {path!r}: {', '.join(unknown)}."
        )

    merged = deepcopy(defaults)
    for key, value in overrides.items():
        default = defaults[key]
        field_path = f"{path}.{key}"
        if isinstance(default, dict):
            merged[key] = _merge_mapping(
                default,
                _require_mapping(value, field_path),
                path=field_path,
            )
        elif not _matches_default_type(value, default):
            raise ConfigurationError(
                f"Configuration key {field_path!r} has the wrong value type."
            )
        else:
            merged[key] = deepcopy(value)
    return merged


def _extract_dotted(mapping: dict[str, Any], path: str) -> dict[str, Any] | None:
    value: object = mapping
    for part in path.split("."):
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return _require_mapping(value, path)


def _resolve_schema(
    contribution: ConfigurationContribution,
) -> ConfigurationSchema:
    if isinstance(contribution.schema, ConfigurationSchema):
        return contribution.schema
    module_name, separator, attribute_name = contribution.schema.partition(":")
    if not separator or not module_name or not attribute_name:
        raise ConfigurationError(
            f"Configuration schema reference {contribution.schema!r} must use "
            "'module:attribute'."
        )
    try:
        schema = getattr(import_module(module_name), attribute_name)
    except (ImportError, AttributeError) as error:
        raise ConfigurationError(
            f"Failed to resolve configuration schema {contribution.schema!r}."
        ) from error
    if not isinstance(schema, ConfigurationSchema):
        raise ConfigurationError(
            f"Configuration schema {contribution.schema!r} does not provide a "
            "ConfigurationSchema."
        )
    return schema


def _contribution_map(
    descriptors: tuple[ModuleDescriptor, ...],
) -> dict[str, tuple[ModuleDescriptor, ConfigurationContribution]]:
    result: dict[str, tuple[ModuleDescriptor, ConfigurationContribution]] = {}
    for descriptor in descriptors:
        for contribution in descriptor.configuration:
            if not isinstance(contribution.value, ConfigurationContribution):
                raise ConfigurationError(
                    f"Configuration contribution {contribution.key!r} from "
                    f"{descriptor.key!r} must use ConfigurationContribution."
                )
            if contribution.key in result:
                raise ConfigurationError(
                    f"Configuration namespace {contribution.key!r} is contributed "
                    "more than once."
                )
            result[contribution.key] = (descriptor, contribution.value)
    return result


def _active_module_keys(
    raw_hmwz: dict[str, Any],
    raw_extensions: dict[str, Any],
    raw: ConfigurationValues,
    contributions: dict[str, tuple[ModuleDescriptor, ConfigurationContribution]],
    descriptors: dict[str, ModuleDescriptor],
    *,
    strict_extensions: bool,
) -> tuple[list[str], bool]:
    explicit = "extensions" in raw_hmwz
    configured = raw_hmwz.get("extensions", [])
    if not isinstance(configured, list) or not all(
        isinstance(module_key, str) and module_key for module_key in configured
    ):
        raise ConfigurationError(
            "Configuration key 'hmwz.extensions' must be a list of module keys."
        )
    active = list(dict.fromkeys(configured))
    inferred = [
        contributions[namespace][0].key
        for namespace in raw_extensions
        if namespace in contributions
    ]

    legacy_owner: dict[str, str] = {}
    for namespace, (descriptor, contribution) in contributions.items():
        for legacy_path in contribution.legacy_paths:
            if _extract_dotted(raw, legacy_path) is not None:
                legacy_owner[legacy_path] = descriptor.key
                inferred.append(descriptor.key)

    if not explicit:
        active = list(dict.fromkeys(inferred))
    if not strict_extensions and set(active) - descriptors.keys():
        active = []
    for module_key in list(active):
        pending = (
            list(descriptors[module_key].dependencies)
            if module_key in descriptors
            else []
        )
        while pending:
            dependency = pending.pop()
            if dependency in active:
                continue
            if dependency not in descriptors:
                raise ConfigurationError(
                    f"Module {module_key!r} requires unavailable module {dependency!r}."
                )
            active.append(dependency)
            pending.extend(descriptors[dependency].dependencies)
    unknown = sorted(key for key in active if key not in descriptors)
    if unknown:
        raise ConfigurationError(
            f"Unknown active extension module(s): {', '.join(unknown)}."
        )
    if explicit:
        inactive_legacy = sorted(
            {
                legacy_owner[path]
                for path in legacy_owner
                if legacy_owner[path] not in active
            }
        )
        inactive_namespaced = sorted(
            {
                contributions[namespace][0].key
                for namespace in raw_extensions
                if namespace in contributions
                and contributions[namespace][0].key not in active
            }
        )
        if inactive_legacy or inactive_namespaced:
            inactive = sorted(set(inactive_legacy) | set(inactive_namespaced))
            raise ConfigurationError(
                "Extension configuration is present for inactive module(s): "
                f"{', '.join(inactive)}."
            )
    return active, explicit


def _validate_legacy_paths(
    raw: ConfigurationValues,
    contributions: dict[str, tuple[ModuleDescriptor, ConfigurationContribution]],
) -> None:
    roots: dict[str, set[str]] = {}
    paths = {
        path
        for _, contribution in contributions.values()
        for path in contribution.legacy_paths
    }
    for path in paths:
        root, separator, remainder = path.partition(".")
        if separator:
            roots.setdefault(root, set()).add(remainder.partition(".")[0])
    for root, children in roots.items():
        if root not in raw:
            continue
        value = raw[root]
        if not isinstance(value, dict):
            _require_mapping(value, root)
        unknown = sorted(value.keys() - children)
        if unknown:
            raise ConfigurationError(
                f"Unknown extension field(s) under legacy path {root!r}: "
                f"{', '.join(unknown)}."
            )


def resolve_configuration(
    raw: ConfigurationValues,
    descriptors: tuple[ModuleDescriptor, ...] = (),
    *,
    strict_extensions: bool = True,
) -> ConfigurationValues:
    """Resolve core and active extension configuration into separate namespaces.

    Args:
        raw: Parsed configuration object.
        descriptors: Available module descriptors.
        strict_extensions: Whether extension and legacy fields must be resolved.

    Returns:
        The runtime configuration with ``hmwz`` and ``extensions`` namespaces.

    Raises:
        ConfigurationError: If core or extension configuration is invalid.
    """
    raw = deepcopy(_require_mapping(raw, "configuration"))
    descriptor_map = {descriptor.key: descriptor for descriptor in descriptors}
    contributions = _contribution_map(descriptors)

    raw_hmwz = (
        _require_mapping(raw["hmwz"], "hmwz")
        if "hmwz" in raw
        else {key: value for key, value in raw.items() if key in _HMWZ_DEFAULTS}
    )
    raw_extensions = (
        _require_mapping(raw.get("extensions", {}), "extensions")
        if "extensions" in raw
        else {}
    )

    core = _merge_mapping(_HMWZ_DEFAULTS, raw_hmwz, path="hmwz")
    _validate_moderator_roles(core["moderator_roles"])
    active, explicit = _active_module_keys(
        raw_hmwz,
        raw_extensions,
        raw,
        contributions,
        descriptor_map,
        strict_extensions=strict_extensions,
    )
    core["extensions"] = active

    resolved_extensions: ConfigurationValues = {}
    for namespace, (descriptor, contribution) in contributions.items():
        if descriptor.key not in active:
            continue
        schema = _resolve_schema(contribution)
        namespaced = raw_extensions.get(namespace)
        if namespaced is not None:
            overrides = _require_mapping(namespaced, f"extensions.{namespace}")
        else:
            overrides = {}

        legacy_values: list[tuple[str, dict[str, Any]]] = []
        for legacy_path in contribution.legacy_paths:
            values = _extract_dotted(raw, legacy_path)
            if values is not None:
                legacy_values.append((legacy_path, values))
        if namespaced is not None and legacy_values:
            paths = ", ".join(path for path, _ in legacy_values)
            _logger.warning(
                "Both namespaced and legacy configuration are set for %s (%s); "
                "namespaced values take precedence.",
                namespace,
                paths,
            )
        if len(legacy_values) > 1:
            paths = ", ".join(path for path, _ in legacy_values)
            raise ConfigurationError(
                f"Multiple legacy configuration paths provide values for "
                f"{namespace!r}: {paths}."
            )
        legacy = legacy_values[0][1] if legacy_values else {}
        merged_legacy = _merge_mapping(
            deepcopy(dict(schema.defaults)),
            legacy,
            path=namespace,
        )
        resolved = _merge_mapping(
            merged_legacy,
            overrides,
            path=f"extensions.{namespace}",
        )
        if schema.validator is not None:
            try:
                resolved = schema.validator(resolved)
            except (TypeError, ValueError) as error:
                raise ConfigurationError(
                    f"Invalid extension configuration for {namespace!r}: {error}"
                ) from error
        resolved_extensions[namespace] = resolved

    unknown_extension_namespaces = sorted(
        namespace for namespace in raw_extensions if namespace not in contributions
    )
    if strict_extensions and unknown_extension_namespaces:
        raise ConfigurationError(
            "Unknown extension configuration namespace(s): "
            f"{', '.join(unknown_extension_namespaces)}."
        )
    if strict_extensions:
        _validate_legacy_paths(raw, contributions)

    if strict_extensions:
        top_level_allowed = set(_HMWZ_DEFAULTS) | {"hmwz", "extensions"}
        for _, contribution in contributions.values():
            top_level_allowed.update(
                path.partition(".")[0] for path in contribution.legacy_paths
            )
        unknown_roots = sorted(raw.keys() - top_level_allowed)
        if unknown_roots:
            raise ConfigurationError(
                f"Unknown top-level configuration field(s): {', '.join(unknown_roots)}."
            )

    return {"hmwz": core, "extensions": resolved_extensions}


def _validate_moderator_roles(value: object) -> None:
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(role, str) and role.strip() for role in value)
    ):
        raise ConfigurationError(
            "Configuration key 'hmwz.moderator_roles' must be a non-empty "
            "list of role names."
        )


_raw_config = _load_configuration_file("configuration.json")
config = resolve_configuration(
    _raw_config,
    strict_extensions=False,
)
MODERATOR_ROLES: tuple[str, ...] = tuple(config["hmwz"]["moderator_roles"])


def configure_runtime(
    descriptors: tuple[ModuleDescriptor, ...],
    path: str | Path = "configuration.json",
    normalizer: Callable[[ConfigurationValues], ConfigurationValues] | None = None,
) -> tuple[ModuleDescriptor, ...]:
    """Resolve the runtime configuration and return activated descriptors.

    Args:
        descriptors: Available extension descriptors.
        path: Configuration file path.
        normalizer: Application-specific compatibility migration for raw config.

    Returns:
        The activated descriptors.
    """
    global _raw_config, MODERATOR_ROLES

    _raw_config = _load_configuration_file(path)
    if normalizer is not None:
        _raw_config = normalizer(_raw_config)
    resolved = resolve_configuration(_raw_config, descriptors)
    config.clear()
    config.update(resolved)
    MODERATOR_ROLES = tuple(config["hmwz"]["moderator_roles"])
    active = set(config["hmwz"]["extensions"])
    return tuple(descriptor for descriptor in descriptors if descriptor.key in active)


def hmwz_configuration() -> ConfigurationValues:
    """Return the neutral HmWz runtime namespace."""
    value = config.get("hmwz")
    return _require_mapping(value, "hmwz")


def registration_defaults(module_key: str) -> ConfigurationValues:
    """Return extension defaults whose final namespace component matches a key.

    Args:
        module_key: Runtime module key exposed to registration UI components.

    Returns:
        The matching extension values, or an empty mapping.
    """
    extensions = _require_mapping(config.get("extensions", {}), "extensions")
    matches = [
        values
        for namespace, values in extensions.items()
        if namespace.rsplit(".", 1)[-1] == module_key
    ]
    if len(matches) > 1:
        raise ConfigurationError(
            f"Multiple extension configurations match module key {module_key!r}."
        )
    return dict(matches[0]) if matches else {}
