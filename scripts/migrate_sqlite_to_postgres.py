"""Copy an initialized HmWz SQLite database into PostgreSQL."""

from __future__ import annotations

import argparse
import asyncio
import os
import sqlite3
import sys
from pathlib import Path

import psycopg
from psycopg import sql

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from hmwz.sqlite_db import _translate_postgres_sql  # noqa: E402


def table_order(
    tables: dict[str, list[str]],
) -> tuple[str, ...]:
    """Return tables in dependency order."""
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


def _quote_sqlite_identifier(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def _convert_sqlite_values(
    connection: sqlite3.Connection,
    table_name: str,
    rows: list[sqlite3.Row],
) -> list[tuple[object, ...]]:
    """Convert SQLite scalar representations to PostgreSQL-compatible values."""
    schema = connection.execute(
        f"PRAGMA table_info({_quote_sqlite_identifier(table_name)})"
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


def _read_schema(
    connection: sqlite3.Connection,
) -> tuple[
    dict[str, str],
    dict[str, list[str]],
    list[str],
]:
    definitions: dict[str, str] = {}
    dependencies: dict[str, list[str]] = {}
    indexes: list[str] = []
    schema_rows = connection.execute(
        """
        SELECT type, name, sql
        FROM sqlite_master
        WHERE type IN ('table', 'index')
          AND name NOT LIKE 'sqlite_%'
          AND sql IS NOT NULL
        ORDER BY CASE type WHEN 'table' THEN 0 ELSE 1 END, name
        """
    ).fetchall()
    for object_type, name, definition in schema_rows:
        if object_type == "table":
            definitions[name] = definition
            foreign_keys = connection.execute(
                f"PRAGMA foreign_key_list({_quote_sqlite_identifier(name)})"
            ).fetchall()
            dependencies[name] = sorted({row[2] for row in foreign_keys})
        else:
            indexes.append(definition)
    return definitions, dependencies, indexes


async def migrate(source: Path, connection_string: str) -> dict[str, int]:
    """Copy all application tables and verify row counts."""
    source = source.expanduser().resolve()
    if not source.is_file():
        raise FileNotFoundError(f"SQLite database does not exist: {source}")

    sqlite = sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)
    sqlite.row_factory = sqlite3.Row
    try:
        definitions, dependencies, indexes = _read_schema(sqlite)
        ordered_tables = table_order(dependencies)
        counts: dict[str, int] = {}

        async with await psycopg.AsyncConnection.connect(
            connection_string, autocommit=False
        ) as postgres:
            async with postgres.cursor() as cursor:
                await cursor.execute("CREATE EXTENSION IF NOT EXISTS citext")
                for table_name in ordered_tables:
                    await cursor.execute(
                        _translate_postgres_sql(definitions[table_name])
                    )
                    rows = sqlite.execute(
                        f"SELECT * FROM {_quote_sqlite_identifier(table_name)}"
                    ).fetchall()
                    counts[table_name] = len(rows)
                    if not rows:
                        continue

                    columns = tuple(rows[0].keys())
                    identifiers = sql.SQL(", ").join(
                        sql.Identifier(column.lower()) for column in columns
                    )
                    placeholders = sql.SQL(", ").join(
                        sql.Placeholder() for _ in columns
                    )
                    statement = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
                        sql.Identifier(table_name.lower()),
                        identifiers,
                        placeholders,
                    )
                    existing = await cursor.execute(
                        sql.SQL("SELECT COUNT(*) FROM {}").format(
                            sql.Identifier(table_name.lower())
                        )
                    )
                    existing_count = (await existing.fetchone() or (0,))[0]
                    if existing_count:
                        raise RuntimeError(
                            f"Target table {table_name!r} is not empty; "
                            "use an empty PostgreSQL schema."
                        )
                    values = _convert_sqlite_values(sqlite, table_name, rows)
                    await cursor.executemany(statement, values)

                for definition in indexes:
                    await cursor.execute(_translate_postgres_sql(definition))

                for table_name in counts:
                    identity_result = await cursor.execute(
                        """
                        SELECT column_name
                        FROM information_schema.columns
                        WHERE table_schema = current_schema()
                          AND table_name = %s
                          AND is_identity = 'YES'
                        """,
                        (table_name.lower(),),
                    )
                    identity_columns = await identity_result.fetchall()
                    for (column_name,) in identity_columns:
                        await cursor.execute(
                            sql.SQL(
                                """
                                SELECT setval(
                                    pg_get_serial_sequence(%s, %s),
                                    COALESCE(MAX({column}), 1),
                                    MAX({column}) IS NOT NULL
                                )
                                FROM {table}
                                """
                            ).format(
                                column=sql.Identifier(column_name),
                                table=sql.Identifier(table_name.lower()),
                            ),
                            (table_name.lower(), column_name),
                        )

                for table_name, expected in counts.items():
                    result = await cursor.execute(
                        sql.SQL("SELECT COUNT(*) FROM {}").format(
                            sql.Identifier(table_name.lower())
                        )
                    )
                    actual = (await result.fetchone() or (0,))[0]
                    if actual != expected:
                        raise RuntimeError(
                            f"Row-count mismatch for {table_name}: "
                            f"expected {expected}, got {actual}."
                        )
            await postgres.commit()
        return counts
    finally:
        sqlite.close()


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
        help="Environment variable containing the PostgreSQL connection URL.",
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
