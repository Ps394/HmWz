"""Contracts for module-provided FastAPI routers."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


ApiRouterFactory = Callable[..., Any] | str | Any


@dataclass(frozen=True, slots=True)
class ApiRouterContribution:
    """Declarative API contribution supplied by an activated module."""

    key: str
    router: ApiRouterFactory | None = None
    prefix: str = ""
    tags: tuple[str, ...] = ()
    dependencies: tuple[Any, ...] = ()
    permissions: tuple[str, ...] = ()
    require_auth: bool = True
    router_factory: ApiRouterFactory | None = None

    def __post_init__(self) -> None:
        if not self.key.strip():
            raise ValueError("API router contribution key must not be empty.")
        if self.prefix and (
            not self.prefix.startswith("/") or
            (self.prefix != "/" and self.prefix.endswith("/"))
        ):
            raise ValueError(
                f"API router prefix {self.prefix!r} must start with '/' and "
                "must not end with '/'."
            )
        selected_router = self.router if self.router is not None else self.router_factory
        if selected_router is None:
            raise ValueError(
                f"API router contribution {self.key!r} requires router or router_factory."
            )
        if selected_router is not self.router:
            object.__setattr__(self, "router", selected_router)

    @property
    def factory(self) -> ApiRouterFactory:
        """Return the configured router or router factory."""
        assert self.router is not None
        return self.router

