"""Asynchronous database access and shared repository helpers."""

from __future__ import annotations

import asyncio
import logging
import os
import re
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager, suppress
from typing import TYPE_CHECKING, Any, ClassVar, Sequence, cast

import aiosqlite
import psycopg
import psycopg_pool
from discord import Guild

if TYPE_CHECKING:
    from psycopg.rows import TupleRow

_logger = logging.getLogger(__name__)

DatabaseError = aiosqlite.Error
OperationalError = aiosqlite.OperationalError
IntegrityError = aiosqlite.IntegrityError


class DatabaseBackend:
    """Marker interface for repository database implementations."""

    engine: ClassVar[str]
    manages_schema: bool = True

    def connect(self) -> Any:
        """Open one backend connection."""
        raise NotImplementedError

    async def execute(self, query: str, params: tuple[Any, ...] = ()) -> bool:
        """Execute and commit one statement."""
        raise NotImplementedError

    async def execute_many(
        self, query: str, params: Sequence[tuple[Any, ...]]
    ) -> bool:
        """Execute and commit a batch."""
        raise NotImplementedError

    def transaction(self) -> Any:
        """Open an atomic transaction."""
        raise NotImplementedError

    async def remove_legacy_tables(self) -> bool:
        """Remove backend-neutral legacy tables."""
        raise NotImplementedError

    async def close(self) -> None:
        """Release database resources."""
        return None

    async def fetch_all(
        self, query: str, params: tuple[Any, ...] = ()
    ) -> tuple[Any, ...]:
        """Return all rows for a query."""
        raise NotImplementedError

    async def fetch_one(
        self, query: str, params: tuple[Any, ...] = ()
    ) -> Any | None:
        """Return the first row for a query."""
        raise NotImplementedError


def is_unique_violation(error: BaseException) -> bool:
    """Return whether a backend exception represents a unique-key conflict."""
    sqlite_code = getattr(error, "sqlite_errorcode", None)
    if sqlite_code in (2067, 1555):
        return True
    return getattr(error, "sqlstate", None) == "23505"


class Base:
    """
    Base class for repositories with shared database and logging helpers.

    Subclasses define ``table_name`` and implement the ``table`` property.

    Args:
        database: Database used by the repository.
    """

    table_name: ClassVar[str]

    def __init__(self, database: DatabaseBackend):
        """Initialize the repository with its database.

        Args:
            database: Database used for repository operations.
        """
        self.database = database

    @classmethod
    def log_prefix(cls, guild: Guild | None = None) -> str:
        """
        Format a guild name and ID prefix for log messages.

        Args:
            guild: Optional guild to include in the prefix.

        Returns:
            The formatted prefix, or an empty string when no guild is provided.
        """
        if guild:
            return f"{guild.name} ({guild.id}) - "
        return ""

    @property
    def table(self) -> str:
        """Return the SQL statement that creates this repository's table.

        Raises:
            NotImplementedError: Subclasses must provide their table definition.
        """
        raise NotImplementedError('Subclasses must implement the "table" property.')

    async def count_all(self) -> int:
        """Return the number of records in this repository's table.

        Returns:
            The record count, or zero if the query fails.
        """
        try:
            query = f"SELECT COUNT(*) FROM {self.table_name}"
            row = await self.database.fetch_one(query)
            _logger.info(
                f"{self.log_prefix()}Counted entries in {self.table_name} table."
            )
            return row[0] if row else 0
        except Exception as e:
            _logger.exception(
                f"{self.log_prefix()}Failed to count entries in {self.table_name} table: {e}"
            )
            return 0

    async def member_log_name(self, guild: Guild, member_id: int) -> str:
        """Return a known Discord username and display name for a member log."""
        names = await self.member_names(guild, member_id)
        if names is not None:
            return f"{names[0]} / {names[1]} ({member_id})"
        return f"unknown member ({member_id})"

    async def member_names(
        self, guild: Guild, member_id: int
    ) -> tuple[str, str] | None:
        """Return the known username and display name for a guild member."""
        member = guild.get_member(member_id)
        if member is not None:
            return member.name, member.display_name
        return None

    async def channel_log_name(self, guild: Guild, channel_id: int) -> str:
        """Return a known Discord channel name for a channel log."""
        name = await self.channel_name(guild, channel_id)
        if name is not None:
            return f"{name} ({channel_id})"
        return f"unknown channel ({channel_id})"

    async def channel_name(self, guild: Guild, channel_id: int) -> str | None:
        """Return the known name for a guild channel."""
        channel = guild.get_channel_or_thread(channel_id)
        return channel.name if channel is not None else None

    async def role_log_name(self, guild: Guild, role_id: int) -> str:
        """Return a known Discord role name for a role log."""
        name = await self.role_name(guild, role_id)
        if name is not None:
            return f"{name} ({role_id})"
        return f"unknown role ({role_id})"

    async def role_name(self, guild: Guild, role_id: int) -> str | None:
        """Return the known name for a guild role."""
        role = guild.get_role(role_id)
        return role.name if role is not None else None

    async def ensure_columns(self, columns: tuple[tuple[str, str], ...]) -> bool:
        """Add missing columns to this repository's existing table."""
        rows = await self.database.fetch_all(f'PRAGMA table_info("{self.table_name}")')
        existing = {row["name"] for row in rows}
        for column_name, column_type in columns:
            if column_name not in existing and not await self.database.execute(
                f'ALTER TABLE "{self.table_name}" '
                f'ADD COLUMN "{column_name}" {column_type}'
            ):
                return False
        return True

    async def drop_columns(self, columns: tuple[str, ...]) -> bool:
        """Remove obsolete columns from this repository's existing table."""
        rows = await self.database.fetch_all(f'PRAGMA table_info("{self.table_name}")')
        existing = {row["name"] for row in rows}
        for column_name in columns:
            if column_name in existing and not await self.database.execute(
                f'ALTER TABLE "{self.table_name}" DROP COLUMN "{column_name}"'
            ):
                return False
        return True


