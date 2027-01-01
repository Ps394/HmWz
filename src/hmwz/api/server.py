"""Uvicorn lifecycle integration for the Discord bot process."""

from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any

from hmwz.configuration import hmwz_configuration
from hmwz.token_storage import Token

if TYPE_CHECKING:
    from hmwz.client import Client

_logger = logging.getLogger(__name__)


class ApiServer:
    """Run the optional FastAPI server on the Discord event loop."""

    def __init__(self, client: Client) -> None:
        self.client = client
        settings = hmwz_configuration().get("api", {})
        if not isinstance(settings, dict):
            raise ValueError("Configuration key 'api' must be an object.")
        self.enabled = bool(settings.get("enabled", False))
        self.host = str(settings.get("host", "127.0.0.1"))
        self.port = int(settings.get("port", 8765))
        self.token_env = str(settings.get("token_env", "HMWZ_API_TOKEN"))
        self.token = (
            Token(name=self.token_env, fallback_names=()).get()
            if self.enabled
            else None
        )
        if self.enabled and not self.token:
            raise RuntimeError(
                f"API is enabled but environment variable {self.token_env} is unset."
            )
        if self.enabled and self.token == "HmWz-Token":
            raise RuntimeError(
                f"Replace the {self.token_env} setup placeholder before enabling the API."
            )
        self._server: Any | None = None
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        """Start the configured server once; fail loudly when security is missing."""
        if not self.enabled or self._task is not None:
            return
        import uvicorn

        from .app import create_app

        assert self.token is not None
        server = uvicorn.Server(
            uvicorn.Config(
                create_app(
                    self.client,
                    token=self.token,
                    module_registry=self.client.module_manager.registry,
                ),
                host=self.host,
                port=self.port,
                loop="asyncio",
                log_level="info",
            )
        )
        self._server = server
        self._task = asyncio.create_task(server.serve(), name="hmwz-api")
        self._task.add_done_callback(self._log_failure)
        for _ in range(100):
            if server.started:
                _logger.info("API server listening on %s:%s.", self.host, self.port)
                return
            if self._task.done():
                await self._task
            await asyncio.sleep(0.05)
        server.should_exit = True
        await self._task
        raise RuntimeError("Timed out while starting the API server.")

    async def stop(self) -> None:
        """Request a graceful Uvicorn shutdown and wait for completion."""
        if self._server is not None:
            self._server.should_exit = True
        if self._task is not None:
            if self._task.done():
                if not self._task.cancelled():
                    self._task.exception()
            else:
                try:
                    await self._task
                except asyncio.CancelledError:
                    pass
            self._task = None
            self._server = None

    def _log_failure(self, task: asyncio.Task[None]) -> None:
        """Record unexpected server termination without hiding its exception."""
        if task.cancelled():
            return
        error = task.exception()
        if error is not None:
            _logger.error(
                "API server stopped unexpectedly.",
                exc_info=(type(error), error, error.__traceback__),
            )


__all__ = ["ApiServer"]
