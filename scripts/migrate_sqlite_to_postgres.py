"""Copy an initialized HmWz SQLite database into PostgreSQL via SQLAlchemy."""

from __future__ import annotations

import argparse
import asyncio
import os
import re
import sqlite3
from pathlib import Path
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Integer,
    MetaData,
    Table,
    create_engine,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import CITEXT
from sqlalchemy.engine import Connection, Engine, make_url


def table_order(tables: dict[str, list[str]]) -> tuple[str, ...]:
    """Return tables in foreign-key dependency order."""
    result: list[str] = []
    pending = dict(tables)
    while pending:
        ready = [
            name
            for name, dependencies in pending.items()
            if not (set(dependencies) & pending.keys())
        ]
        if not ready:
            raise ValueError(
                "Cannot order database tables because foreign keys contain a cycle: "
                f"{', '.join(sorted(pending))}"
            )
        for name in ready:
            result.append(name)
            pending.pop(name)
    return tuple(result)


def _convert_sqlite_values(
    connection: sqlite3.Connection,
    table_name: str,
    rows: list[sqlite3.Row],
) -> list[tuple[object, ...]]:
    """Convert SQLite scalar representations to PostgreSQL-compatible values."""
    schema = connection.execute(
        f'PRAGMA table_info("{table_name.replace(chr(34), chr(34) * 2)}")'
    ).fetchall()
    boolean_columns = {
        column["name"] for column in schema if str(column["type"]).upper() == "BOOLEAN"
    }
    if not rows:
        return []
    columns = tuple(rows[0].keys())
    return [
        tuple(
            bool(row[column])
            if column in boolean_columns and row[column] is not None
            else row[column]
            for column in columns
        )
        for row in rows
    ]


def _target_engine(connection_string: str) -> Engine:
    """Build a synchronous PostgreSQL engine from a supported SQLAlchemy URL."""
    url = make_url(connection_string)
    if url.get_backend_name() != "postgresql":
        raise ValueError("The migration target must be a PostgreSQL URL.")
    if url.drivername in {"postgres", "postgresql", "postgresql+psycopg2"}:
        url = url.set(drivername="postgresql+psycopg")
    return create_engine(url)


def _postgres_table(table: Table, metadata: MetaData) -> Table:
    """Copy a reflected SQLite table while removing SQLite-only collation."""
    copied = table.to_metadata(metadata)
    for column in copied.columns:
        if getattr(column.type, "collation", None) == "NOCASE":
            column.type = CITEXT()
        elif isinstance(column.type, Integer) and not isinstance(
            column.type, (BigInteger, Boolean)
        ):
            column.type = BigInteger()
        column.autoincrement = (
            len(copied.primary_key.columns) == 1
            and column.name.casefold() == "id"
            and column.primary_key
        )
    for constraint in copied.constraints:
        if not isinstance(constraint, CheckConstraint):
            continue
        expression = str(constraint.sqltext)
        for column in sorted(copied.columns, key=lambda item: -len(item.name)):
            expression = re.sub(
                rf'(?<!")\b{re.escape(column.name)}\b(?!")',
                f'"{column.name}"',
                expression,
            )
        constraint.sqltext = text(expression)
    return copied


def _reset_sequences(connection: Connection, tables: list[Table]) -> None:
    """Synchronize PostgreSQL identity sequences with migrated primary keys."""
    for table in tables:
        if len(table.primary_key.columns) != 1:
            continue
        for column in table.primary_key.columns:
            if column.autoincrement is not True:
                continue
            connection.execute(
                text(
                    """
                    SELECT setval(
                        pg_get_serial_sequence(:table_name, :column_name),
                        COALESCE(MAX_value, 1),
                        MAX_value IS NOT NULL
                    )
                    FROM (
                        SELECT MAX(%s) AS MAX_value
                        FROM %s
                    ) AS sequence_source
                    """
                    % (f'"{column.name}"', f'"{table.name}"')
                ),
                {
                    "table_name": f'"{table.name}"',
                    "column_name": column.name,
                },
            )


def _migrate_sync(source: Path, connection_string: str) -> dict[str, int]:
    """Copy reflected tables and rows between two SQLAlchemy engines."""
    source_engine = create_engine(f"sqlite:///{source.as_posix()}")
    target_engine = _target_engine(connection_string)
    source_metadata = MetaData()
    source_metadata.reflect(bind=source_engine)
    target_metadata = MetaData()
    target_tables = [
        _postgres_table(table, target_metadata)
        for table in source_metadata.sorted_tables
    ]
    counts: dict[str, int] = {}

    with target_engine.begin() as target:
        target.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS citext")
        target_metadata.create_all(target)
        for table in target_tables:
            existing = target.execute(select(table).limit(1)).first()
            if existing is not None:
                raise RuntimeError(
                    f"Target table {table.name!r} is not empty; "
                    "use an empty PostgreSQL schema."
                )

        with source_engine.connect() as source_connection:
            for source_table, target_table in zip(
                source_metadata.sorted_tables, target_tables, strict=True
            ):
                records = [
                    dict(row)
                    for row in source_connection.execute(
                        select(source_table)
                    ).mappings()
                ]
                counts[source_table.name] = len(records)
                if records:
                    target.execute(target_table.insert(), records)
        _reset_sequences(target, target_tables)

        for table in target_tables:
            actual = target.execute(
                text(f'SELECT COUNT(*) FROM "{table.name}"')
            ).scalar_one()
            if actual != counts[table.name]:
                raise RuntimeError(
                    f"Row-count mismatch for {table.name}: "
                    f"expected {counts[table.name]}, got {actual}."
                )
    source_engine.dispose()
    target_engine.dispose()
    return counts


async def migrate(source: Path, connection_string: str) -> dict[str, int]:
    """Copy all application tables and verify row counts."""
    resolved = source.expanduser().resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"SQLite database does not exist: {resolved}")
    return await asyncio.to_thread(_migrate_sync, resolved, connection_string)


def parse_args() -> argparse.Namespace:
    """Parse command-line migration options."""
    parser = argparse.ArgumentParser(
        description="Migrate HmWz data from SQLite to PostgreSQL."
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=Path("data/data.db"),
        help="Source SQLite database (default: data/data.db).",
    )
    parser.add_argument(
        "--postgres-url-env",
        default="HMWZ_DATABASE_URL",
        help="Environment variable containing the PostgreSQL URL.",
    )
    return parser.parse_args()


async def _main() -> int:
    args = parse_args()
    connection_string = os.environ.get(args.postgres_url_env)
    if not connection_string:
        raise RuntimeError(
            f"Environment variable {args.postgres_url_env} is not configured."
        )
    counts = await migrate(args.source, connection_string)
    print(f"Migrated {sum(counts.values())} rows across {len(counts)} tables.")
    for table_name, count in counts.items():
        print(f"{table_name}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
