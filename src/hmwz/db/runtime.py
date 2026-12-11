"""Production database runtime backed exclusively by SQLAlchemy."""

from __future__ import annotations

import os

from sqlalchemy import inspect, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from .engine import create_engine_and_sessionmaker, database_url


class DatabaseBackend:
    """Shared marker and contract for repository dependency injection."""

    engine: str
    manages_schema: bool = True
    session_factory: async_sessionmaker[AsyncSession]
    url: URL

    @property
    def async_engine(self) -> AsyncEngine:
        """Return the SQLAlchemy asynchronous engine."""
        raise NotImplementedError

    async def is_alembic_managed(self) -> bool:
        """Return whether the database has an applied Alembic revision."""
        return False

    async def close(self) -> None:
        """Release database resources."""


class DatabaseRuntime(DatabaseBackend):
    """SQLAlchemy-only runtime for bot and dashboard-facing persistence."""

    def __init__(self, url: URL, *, manage_schema: bool = True) -> None:
        self.url = url
        self.engine = url.get_backend_name()
        self.manages_schema = manage_schema
        self._engine, self.session_factory = create_engine_and_sessionmaker(url)

    @property
    def async_engine(self) -> AsyncEngine:
        """Return the underlying asynchronous engine."""
        return self._engine

    async def is_alembic_managed(self) -> bool:
        """Return whether at least one Alembic revision is recorded."""
        try:
            async with self._engine.connect() as connection:
                result = await connection.scalar(
                    text("SELECT 1 FROM alembic_version LIMIT 1")
                )
                return result == 1
        except SQLAlchemyError:
            return False

    async def remove_legacy_tables(self) -> bool:
        """Remove obsolete tables through SQLAlchemy schema inspection."""
        legacy_tables = (
            "DiscordMembers",
            "DiscordChannels",
            "DiscordRoles",
            "QsList",
            "QsRegistration",
            "QsRegistrations",
            "QsRoles",
            "WzConfiguration",
            "Configuration",
            "WzConfig",
        )
        try:
            async with self._engine.begin() as connection:
                names = await connection.run_sync(
                    lambda sync: set(inspect(sync).get_table_names())
                )
                by_casefold = {name.casefold(): name for name in names}
                preparer = connection.dialect.identifier_preparer
                for expected in legacy_tables:
                    actual = by_casefold.get(expected.casefold())
                    if actual is not None:
                        await connection.exec_driver_sql(
                            f"DROP TABLE {preparer.quote(actual)}"
                        )
            return True
        except SQLAlchemyError:
            return False

    async def close(self) -> None:
        """Dispose engine resources."""
        await self._engine.dispose()


def create_runtime_database(settings: dict[str, object]) -> DatabaseRuntime:
    """Create the production SQLAlchemy runtime from configuration."""
    url = database_url(settings)
    manage_schema = os.environ.get(
        "HMWZ_DATABASE_MANAGE_SCHEMA",
        str(bool(settings.get("manage_schema", True))),
    ).lower() in {"1", "true", "yes"}
    if url.get_backend_name() not in {"sqlite", "postgresql"}:
        raise ValueError(f"Unsupported database backend: {url.get_backend_name()}")
    return DatabaseRuntime(url, manage_schema=manage_schema)
