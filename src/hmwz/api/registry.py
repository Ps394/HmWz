"""Registry for API router contributions from activated modules."""

from __future__ import annotations

import inspect
from collections.abc import Iterable
from importlib import import_module
from typing import Any

from hmwz.modules.protocols import ModuleDescriptor
from hmwz.modules.registry import ModuleRegistry

from .contracts import ApiRouterContribution


class ApiRouterConfigurationError(RuntimeError):
    """Raised when module API contributions cannot be composed safely."""


def resolve_router_factory(reference: Any) -> Any:
    """Resolve an APIRouter or lazy module attribute."""
    if isinstance(reference, str):
        module_name, separator, attribute_name = reference.partition(":")
        if not separator:
            module_name, separator, attribute_name = reference.rpartition(".")
        if not separator or not module_name or not attribute_name:
            raise ApiRouterConfigurationError(
                f"API router reference {reference!r} must use "
                "'module:attribute' or a dotted attribute path."
            )
        try:
            resolved = getattr(import_module(module_name), attribute_name)
        except (ImportError, AttributeError) as error:
            raise ApiRouterConfigurationError(
                f"Failed to resolve API router reference {reference!r}."
            ) from error
        return resolved
    return reference


class ApiRouterRegistry:
    """Compose API contributions from an activated module registry."""

    def __init__(self) -> None:
        self._contributions: dict[str, ApiRouterContribution] = {}
        self._prefix_owner: dict[str, str] = {}

    def register(self, contribution: ApiRouterContribution) -> ApiRouterContribution:
        """Register one contribution after validating stable keys and prefixes."""
        owner = self._prefix_owner.get(contribution.prefix)
        if owner is not None:
            raise ApiRouterConfigurationError(
                f"API router prefix {contribution.prefix!r} from "
                f"{contribution.key!r} conflicts with {owner!r}."
            )
        if contribution.key in self._contributions:
            raise ApiRouterConfigurationError(
                f"API router contribution key {contribution.key!r} is already "
                "registered."
            )
        self._contributions[contribution.key] = contribution
        self._prefix_owner[contribution.prefix] = contribution.key
        return contribution

    @property
    def contributions(self) -> tuple[ApiRouterContribution, ...]:
        """Return registered contributions in stable key order."""
        return tuple(
            self._contributions[key] for key in sorted(self._contributions)
        )

    def resolve(
        self,
        *,
        app_context: Any = None,
    ) -> tuple[Any, ...]:
        """Resolve router values and reject missing or invalid factories."""
        resolved: list[Any] = []
        for contribution in self.contributions:
            factory = resolve_router_factory(contribution.factory)
            if hasattr(factory, "routes"):
                router = factory
            elif callable(factory):
                try:
                    signature = inspect.signature(factory)
                    if (
                        app_context is not None
                        and "client" in signature.parameters
                    ):
                        router = factory(app_context)
                    elif any(
                        parameter.default is inspect.Parameter.empty
                        and parameter.kind
                        in (
                            inspect.Parameter.POSITIONAL_ONLY,
                            inspect.Parameter.POSITIONAL_OR_KEYWORD,
                        )
                        for parameter in signature.parameters.values()
                    ):
                        router = factory(app_context)
                    else:
                        router = factory()
                except (TypeError, ValueError) as error:
                    raise ApiRouterConfigurationError(
                        f"Failed to create API router {contribution.key!r}."
                    ) from error
            else:
                router = factory

            if not hasattr(router, "routes"):
                raise ApiRouterConfigurationError(
                    f"API router contribution {contribution.key!r} did not "
                    "resolve to a FastAPI APIRouter."
                )
            resolved.append((contribution, router))
        return tuple(resolved)


def compose_api_router_registry(
    module_registry: ModuleRegistry,
) -> ApiRouterRegistry:
    """Build one registry from the API contributions of active modules."""
    registry = ApiRouterRegistry()
    for descriptor in module_registry:
        for contribution in descriptor.api:
            value = contribution.value
            if isinstance(value, ApiRouterContribution):
                router_contribution = value
            elif hasattr(value, "routes"):
                router_contribution = ApiRouterContribution(
                    key=contribution.key,
                    router=value,
                )
            else:
                raise ApiRouterConfigurationError(
                    f"Unknown API router contribution {contribution.key!r} "
                    f"from module {descriptor.key!r}."
                )
            registry.register(router_contribution)
    return registry


def compose_api_router_registry_from_descriptors(
    descriptors: Iterable[ModuleDescriptor],
) -> ApiRouterRegistry:
    """Build an isolated API registry directly from descriptors."""
    registry = ModuleRegistry()
    registry.bootstrap(descriptors)
    return compose_api_router_registry(registry)
