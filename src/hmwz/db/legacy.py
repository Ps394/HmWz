"""Compatibility adapter for repositories not yet using AsyncSession directly."""

from __future__ import annotations

import logging
import os
import re
import sqlite3
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, ClassVar

from discord import Guild
from sqlalchemy import inspect
from sqlalchemy.engine import URL
from sqlalchemy.exc import DBAPIError
from sqlalchemy.exc import IntegrityError as SqlAlchemyIntegrityError
from sqlalchemy.exc import OperationalError as SqlAlchemyOperationalError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from .engine import create_engine_and_sessionmaker, database_url
from .errors import is_unique_violation
from .runtime import DatabaseBackend

_logger = logging.getLogger(__name__)


class DatabaseRow(dict[str, Any]):
    """SQLAlchemy row adapter with positional and case-insensitive access."""

    def __init__(self, values: tuple[Any, ...], columns: tuple[str, ...]) -> None:
        super().__init__(zip(columns, values, strict=True))
        self._values = values
        self._casefolded = {name.casefold(): name for name in columns}

    def __getitem__(self, key: str | int) -> Any:
        if isinstance(key, int):
            return self._values[key]
        if key in self:
            return super().__getitem__(key)
        actual = self._casefolded.get(key.casefold())
        if actual is None:
            raise KeyError(key)
        return super().__getitem__(actual)

    def __iter__(self):
        """Iterate over column values like an SQLite row."""
        return iter(self._values)


PostgresRow = DatabaseRow


class Base:
    """Shared repository helpers used by the current application repositories."""

    table_name: ClassVar[str]

    def __init__(self, database: Any):
        self.database = database

    @classmethod
    def log_prefix(cls, guild: Guild | None = None) -> str:
        """Format a guild prefix for log messages."""
        return f"{guild.name} ({guild.id}) - " if guild else ""

    @property
    def table(self) -> str:
        """Return the repository's legacy table definition."""
        raise NotImplementedError('Subclasses must implement the "table" property.')

    async def count_all(self) -> int:
        """Return the table row count, or zero when the query fails."""
        try:
            row = await self.database.fetch_one(
                f"SELECT COUNT(*) FROM {self.table_name}"
            )
            _logger.info("Counted entries in %s table.", self.table_name)
            return row[0] if row else 0
        except Exception:
            _logger.exception("Failed to count entries in %s table.", self.table_name)
            return 0

    async def member_log_name(self, guild: Guild, member_id: int) -> str:
        """Return a member label suitable for structured logs."""
        names = await self.member_names(guild, member_id)
        if names is not None:
            return f"{names[0]} / {names[1]} ({member_id})"
        return f"unknown member ({member_id})"

    async def member_names(
        self, guild: Guild, member_id: int
    ) -> tuple[str, str] | None:
        """Return the known username and display name for a guild member."""
        member = guild.get_member(member_id)
        return (member.name, member.display_name) if member is not None else None

    async def channel_log_name(self, guild: Guild, channel_id: int) -> str:
        """Return a channel label suitable for structured logs."""
        name = await self.channel_name(guild, channel_id)
        return (
            f"{name} ({channel_id})"
            if name is not None
            else f"unknown channel ({channel_id})"
        )

    async def channel_name(self, guild: Guild, channel_id: int) -> str | None:
        """Return the known name of a guild channel."""
        channel = guild.get_channel_or_thread(channel_id)
        return channel.name if channel is not None else None

    async def role_log_name(self, guild: Guild, role_id: int) -> str:
        """Return a role label suitable for structured logs."""
        name = await self.role_name(guild, role_id)
        return (
            f"{name} ({role_id})" if name is not None else f"unknown role ({role_id})"
        )

    async def role_name(self, guild: Guild, role_id: int) -> str | None:
        """Return the known name of a guild role."""
        role = guild.get_role(role_id)
        return role.name if role is not None else None

    async def ensure_columns(self, columns: tuple[tuple[str, str], ...]) -> bool:
        """Add missing columns to the repository table."""
        existing = {
            row["name"]
            for row in await self.database.fetch_all(
                f'PRAGMA table_info("{self.table_name}")'
            )
        }
        for column_name, column_type in columns:
            if column_name not in existing and not await self.database.execute(
                f'ALTER TABLE "{self.table_name}" '
                f'ADD COLUMN "{column_name}" {column_type}'
            ):
                return False
        return True

    async def drop_columns(self, columns: tuple[str, ...]) -> bool:
        """Drop obsolete columns from the repository table."""
        existing = {
            row["name"]
            for row in await self.database.fetch_all(
                f'PRAGMA table_info("{self.table_name}")'
            )
        }
        for column_name in columns:
            if column_name in existing and not await self.database.execute(
                f'ALTER TABLE "{self.table_name}" DROP COLUMN "{column_name}"'
            ):
                return False
        return True