class Database(DatabaseBackend):
    """Manage asynchronous SQLite connections and database operations."""

    engine = "sqlite"
    _busy_timeout_ms = 5000
    _write_retry_attempts = 5
    _write_retry_delay = 0.2

    def __init__(self, *, folder: str = "data", filename: str = "data.db") -> None:
        """
        Configure the database file and create its parent directory.

        Args:
            folder: Directory containing the database file.
            filename: Database file name.
        """
        os.makedirs(folder, exist_ok=True)
        self.file = os.path.join(folder, filename)
        _logger = logging.getLogger(__name__)
        self._write_lock = asyncio.Lock()

    async def remove_legacy_tables(self) -> bool:
        """Drop obsolete Discord entity and registration tables."""
        for table_name in (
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
        ):
            table = await self.fetch_one(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                (table_name,),
            )
            if table is not None and not await self.execute(
                f'DROP TABLE "{table_name}"'
            ):
                return False
        return True

    @asynccontextmanager
    async def connect(self):
        """
        Open a configured SQLite connection and close it when the context exits.

        Yields:
            An open ``aiosqlite.Connection``.

        Raises:
            Exception: Re-raises connection or setup failures after logging them.
        """
        database = None
        try:
            database = await aiosqlite.connect(
                self.file, timeout=self._busy_timeout_ms / 1000
            )
            await database.execute(f"PRAGMA busy_timeout = {self._busy_timeout_ms};")
            await database.execute("PRAGMA foreign_keys = ON;")
            await database.execute("PRAGMA journal_mode = WAL;")
            await database.execute("PRAGMA synchronous = NORMAL;")
            database.row_factory = aiosqlite.Row
            yield database
        except Exception as e:
            _logger.exception(f"Database connection error: {e}")
            raise
        finally:
            if database:
                await database.close()

    async def execute(self, query: str, params: tuple = ()) -> bool:
        """
        Execute a write query and commit the transaction.

        Args:
            query: SQL statement to execute.
            params: Positional parameters bound to the statement.

        Returns:
            Whether the write completed successfully.
        """
        async with self._write_lock:
            for attempt in range(self._write_retry_attempts + 1):
                try:
                    async with self.connect() as connection:
                        await connection.execute(query, params)
                        await connection.commit()
                        return True
                except aiosqlite.OperationalError as e:
                    msg = str(e).lower()
                    is_locked = "database is locked" in msg or "database is busy" in msg
                    if not is_locked or attempt == self._write_retry_attempts:
                        _logger.exception(f"Database write error: {e}")
                        return False
                    delay = self._write_retry_delay * (2**attempt)
                    _logger.warning(
                        "Database is locked, retrying in %.2f seconds (attempt %s/%s)",
                        delay,
                        attempt + 1,
                        self._write_retry_attempts,
                    )
                    await asyncio.sleep(delay)
        return False

    async def execute_many(self, query: str, params: Sequence[tuple]) -> bool:
        """Execute a batch of writes in one transaction.

        Args:
            query: SQL statement to execute for each parameter tuple.
            params: Parameter tuples bound to each execution.

        Returns:
            Whether the batch completed successfully.
        """
        async with self._write_lock:
            for attempt in range(self._write_retry_attempts + 1):
                try:
                    async with self.connect() as connection:
                        await connection.executemany(query, params)
                        await connection.commit()
                        return True
                except aiosqlite.OperationalError as e:
                    msg = str(e).lower()
                    is_locked = "database is locked" in msg or "database is busy" in msg
                    if not is_locked or attempt == self._write_retry_attempts:
                        _logger.exception(f"Database batch write error: {e}")
                        return False
                    delay = self._write_retry_delay * (2**attempt)
                    _logger.warning(
                        "Database is locked, retrying batch write in %.2f seconds "
                        "(attempt %s/%s)",
                        delay,
                        attempt + 1,
                        self._write_retry_attempts,
                    )
                    await asyncio.sleep(delay)
        return False

    @asynccontextmanager
    async def transaction(self) -> AsyncGenerator[aiosqlite.Connection]:
        """Run multiple writes atomically while honoring the shared write lock."""
        async with self._write_lock:
            async with self.connect() as connection:
                await connection.execute("BEGIN IMMEDIATE")
                try:
                    yield connection
                    await connection.commit()
                except BaseException:
                    with suppress(aiosqlite.Error):
                        await connection.rollback()
                    raise

    async def fetch_all(
        self, query: str, params: tuple = ()
    ) -> tuple[aiosqlite.Row, ...]:
        """
        Execute a query and return all result rows.

        Args:
            query: SQL statement to execute.
            params: Positional parameters bound to the statement.

        Returns:
            Rows returned by the query.
        """
        async with (
            self.connect() as connection,
            connection.execute(query, params) as cursor,
        ):
            return cast(tuple[aiosqlite.Row, ...], await cursor.fetchall())

    async def fetch_one(self, query: str, params: tuple = ()) -> aiosqlite.Row | None:
        """
        Execute a query and return its first result row.

        Args:
            query: SQL statement to execute.
            params: Positional parameters bound to the statement.

        Returns:
            The first row, or ``None`` when the query returns no rows.
        """
        async with (
            self.connect() as connection,
            connection.execute(query, params) as cursor,
        ):
            return cast(aiosqlite.Row | None, await cursor.fetchone())


