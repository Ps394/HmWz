"""Explicit registry for module and extension descriptors."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from importlib import import_module
from typing import Any, ClassVar

from hmwz.i18n.loader import DuplicateTranslationKeyError

from .protocols import ModuleDescriptor, ModuleType


class ModuleConfigurationError(RuntimeError):
    """Raised when module descriptors cannot be composed safely."""


def resolve_module_factory(reference: ModuleType | str) -> ModuleType:
    """Resolve and validate a module class or lazy import reference.

    Args:
        reference: Module class or ``module:attribute`` path.

    Returns:
        The resolved module class.

    Raises:
        ModuleConfigurationError: If the reference is invalid.
    """
    factory: Any = reference
    if isinstance(reference, str):
        module_name, separator, attribute_name = reference.partition(":")
        if not separator:
            module_name, separator, attribute_name = reference.rpartition(".")
        if not separator or not module_name or not attribute_name:
            raise ModuleConfigurationError(
                f"Module factory reference {reference!r} must use "
                "'module:attribute' or a dotted attribute path."
            )
        try:
            factory = getattr(import_module(module_name), attribute_name)
        except (ImportError, AttributeError) as error:
            raise ModuleConfigurationError(
                f"Failed to resolve module factory {reference!r}."
            ) from error

    if not isinstance(factory, type) or not callable(getattr(factory, "create", None)):
        raise ModuleConfigurationError(
            f"Module factory {reference!r} must be a class with a create method."
        )
    return factory


class ModuleRegistry:
    """Store descriptors and reject conflicting extension contributions."""

    contribution_fields: ClassVar[tuple[str, ...]] = (
        ModuleDescriptor.contribution_fields
    )

    def __init__(self) -> None:
        self._descriptors: dict[str, ModuleDescriptor] = {}

    def register(self, descriptor: ModuleDescriptor) -> ModuleDescriptor:
        """Register one descriptor after checking keys and contribution collisions."""
        existing = self._descriptors.get(descriptor.key)
        if existing is not None:
            raise ModuleConfigurationError(
                f"Module key {descriptor.key!r} is already registered by "
                f"{existing.display_name!r}."
            )

        for field_name in self.contribution_fields:
            registered = self._contribution_owner(field_name)
            for contribution in getattr(descriptor, field_name):
                owner = registered.get(contribution.key)
                if owner is not None:
                    raise ModuleConfigurationError(
                        f"{field_name} contribution {contribution.key!r} from "
                        f"{descriptor.key!r} conflicts with {owner!r}."
                    )
        self._descriptors[descriptor.key] = descriptor
        return descriptor

    def bootstrap(
        self, descriptors: Iterable[ModuleDescriptor]
    ) -> tuple[ModuleDescriptor, ...]:
        """Register a complete descriptor set atomically and validate dependencies."""
        previous = dict(self._descriptors)
        try:
            for descriptor in descriptors:
                self.register(descriptor)
            self.validate()
        except Exception:
            self._descriptors = previous
            raise
        return self.descriptors

    def validate(self) -> None:
        """Validate descriptor dependencies and detect dependency cycles."""
        for descriptor in self._descriptors.values():
            for dependency in descriptor.dependencies:
                if dependency not in self._descriptors:
                    raise ModuleConfigurationError(
                        f"Module {descriptor.key!r} requires missing module "
                        f"{dependency!r}."
                    )
        self.descriptors

    @property
    def descriptors(self) -> tuple[ModuleDescriptor, ...]:
        """Return descriptors in dependency-safe registration order."""
        pending = dict(self._descriptors)
        ordered: list[ModuleDescriptor] = []
        while pending:
            ready = [
                descriptor
                for descriptor in pending.values()
                if all(
                    dependency not in pending for dependency in descriptor.dependencies
                )
            ]
            if not ready:
                cycle_keys = ", ".join(sorted(pending))
                raise ModuleConfigurationError(
                    f"Module dependency cycle detected among: {cycle_keys}."
                )
            for descriptor in ready:
                ordered.append(descriptor)
                del pending[descriptor.key]
        return tuple(ordered)

    def get(self, module_key: str) -> ModuleDescriptor:
        """Return a descriptor by stable module key."""
        try:
            return self._descriptors[module_key]
        except KeyError as error:
            raise LookupError(f"Module {module_key!r} is not registered.") from error

    def __iter__(self) -> Iterator[ModuleDescriptor]:
        """Iterate in dependency-safe order."""
        return iter(self.descriptors)

    def __len__(self) -> int:
        """Return the number of registered descriptors."""
        return len(self._descriptors)

    def _contribution_owner(self, field_name: str) -> dict[str, str]:
        owners: dict[str, str] = {}
        for descriptor in self._descriptors.values():
            for contribution in getattr(descriptor, field_name):
                owners[contribution.key] = descriptor.key
        return owners


REGISTRY = ModuleRegistry()
"""Process-local registry populated by the explicit application bootstrap."""


def bootstrap_modules(
    descriptors: Iterable[ModuleDescriptor],
    registry: ModuleRegistry = REGISTRY,
) -> ModuleRegistry:
    """Register an activated descriptor set on the application registry.

    Args:
        descriptors: Explicitly activated module descriptors.
        registry: Registry to populate, useful for isolated application contexts.

    Returns:
        The validated registry.
    """
    descriptors = tuple(descriptors)
    from hmwz.emojis import (
        EmojiConfigurationError,
        prepare_emoji_contributions,
    )
    from hmwz.database_contracts import (
        DatabaseContributionError,
        prepare_database_manifest,
    )
    from hmwz.i18n import (
        TranslationConfigurationError,
        apply_translation_contributions,
        prepare_translation_contributions,
    )

    contributions = (
        (contribution.key, contribution.value)
        for descriptor in descriptors
        for contribution in descriptor.i18n
    )
    try:
        prepared_translations = prepare_translation_contributions(contributions)
    except (TranslationConfigurationError, DuplicateTranslationKeyError) as error:
        raise ModuleConfigurationError(
            f"Failed to compose module translations: {error}"
        ) from error
    try:
        prepare_database_manifest(descriptors)
    except DatabaseContributionError as error:
        raise ModuleConfigurationError(
            f"Failed to compose module database contributions: {error}"
        ) from error
    existing_descriptors = tuple(registry.descriptors)
    new_descriptors = tuple(
        descriptor
        for descriptor in descriptors
        if all(existing.key != descriptor.key for existing in existing_descriptors)
    )
    try:
        prepare_emoji_contributions((*existing_descriptors, *new_descriptors))
    except EmojiConfigurationError as error:
        raise ModuleConfigurationError(
            f"Failed to compose module emojis: {error}"
        ) from error

    registry.bootstrap(descriptors)
    apply_translation_contributions(prepared_translations)
    return registry
