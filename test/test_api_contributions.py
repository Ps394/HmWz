from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from hmwz.api import ApiRouterConfigurationError, ApiRouterContribution, create_app
from hmwz.modules import Contribution, ModuleDescriptor, ModuleRegistry, bootstrap_modules
from hmwz.modules.bundled import BUNDLED_MODULE_DESCRIPTORS


def _client() -> SimpleNamespace:
    return SimpleNamespace(
        is_ready=lambda: True,
        get_guild=lambda guild_id: None,
    )


def _registry(
    *,
    key: str = "test",
    router: APIRouter | None = None,
    prefix: str = "/v1/test",
) -> ModuleRegistry:
    test_router = router or APIRouter()
    if not test_router.routes:
        @test_router.get("/ping")
        async def ping() -> dict[str, str]:
            return {"status": "ok"}

    registry = ModuleRegistry()
    registry.bootstrap(
        (
            ModuleDescriptor(
                key=key,
                display_name="Test API",
                version="1.0.0",
                api=(
                    Contribution(
                        key=key,
                        value=ApiRouterContribution(
                            key=key,
                            router=test_router,
                            prefix=prefix,
                            tags=("test",),
                        ),
                    ),
                ),
            ),
        )
    )
    return registry


def test_empty_core_app_has_health_only() -> None:
    app = create_app(
        _client(),
        token="test-token",
        module_registry=ModuleRegistry(),
    )

    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "discord_ready": True}
    assert "/health" in app.openapi()["paths"]
    assert "/v1/test/ping" not in app.openapi()["paths"]


def test_active_module_router_is_included_and_requires_auth() -> None:
    app = create_app(
        _client(),
        token="test-token",
        module_registry=_registry(),
    )

    with TestClient(app) as client:
        unauthorized = client.get("/v1/test/ping")
        authorized = client.get(
            "/v1/test/ping",
            headers={"Authorization": "Bearer test-token"},
        )

    assert unauthorized.status_code == 401
    assert authorized.status_code == 200
    assert authorized.json() == {"status": "ok"}


def test_duplicate_router_prefix_is_rejected() -> None:
    first = ModuleDescriptor(
        key="first",
        display_name="First",
        version="1.0.0",
        api=(
            Contribution(
                key="first",
                value=ApiRouterContribution(
                    key="first",
                    router=APIRouter(),
                    prefix="/v1/shared",
                ),
            ),
        ),
    )
    second = ModuleDescriptor(
        key="second",
        display_name="Second",
        version="1.0.0",
        api=(
            Contribution(
                key="second",
                value=ApiRouterContribution(
                    key="second",
                    router=APIRouter(),
                    prefix="/v1/shared",
                ),
            ),
        ),
    )
    registry = ModuleRegistry()
    registry.bootstrap((first, second))

    with pytest.raises(ApiRouterConfigurationError, match="prefix"):
        from hmwz.api.registry import compose_api_router_registry

        compose_api_router_registry(registry)


def test_qs_router_is_present_only_when_qs_extension_is_active() -> None:
    try:
        active = tuple(
            descriptor
            for descriptor in BUNDLED_MODULE_DESCRIPTORS
            if descriptor.key in {"registration", "hs"}
        )
        registry = bootstrap_modules(active, ModuleRegistry())
        app = create_app(
            _client(),
            token="test-token",
            module_registry=registry,
        )

        paths = app.openapi()["paths"]
        assert "/v1/qs/guilds/{guild_id}/events" in paths
        assert (
            "/v1/qs/guilds/{guild_id}/channels/{channel_id}/base-reports"
            in paths
        )
    finally:
        sys.modules.pop("hmwz.modules.hs.qs.module", None)
