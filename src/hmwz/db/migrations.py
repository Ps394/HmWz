"""Safe Alembic integration for fresh application databases."""

from __future__ import annotations

import asyncio
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncEngine

_ALEMBIC_CONFIG = Path(__file__).resolve().parents[3] / "alembic.ini"
_APPLICATION_TABLES = frozenset({"servers", "hsqsevents", "registration_settings"})


def _upgrade(url: URL) -> None:
    config = Config(str(_ALEMBIC_CONFIG))
    config.attributes["database_url"] = url.render_as_string(hide_password=False)
    command.upgrade(config, "head")


async def upgrade_database(url: URL) -> None:
    """Upgrade an Alembic-managed application database to the latest revision."""
    await asyncio.to_thread(_upgrade, url)


async def prepare_fresh_database(
    engine: AsyncEngine,
    url: URL,
) -> bool:
    """Apply Alembic only when no application schema exists yet.

    Returns:
        Whether Alembic initialized the database.
    """
    async with engine.connect() as connection:
        tables = await connection.run_sync(
            lambda sync: set(inspect(sync).get_table_names())
        )
    if "alembic_version" in tables:
        return False
    if {name.casefold() for name in tables} & _APPLICATION_TABLES:
        return False
    await upgrade_database(url)
    return True
