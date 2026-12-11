"""Create SQLAlchemy engines and asynchronous session factories."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


def database_url(settings: dict[str, object], *, async_driver: bool = True) -> URL:
    """Build one canonical database URL from configuration and environment."""
    environment_key = str(settings.get("url_env", "HMWZ_DATABASE_URL"))
    configured = (
        os.environ.get("DB_URL")
        or os.environ.get(environment_key)
        or settings.get("url")
    )
    if configured:
        url = make_url(str(configured))
    else:
        backend = os.environ.get(
            "HMWZ_DATABASE_BACKEND", str(settings.get("backend", "sqlite"))
        ).lower()
        if backend in {"postgres", "postgresql"}:
            raise RuntimeError(
                f"PostgreSQL requires the {environment_key} environment variable."
            )
        if backend != "sqlite":
            raise ValueError(f"Unsupported database backend: {backend}")
        path = Path(str(settings.get("folder", "data"))) / str(
            settings.get("filename", "data.db")
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        url = URL.create("sqlite", database=path.as_posix())

    backend = url.get_backend_name()
    if (
        async_driver
        and backend == "sqlite"
        and url.drivername in {"sqlite", "sqlite+pysqlite"}
    ):
        url = url.set(drivername="sqlite+aiosqlite")
    elif (
        async_driver
        and backend == "postgresql"
        and url.drivername in {"postgres", "postgresql", "postgresql+psycopg2"}
    ):
        url = url.set(drivername="postgresql+psycopg")
    if backend == "sqlite" and url.database and url.database != ":memory:":
        Path(url.database).expanduser().parent.mkdir(parents=True, exist_ok=True)
    return url


def create_engine_and_sessionmaker(
    url: str | URL,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    """Create an asynchronous engine and factory with dialect-specific tuning."""
    parsed_url = make_url(url)
    if parsed_url.get_backend_name() == "sqlite" and parsed_url.drivername in {
        "sqlite",
        "sqlite+pysqlite",
    }:
        parsed_url = parsed_url.set(drivername="sqlite+aiosqlite")
    elif parsed_url.get_backend_name() == "postgresql" and parsed_url.drivername in {
        "postgres",
        "postgresql",
        "postgresql+psycopg2",
    }:
        parsed_url = parsed_url.set(drivername="postgresql+psycopg")
    options: dict[str, Any] = {
        "pool_pre_ping": True,
    }
    if parsed_url.get_backend_name() == "sqlite":
        options["connect_args"] = {"timeout": 5}
    else:
        options["pool_size"] = 5
        options["max_overflow"] = 10
    engine = create_async_engine(parsed_url, **options)
    if parsed_url.get_backend_name() == "sqlite":

        @event.listens_for(engine.sync_engine, "connect")
        def _configure_sqlite(dbapi_connection: Any, _: Any) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA synchronous=NORMAL")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

    sessions = async_sessionmaker(
        engine,
        expire_on_commit=False,
        autoflush=False,
    )
    return engine, sessions
