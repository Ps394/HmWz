"""WSGI entry point that mounts pgAdmin below the HmWz Apache subpath."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

from pgadmin4.pgAdmin4 import app


class _PgAdminApplication:
    """Set the external pgAdmin mount path for generated URLs."""

    def __init__(self, wrapped: Any, script_name: str) -> None:
        self._wrapped = wrapped
        self._script_name = script_name

    def __call__(
        self,
        environ: dict[str, Any],
        start_response: Callable[..., Any],
    ) -> Iterable[bytes]:
        environ["SCRIPT_NAME"] = self._script_name
        environ["HTTP_X_SCRIPT_NAME"] = self._script_name
        return self._wrapped(environ, start_response)


application = _PgAdminApplication(app, "/pgadmin")