class SQLAlchemyCursor:
    """Cursor-compatible result used by legacy repository methods."""

    def __init__(self, values: tuple[DatabaseRow, ...], rowcount: int) -> None:
        self._values = values
        self.rowcount = rowcount
        self._position = 0

    async def fetchone(self) -> DatabaseRow | None:
        """Return and advance past one row."""
        if self._position >= len(self._values):
            return None
        value = self._values[self._position]
        self._position += 1
        return value

    async def fetchall(self) -> tuple[DatabaseRow, ...]:
        """Return all unconsumed rows."""
        values = self._values[self._position :]
        self._position = len(self._values)
        return values


class _ExecuteContext:
    """Awaitable and asynchronous cursor context for legacy call sites."""

    def __init__(
        self, connection: SQLAlchemyConnection, query: str, params: Sequence[Any]
    ):
        self._connection = connection
        self._query = query
        self._params = params
        self._cursor: SQLAlchemyCursor | None = None

    async def _execute(self) -> SQLAlchemyCursor:
        if self._cursor is None:
            self._cursor = await self._connection._execute(self._query, self._params)
        return self._cursor

    def __await__(self):
        return self._execute().__await__()

    async def __aenter__(self) -> SQLAlchemyCursor:
        return await self._execute()

    async def __aexit__(self, *_: object) -> None:
        return None


class SQLAlchemyConnection:
    """Temporary SQLAlchemy connection adapter for legacy raw SQL repositories."""

    def __init__(self, connection: AsyncConnection, dialect: str) -> None:
        self._connection = connection
        self._dialect = dialect

    def execute(self, query: str, params: Sequence[Any] = ()) -> _ExecuteContext:
        """Execute one driver-level statement."""
        return _ExecuteContext(self, query, params)

    async def _execute(self, query: str, params: Sequence[Any]) -> SQLAlchemyCursor:
        statement = (
            _translate_postgres_sql(query) if self._dialect == "postgresql" else query
        )
        try:
            result = await self._connection.exec_driver_sql(statement, tuple(params))
        except SqlAlchemyIntegrityError as error:
            translated = sqlite3.IntegrityError(str(error.orig))
            translated.sqlite_errorcode = getattr(error.orig, "sqlite_errorcode", 2067)
            raise translated from error
        except SqlAlchemyOperationalError as error:
            raise sqlite3.OperationalError(str(error.orig)) from error
        except DBAPIError as error:
            raise sqlite3.Error(str(error.orig)) from error
        if result.returns_rows:
            columns = tuple(result.keys())
            values = tuple(
                DatabaseRow(tuple(row), columns) for row in result.fetchall()
            )
        else:
            values = ()
        return SQLAlchemyCursor(values, result.rowcount)

    async def executemany(self, query: str, params: Sequence[tuple[Any, ...]]) -> None:
        """Execute one statement for every parameter set."""
        statement = (
            _translate_postgres_sql(query) if self._dialect == "postgresql" else query
        )
        for values in params:
            await self._connection.exec_driver_sql(statement, tuple(values))

    async def execute_fetchall(
        self, query: str, params: Sequence[Any] = ()
    ) -> tuple[DatabaseRow, ...]:
        """Execute one statement and return all rows."""
        cursor = await self.execute(query, params)
        return await cursor.fetchall()

    async def commit(self) -> None:
        """Commit the active transaction."""
        await self._connection.commit()

    async def rollback(self) -> None:
        """Roll back the active transaction."""
        await self._connection.rollback()

    @property
    def raw(self) -> AsyncConnection:
        """Expose the SQLAlchemy connection for migration infrastructure."""
        return self._connection