class PostgresRow(dict[str, Any]):
    """Provide SQLite-row-style positional and case-insensitive access."""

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


class _PostgresExecuteContext:
    """Adapt psycopg execution to the awaitable/cursor API used by the bot."""

    def __init__(
        self,
        connection: PostgresConnection,
        query: str,
        params: Sequence[Any] | None = None,
    ) -> None:
        self._connection = connection
        self._query = _translate_postgres_sql(query)
        self._params = params
        self._cursor: PostgresCursor | None = None

    async def _execute(self) -> PostgresCursor:
        if self._cursor is None:
            self._cursor = await self._connection._execute(
                self._query, self._params
            )
        return self._cursor

    def __await__(self):
        return self._execute().__await__()

    async def __aenter__(self) -> PostgresCursor:
        return await self._execute()

    async def __aexit__(self, *_: object) -> None:
        return None


class PostgresCursor:
    """Row adapter around an asynchronous psycopg cursor."""

    def __init__(self, cursor: psycopg.AsyncCursor[TupleRow]) -> None:
        self._cursor = cursor
        self.rowcount = cursor.rowcount

    def _rows(self, values: Sequence[TupleRow]) -> tuple[PostgresRow, ...]:
        description = self._cursor.description or ()
        columns = tuple(column.name for column in description)
        return tuple(PostgresRow(tuple(row), columns) for row in values)

    async def fetchone(self) -> PostgresRow | None:
        value = await self._cursor.fetchone()
        if value is None:
            return None
        return self._rows((value,))[0]

    async def fetchall(self) -> tuple[PostgresRow, ...]:
        return self._rows(await self._cursor.fetchall())


