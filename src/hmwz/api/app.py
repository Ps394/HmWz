"""FastAPI application infrastructure for HmWz and module contributions."""

from __future__ import annotations

import secrets
from typing import TYPE_CHECKING, Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from hmwz.modules import ModuleRegistry

from .registry import compose_api_router_registry

if TYPE_CHECKING:
    from hmwz.client import Client

_bearer = HTTPBearer(auto_error=False)


def _authorize(
    token: str,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> None:
    """Validate the configured bearer token with constant-time comparison."""
    supplied = credentials.credentials if credentials is not None else ""
    if credentials is None or not secrets.compare_digest(supplied, token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def create_app(
    client: Client,
    *,
    token: str,
    module_registry: ModuleRegistry | None = None,
) -> FastAPI:
    """Create the authenticated API bound to a running Discord client."""
    if not token:
        raise ValueError("The API bearer token must not be empty.")

    app = FastAPI(
        title="HmWz API",
        version="1.0.0",
        docs_url="/docs",
        redoc_url=None,
    )

    def authorize(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    ) -> None:
        _authorize(token, credentials)

    @app.get("/health", tags=["system"])
    async def health() -> dict[str, object]:
        """Return API and Discord readiness for operational checks."""
        return {
            "status": "ok",
            "discord_ready": client.is_ready(),
        }

    if module_registry is None:
        from hmwz.modules import REGISTRY

        module_registry = REGISTRY

    api_registry = compose_api_router_registry(module_registry)
    for contribution, router in api_registry.resolve(app_context=client):
        dependencies = tuple(contribution.dependencies)
        if contribution.require_auth:
            dependencies = (Depends(authorize), *dependencies)
        app.include_router(
            router,
            prefix=contribution.prefix,
            tags=list(contribution.tags),
            dependencies=list(dependencies),
        )

    return app


__all__ = ["create_app"]