class SQLAlchemyDatabase(DatabaseBackend):
    """SQLAlchemy-backed implementation of the legacy repository database API."""

    file: str
    _legacy_tables = (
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

    def __init__(self, url: URL, *, manage_schema: bool = True) -> None:
        self.url = url
        self.engine = url.get_backend_name()
        self.manages_schema = manage_schema
        self._engine, self.session_factory = create_engine_and_sessionmaker(url)

    @property
    def async_engine(self) -> AsyncEngine:
        """Return the underlying SQLAlchemy asynchronous engine."""
        return self._engine

    @asynccontextmanager
    async def connect(self) -> AsyncGenerator[SQLAlchemyConnection, None]:
        """Open one SQLAlchemy connection."""
        async with self._engine.connect() as connection:
            yield SQLAlchemyConnection(connection, self.engine)

    async def close(self) -> None:
        """Dispose all engine resources."""
        await self._engine.dispose()

    async def execute(self, query: str, params: tuple[Any, ...] = ()) -> bool:
        """Execute and commit one statement."""
        try:
            async with self.connect() as connection:
                await connection.execute(query, params)
                await connection.commit()
            return True
        except (DBAPIError, sqlite3.Error):
            _logger.exception("Database write failed.")
            return False

    async def execute_many(self, query: str, params: Sequence[tuple[Any, ...]]) -> bool:
        """Execute and commit one batch."""
        try:
            async with self.connect() as connection:
                await connection.executemany(query, params)
                await connection.commit()
            return True
        except (DBAPIError, sqlite3.Error):
            _logger.exception("Database batch write failed.")
            return False

    @asynccontextmanager
    async def transaction(self) -> AsyncGenerator[SQLAlchemyConnection, None]:
        """Run legacy statements atomically."""
        async with self.connect() as connection:
            try:
                yield connection
                await connection.commit()
            except BaseException:
                await connection.rollback()
                raise

    async def fetch_all(
        self, query: str, params: tuple[Any, ...] = ()
    ) -> tuple[DatabaseRow, ...]:
        """Return all rows from one statement."""
        async with self.connect() as connection:
            cursor = await connection.execute(query, params)
            return await cursor.fetchall()

    async def fetch_one(
        self, query: str, params: tuple[Any, ...] = ()
    ) -> DatabaseRow | None:
        """Return the first row from one statement."""
        async with self.connect() as connection:
            cursor = await connection.execute(query, params)
            return await cursor.fetchone()

    async def remove_legacy_tables(self) -> bool:
        """Drop obsolete tables using SQLAlchemy schema inspection."""
        try:
            async with self._engine.connect() as connection:
                names = await connection.run_sync(
                    lambda sync: set(inspect(sync).get_table_names())
                )
                names_by_casefold = {name.casefold(): name for name in names}
                preparer = connection.dialect.identifier_preparer
                for table_name in self._legacy_tables:
                    actual_name = names_by_casefold.get(table_name.casefold())
                    if actual_name is not None:
                        await connection.exec_driver_sql(
                            f"DROP TABLE {preparer.quote(actual_name)}"
                        )
                await connection.commit()
            return True
        except DBAPIError:
            _logger.exception("Failed to remove legacy database tables.")
            return False


class Database(SQLAlchemyDatabase):
    """SQLite database retained as a backwards-compatible import."""

    def __init__(self, *, folder: str = "data", filename: str = "data.db") -> None:
        path = Path(folder) / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        url = URL.create("sqlite+aiosqlite", database=path.as_posix())
        super().__init__(url)
        self.file = os.fspath(url.database or "")


class PostgresDatabase(SQLAlchemyDatabase):
    """PostgreSQL database retained as a backwards-compatible import."""

    def __init__(self, *, connection_string: str, manage_schema: bool = True) -> None:
        if not connection_string:
            raise ValueError("PostgreSQL connection string must not be empty.")
        url = database_url({"url": connection_string})
        super().__init__(url, manage_schema=manage_schema)
        self.connection_string = connection_string


def _translate_postgres_sql(query: str) -> str:
    """Translate legacy SQLite-compatible SQL to PostgreSQL driver SQL."""
    insert_or_ignore = bool(
        re.search(r"\bINSERT\s+OR\s+IGNORE\s+INTO\b", query, re.IGNORECASE)
    )
    translated = re.sub(
        r"\bBEGIN\s+IMMEDIATE\b", "SELECT 1", query, flags=re.IGNORECASE
    )
    translated = re.sub(
        r"\bId\s+INTEGER\s+PRIMARY\s+KEY\s+AUTOINCREMENT\b",
        "Id BIGINT GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY",
        translated,
        flags=re.IGNORECASE,
    )
    translated = re.sub(r"\bAUTOINCREMENT\b", "", translated, flags=re.IGNORECASE)
    translated = re.sub(r"\bINTEGER\b", "BIGINT", translated, flags=re.IGNORECASE)
    translated = re.sub(
        r"(\b[A-Za-z_][A-Za-z0-9_]*\s+)TEXT"
        r"(?=[^,\n]*\bCOLLATE\s+NOCASE\b)",
        r"\1CITEXT",
        translated,
        flags=re.IGNORECASE,
    )
    translated = re.sub(r"\s+COLLATE\s+NOCASE\b", "", translated, flags=re.IGNORECASE)
    translated = re.sub(r"\)\s*WITHOUT\s+ROWID\b", ")", translated, flags=re.IGNORECASE)
    translated = re.sub(
        r"\bTEXT\s+DEFAULT\s+CURRENT_TIMESTAMP\b",
        "TEXT DEFAULT (CURRENT_TIMESTAMP::text)",
        translated,
        flags=re.IGNORECASE,
    )
    table_info = re.search(
        r'PRAGMA\s+table_info\s*\(\s*["\']?([^"\')\s]+)["\']?\s*\)',
        translated,
        flags=re.IGNORECASE,
    )
    if table_info is not None:
        table_name = table_info.group(1).lower()
        translated = f"""
            SELECT columns.column_name AS name,
                   COALESCE(keys.ordinal_position, 0) AS pk,
                   (columns.is_nullable = 'NO') AS notnull
            FROM information_schema.columns AS columns
            LEFT JOIN information_schema.key_column_usage AS keys
              ON keys.table_schema = columns.table_schema
             AND keys.table_name = columns.table_name
             AND keys.column_name = columns.column_name
             AND keys.constraint_name IN (
                 SELECT constraint_name
                 FROM information_schema.table_constraints
                 WHERE constraint_type = 'PRIMARY KEY'
                   AND table_schema = columns.table_schema
                   AND table_name = columns.table_name
             )
            WHERE columns.table_schema = current_schema()
              AND LOWER(columns.table_name) = '{table_name}'
            ORDER BY columns.ordinal_position
        """
    elif re.search(
        r"FROM\s+sqlite_master\s+WHERE\s+type\s*=\s*'table'\s+AND\s+name\s*=\s*\?",
        translated,
        flags=re.IGNORECASE,
    ):
        translated = """
            SELECT 1 FROM pg_tables
            WHERE schemaname = current_schema()
              AND LOWER(tablename) = LOWER(%s)
        """
    elif re.search(
        r"SELECT\s+name\s+FROM\s+sqlite_master\s+WHERE\s+type\s*=\s*'table'",
        translated,
        flags=re.IGNORECASE,
    ):
        translated = """
            SELECT tablename AS name
            FROM pg_tables
            WHERE schemaname = current_schema()
        """
    else:
        translated = re.sub(
            r'"([A-Za-z_][A-Za-z0-9_]*)"',
            lambda match: f'"{match.group(1).lower()}"',
            translated,
        )
        translated = _translate_question_mark_parameters(translated)
        if insert_or_ignore:
            translated = re.sub(
                r"\bINSERT\s+OR\s+IGNORE\s+INTO\b",
                "INSERT INTO",
                translated,
                flags=re.IGNORECASE,
            )
            translated = translated.rstrip(" \n\t;") + "\nON CONFLICT DO NOTHING"
    return translated


def _translate_question_mark_parameters(query: str) -> str:
    """Replace positional SQLite placeholders, preserving literal text."""
    result: list[str] = []
    in_string = False
    index = 0
    while index < len(query):
        character = query[index]
        if character == "'":
            if in_string and index + 1 < len(query) and query[index + 1] == "'":
                result.append("''")
                index += 2
                continue
            in_string = not in_string
        result.append("%s" if character == "?" and not in_string else character)
        index += 1
    return "".join(result)


def create_database(settings: dict[str, object]) -> DatabaseBackend:
    """Create a SQLAlchemy-backed database from application settings."""
    url = database_url(settings)
    manage_schema = os.environ.get(
        "HMWZ_DATABASE_MANAGE_SCHEMA",
        str(bool(settings.get("manage_schema", True))),
    ).lower() in {"1", "true", "yes"}
    if url.get_backend_name() == "sqlite":
        database = SQLAlchemyDatabase(url, manage_schema=manage_schema)
        database.file = url.database or ""
        return database
    if url.get_backend_name() == "postgresql":
        return PostgresDatabase(
            connection_string=url.render_as_string(hide_password=False),
            manage_schema=manage_schema,
        )
    raise ValueError(f"Unsupported database backend: {url.get_backend_name()}")


DatabaseError = sqlite3.Error
IntegrityError = sqlite3.IntegrityError
OperationalError = sqlite3.OperationalError


__all__ = [
    "Base",
    "Database",
    "DatabaseBackend",
    "DatabaseError",
    "DatabaseRow",
    "IntegrityError",
    "OperationalError",
    "PostgresDatabase",
    "PostgresRow",
    "SQLAlchemyConnection",
    "SQLAlchemyCursor",
    "_translate_postgres_sql",
    "create_database",
    "is_unique_violation",
]
