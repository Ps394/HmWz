"""Alembic environment using the bot configuration and SQLAlchemy metadata."""

from __future__ import annotations

import asyncio
import json
import os
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import inspect, pool, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_engine_from_config

from hmwz.configuration import configure_runtime
from hmwz.database_contracts import prepare_database_manifest
from hmwz.db.engine import database_url
from bot import AVAILABLE_MODULE_DESCRIPTORS
from hs.configuration import migrate_hadesstar_activation

dashboard_update = (
    context.get_x_argument(as_dictionary=True).get("dashboard_update") == "1"
)
if dashboard_update:
    with Path("configuration.json").open(encoding="utf-8") as file:
        config = json.load(file)
    if not isinstance(config, dict):
        raise ValueError("Ungültige Datenbankkonfiguration.")
    config = config.get("hmwz", config)
    if not isinstance(config, dict) or not isinstance(config.get("database", {}), dict):
        raise ValueError("Ungültige Datenbankkonfiguration.")
else:
    from hmwz.configuration import hmwz_configuration

    config = hmwz_configuration()

alembic_config = context.config
configured_url = alembic_config.attributes.get("database_url")
# Embedded runs (the bot) keep their own logging setup.
if alembic_config.config_file_name is not None and configured_url is None:
    fileConfig(alembic_config.config_file_name, disable_existing_loggers=False)

active_descriptors = configure_runtime(
    AVAILABLE_MODULE_DESCRIPTORS,
    normalizer=migrate_hadesstar_activation,
)
target_metadata = prepare_database_manifest(active_descriptors).metadata
if configured_url is not None:
    alembic_config.set_main_option(
        "sqlalchemy.url", str(configured_url).replace("%", "%%")
    )
else:
    settings = config.get("database", {})
    if not isinstance(settings, dict):
        raise ValueError("Configuration key 'database' must be an object.")
    url = database_url(settings)
    if dashboard_update:
        migration_url = os.environ.get("HMWZ_MIGRATION_DATABASE_URL")
        if url.get_backend_name() == "postgresql" and migration_url:
            target = make_url(migration_url)
            if (
                target.get_backend_name() != "postgresql"
                or target.host != url.host
                or (target.port or 5432) != (url.port or 5432)
                or target.database != url.database
                or target.query != url.query
            ):
                raise RuntimeError(
                    "Migrationszugang und Bot verwenden verschiedene Datenbanken."
                )
            url = target.set(drivername=url.drivername)
        if url.get_backend_name() == "sqlite" and (
            not url.database
            or url.database == ":memory:"
            or not Path(url.database).is_file()
        ):
            raise RuntimeError("Die konfigurierte SQLite-Datenbankdatei fehlt.")
    alembic_config.set_main_option(
        "sqlalchemy.url",
        url.render_as_string(hide_password=False).replace("%", "%%"),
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
    if dashboard_update:
        tables = set(inspect(connection).get_table_names())
        has_revision = "alembic_version" in tables and connection.scalar(
            text("SELECT 1 FROM alembic_version LIMIT 1")
        )
        if tables - {"alembic_version"} and not has_revision:
            raise RuntimeError(
                "Die bestehende Datenbank hat keinen Alembic-Migrationsstand. "
                "Vor dem Update prüfen, sichern und einmalig stempeln."
            )
        connection.commit()  # Finish the preflight transaction before Alembic starts.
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
