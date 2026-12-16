"""Alembic environment using the bot configuration and SQLAlchemy metadata."""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from hmwz.configuration import config
from hmwz.db.base import Base
from hmwz.db.engine import database_url
from hmwz.db.models import *  # noqa: F403

alembic_config = context.config
configured_url = alembic_config.attributes.get("database_url")
# Embedded runs (the bot) keep their own logging setup.
if alembic_config.config_file_name is not None and configured_url is None:
    fileConfig(alembic_config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata
if configured_url is not None:
    alembic_config.set_main_option(
        "sqlalchemy.url", str(configured_url).replace("%", "%%")
    )
else:
    settings = config.get("database", {})
    if not isinstance(settings, dict):
        raise ValueError("Configuration key 'database' must be an object.")
    alembic_config.set_main_option(
        "sqlalchemy.url", database_url(settings).render_as_string(hide_password=False)
    )


def run_migrations_offline() -> None:
    """Generate SQL migration scripts without a database connection."""
    context.configure(
        url=alembic_config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection) -> None:
    """Run migrations for one synchronous-adapter connection."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Run migrations through an asynchronous SQLAlchemy engine."""
    engine = async_engine_from_config(
        alembic_config.get_section(alembic_config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
