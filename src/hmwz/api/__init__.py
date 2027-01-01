"""Optional API interface for trusted external bots."""

from typing import Any

from .contracts import ApiRouterContribution
from .registry import (
    ApiRouterConfigurationError,
    ApiRouterRegistry,
    compose_api_router_registry,
)

__all__ = [
    "ApiRouterConfigurationError",
    "ApiRouterContribution",
    "ApiRouterRegistry",
    "ApiServer",
    "compose_api_router_registry",
    "create_app",
]


def __getattr__(name: str) -> Any:
    if name == "create_app":
        from .app import create_app

        return create_app
    if name == "ApiServer":
        from .server import ApiServer

        return ApiServer
    raise AttributeError(name)