class PostgresConnection:
    """Adapt an asynchronous psycopg connection to the repository API."""

    def __init__(self, connection: psycopg.AsyncConnection[TupleRow]) -> None:
        self._connection = connection

    def execute(
        self, query: str, params: Sequence[Any] | None = None
    ) -> _PostgresExecuteContext:
        return _PostgresExecuteContext(self, query, params)

    async def _execute(
        self, query: str, params: Sequence[Any] | None
    ) -> PostgresCursor:
        try:
            cursor = await self._connection.execute(query, params)
            return PostgresCursor(cursor)
        except psycopg.errors.UniqueViolation as error:
            translated = aiosqlite.IntegrityError(str(error))
            translated.sqlite_errorcode = 2067
            raise translated from error
        except psycopg.IntegrityError as error:
            raise aiosqlite.IntegrityError(str(error)) from error
        except psycopg.OperationalError as error:
            raise aiosqlite.OperationalError(str(error)) from error
        except psycopg.Error as error:
            raise aiosqlite.Error(str(error)) from error

    async def executemany(
        self, query: str, params: Sequence[tuple[Any, ...]]
    ) -> None:
        try:
            async with self._connection.cursor() as cursor:
                await cursor.executemany(_translate_postgres_sql(query), params)
        except psycopg.errors.UniqueViolation as error:
            translated = aiosqlite.IntegrityError(str(error))
            translated.sqlite_errorcode = 2067
            raise translated from error
        except psycopg.Error as error:
            raise aiosqlite.Error(str(error)) from error

    async def execute_fetchall(
        self, query: str, params: Sequence[Any] | None = None
    ) -> tuple[PostgresRow, ...]:
        cursor = await self.execute(query, params)
        return await cursor.fetchall()

    async def commit(self) -> None:
        await self._connection.commit()

    async def rollback(self) -> None:
        await self._connection.rollback()

    @property
    def raw(self) -> psycopg.AsyncConnection[TupleRow]:
        """Return the wrapped psycopg connection for infrastructure use."""
        return self._connection


class PostgresDatabase(DatabaseBackend):
    """Manage asynchronous PostgreSQL connections."""

    engine = "postgresql"

    def __init__(
        self, *, connection_string: str, manage_schema: bool = True
    ) -> None:
        if not connection_string:
            raise ValueError("PostgreSQL connection string must not be empty.")
        self.connection_string = connection_string
        self.manages_schema = manage_schema
        self._pool = psycopg_pool.AsyncConnectionPool(
            self.connection_string, open=False
        )
        self._pool_lock = asyncio.Lock()
        self._pool_open = False

    async def remove_legacy_tables(self) -> bool:
        """Drop obsolete Discord entity and registration tables."""
        for table_name in (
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
        ):
            table = await self.fetch_one(
                """
                SELECT 1
                FROM pg_tables
                WHERE schemaname = current_schema()
                  AND LOWER(tablename) = LOWER(%s)
                """,
                (table_name,),
            )
            if table is not None and not await self.execute(
                f'DROP TABLE "{table_name.lower()}"'
            ):
                return False
        return True

    @asynccontextmanager
    async def connect(self) -> AsyncGenerator[PostgresConnection, None]:
        """Borrow a pooled PostgreSQL connection with automatic cleanup."""
        async with self._pool_lock:
            if not self._pool_open:
                try:
                    await self._pool.open(wait=True)
                except psycopg.OperationalError as error:
                    raise aiosqlite.OperationalError(str(error)) from error
                except psycopg.Error as error:
                    raise aiosqlite.Error(str(error)) from error
                self._pool_open = True
        try:
            async with self._pool.connection() as connection:
                yield PostgresConnection(connection)
        except psycopg.OperationalError as error:
            raise aiosqlite.OperationalError(str(error)) from error
        except psycopg.Error as error:
            raise aiosqlite.Error(str(error)) from error

    async def close(self) -> None:
        """Close all pooled connections."""
        if self._pool_open:
            await self._pool.close()
            self._pool_open = False

    async def execute(self, query: str, params: tuple[Any, ...] = ()) -> bool:
        """Execute and commit one PostgreSQL statement."""
        try:
            async with self.connect() as connection:
                await connection.execute(query, params)
                await connection.commit()
            return True
        except Exception:
            _logger.exception("PostgreSQL write error.")
            return False

    async def execute_many(
        self, query: str, params: Sequence[tuple[Any, ...]]
    ) -> bool:
        """Execute and commit one PostgreSQL batch."""
        try:
            async with self.connect() as connection:
                await connection.executemany(query, params)
                await connection.commit()
            return True
        except Exception:
            _logger.exception("PostgreSQL batch write error.")
            return False

    @asynccontextmanager
    async def transaction(self) -> AsyncGenerator[PostgresConnection, None]:
        """Run multiple PostgreSQL writes atomically."""
        async with self.connect() as connection:
            try:
                yield connection
                await connection.commit()
            except BaseException:
                await connection.rollback()
                raise

    async def fetch_all(
        self, query: str, params: tuple[Any, ...] = ()
    ) -> tuple[PostgresRow, ...]:
        """Execute a query and return all rows."""
        async with self.connect() as connection:
            return await connection.execute_fetchall(query, params)

    async def fetch_one(
        self, query: str, params: tuple[Any, ...] = ()
    ) -> PostgresRow | None:
        """Execute a query and return its first row."""
        async with self.connect() as connection:
            cursor = await connection.execute(query, params)
            return await cursor.fetchone()


def _translate_postgres_sql(query: str) -> str:
    """Translate the bot's SQLite-compatible SQL to PostgreSQL SQL."""
    insert_or_ignore = bool(
        re.search(r"\bINSERT\s+OR\s+IGNORE\s+INTO\b", query, re.IGNORECASE)
    )
    translated = re.sub(
        r"\bBEGIN\s+IMMEDIATE\b",
        "SELECT 1",
        query,
        flags=re.IGNORECASE,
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
    translated = re.sub(
        r"\s+COLLATE\s+NOCASE\b", "", translated, flags=re.IGNORECASE
    )
    translated = re.sub(
        r"\)\s*WITHOUT\s+ROWID\b", ")", translated, flags=re.IGNORECASE
    )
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
        if character == "?" and not in_string:
            result.append("%s")
        else:
            result.append(character)
        index += 1
    return "".join(result)


def create_database(settings: dict[str, object]) -> DatabaseBackend:
    """Create the configured database backend."""
    backend = os.environ.get(
        "HMWZ_DATABASE_BACKEND", str(settings.get("backend", "sqlite"))
    ).lower()
    if backend == "sqlite":
        folder = str(settings.get("folder", "data"))
        filename = str(settings.get("filename", "data.db"))
        return Database(folder=folder, filename=filename)
    if backend in {"postgres", "postgresql"}:
        environment_key = str(settings.get("url_env", "HMWZ_DATABASE_URL"))
        connection_string = os.environ.get(environment_key)
        if not connection_string:
            raise RuntimeError(
                f"PostgreSQL requires the {environment_key} environment variable."
            )
        return PostgresDatabase(
            connection_string=connection_string,
            manage_schema=os.environ.get(
                "HMWZ_DATABASE_MANAGE_SCHEMA",
                str(bool(settings.get("manage_schema", True))),
            ).lower()
            in {"1", "true", "yes"},
        )
    raise ValueError(f"Unsupported database backend: {backend}")
