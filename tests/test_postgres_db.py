from __future__ import annotations

import json
import os
import runpy
import shutil
import sqlite3
import subprocess
import sys
from collections.abc import AsyncIterator
from pathlib import Path
from typing import cast

import pytest
import pytest_asyncio
import psycopg
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    Integer,
    MetaData,
    Table,
    select,
    text,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.engine import make_url

from hmwz.db.base import Base
from hmwz.db.engine import create_engine_and_sessionmaker, database_url
from hmwz.db.models import Server
from hmwz.db.migrations import prepare_fresh_database
from hmwz.db.session import transaction
from hmwz.db.legacy import (
    Database,
    PostgresDatabase,
    PostgresRow,
    _translate_postgres_sql,
    create_database,
)


@pytest.fixture
def dashboard_migration_project(tmp_path: Path) -> tuple[Path, Path, dict[str, str]]:
    root = Path(__file__).resolve().parents[1]
    shutil.copytree(root / "alembic", tmp_path / "alembic")
    shutil.copy(root / "alembic.ini", tmp_path / "alembic.ini")
    database = tmp_path / "bot.db"
    database.touch()
    (tmp_path / "configuration.json").write_text(
        json.dumps({"database": {"url": "sqlite+aiosqlite:///bot.db"}}),
        encoding="utf-8",
    )
    env = os.environ.copy()
    for key in ("DB_URL", "HMWZ_DATABASE_URL", "HMWZ_MIGRATION_DATABASE_URL"):
        env.pop(key, None)
    env["PYTHONPATH"] = str(root / "src")
    return tmp_path, database, env


def _run_dashboard_migration_module(
    project: Path, env: dict[str, str], *arguments: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", *arguments],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def _run_dashboard_upgrade(
    project: Path, env: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    root = Path(__file__).resolve().parents[1]
    return _run_dashboard_migration_module(
        project, env, "alembic", "-c", str(root / "alembic.ini"),
        "-x", "dashboard_update=1", "upgrade", "head",
    )


def test_dashboard_migration_applies_pending_revision_and_is_repeatable(
    dashboard_migration_project: tuple[Path, Path, dict[str, str]],
) -> None:
    project, database, env = dashboard_migration_project
    root = Path(__file__).resolve().parents[1]
    baseline = _run_dashboard_migration_module(
        project, env, "alembic", "-c", str(root / "alembic.ini"),
        "upgrade", "9337f8696815",
    )
    assert baseline.returncode == 0, baseline.stderr

    for _ in range(2):
        result = _run_dashboard_upgrade(project, env)
        assert result.returncode == 0, result.stderr

    with sqlite3.connect(database) as connection:
        assert connection.execute(
            "SELECT version_num FROM alembic_version"
        ).fetchone() == ("51d9f4a2c8e1",)
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
    assert {"snapshot_channels", "snapshot_routes"} <= tables


def test_dashboard_migration_launcher_uses_configured_environment_files(
    dashboard_migration_project: tuple[Path, Path, dict[str, str]],
) -> None:
    project, database, env = dashboard_migration_project
    bash = shutil.which("bash")
    if os.name == "nt":
        git_bash = Path(r"C:\Program Files\Git\bin\bash.exe")
        bash = str(git_bash) if git_bash.is_file() else None
    if bash is None:
        pytest.skip("Bash is required")
    root = Path(__file__).resolve().parents[1]
    script_dir = project / "scripts" / "linux"
    script_dir.mkdir(parents=True)
    for name in ("common.bash", "migrate_dashboard_update.bash"):
        shutil.copy(root / "scripts" / "linux" / name, script_dir / name)
    bot_env = project / "bot.env"
    bot_env.write_text("HMWZ_DATABASE_URL=sqlite+aiosqlite:///bot.db\n")
    migration_env = project / "migration.env"
    migration_env.write_text(
        "HMWZ_MIGRATION_DATABASE_URL=sqlite+aiosqlite:///bot.db\n"
    )
    env.pop("HMWZ_INSTANCE", None)
    missing_instance = subprocess.run(
        [bash, str(script_dir / "migrate_dashboard_update.bash"), sys.executable],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert missing_instance.returncode != 0
    assert "HMWZ_INSTANCE" in missing_instance.stderr

    env.update(
        HMWZ_INSTANCE="test",
        HMWZ_DATABASE_ENV_FILE=str(bot_env),
        HMWZ_MIGRATION_ENV_FILE=str(project / "missing.env"),
    )
    missing_environment = subprocess.run(
        [bash, str(script_dir / "migrate_dashboard_update.bash"), sys.executable],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert missing_environment.returncode != 0
    assert "Migrationsumgebung nicht gefunden" in missing_environment.stderr
    env["HMWZ_MIGRATION_ENV_FILE"] = str(migration_env)

    result = subprocess.run(
        [bash, str(script_dir / "migrate_dashboard_update.bash"), sys.executable],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )

    assert result.returncode == 0, result.stderr
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone()


def test_dashboard_migration_rejects_unversioned_existing_database(
    dashboard_migration_project: tuple[Path, Path, dict[str, str]],
) -> None:
    project, database, env = dashboard_migration_project
    with sqlite3.connect(database) as connection:
        connection.execute("CREATE TABLE legacy_data (value TEXT)")
        connection.execute("INSERT INTO legacy_data VALUES ('preserved')")

    result = _run_dashboard_upgrade(project, env)

    assert result.returncode != 0
    assert "keinen Alembic-Migrationsstand" in result.stderr
    with sqlite3.connect(database) as connection:
        assert connection.execute("SELECT value FROM legacy_data").fetchone() == (
            "preserved",
        )
        assert connection.execute(
            "SELECT name FROM sqlite_master WHERE name='alembic_version'"
        ).fetchone() is None


def test_dashboard_migration_rejects_different_migration_database(
    dashboard_migration_project: tuple[Path, Path, dict[str, str]],
) -> None:
    project, _, env = dashboard_migration_project
    env["HMWZ_DATABASE_URL"] = "postgresql://bot@127.0.0.1:1/botdb"
    env["HMWZ_MIGRATION_DATABASE_URL"] = "postgresql://owner@127.0.0.1:1/otherdb"

    result = _run_dashboard_upgrade(project, env)

    assert result.returncode != 0
    assert "verschiedene Datenbanken" in result.stderr


def test_dashboard_migration_does_not_create_missing_sqlite_database(
    dashboard_migration_project: tuple[Path, Path, dict[str, str]],
) -> None:
    project, _, env = dashboard_migration_project
    env["HMWZ_DATABASE_URL"] = "sqlite+aiosqlite:///missing.db"

    result = _run_dashboard_upgrade(project, env)

    assert result.returncode != 0
    assert "SQLite-Datenbankdatei fehlt" in result.stderr
    assert not (project / "missing.db").exists()


def test_dashboard_migration_upgrades_postgresql_with_separate_roles(
    dashboard_migration_project: tuple[Path, Path, dict[str, str]],
) -> None:
    owner_url = os.environ.get("HMWZ_TEST_MIGRATION_DATABASE_URL")
    bot_url = os.environ.get("HMWZ_TEST_BOT_DATABASE_URL")
    if not owner_url or not bot_url:
        pytest.skip("A dedicated PostgreSQL migration test database is required.")
    project, _, env = dashboard_migration_project
    connection_url = make_url(owner_url).set(drivername="postgresql")
    with psycopg.connect(connection_url.render_as_string(hide_password=False)) as conn:
        tables = conn.execute(
            "SELECT tablename FROM pg_tables WHERE schemaname = current_schema()"
        ).fetchall()
        assert not tables, "The PostgreSQL migration test database must be empty."

    root = Path(__file__).resolve().parents[1]
    env["HMWZ_DATABASE_URL"] = owner_url
    baseline = _run_dashboard_migration_module(
        project, env, "alembic", "-c", str(root / "alembic.ini"),
        "upgrade", "9337f8696815",
    )
    assert baseline.returncode == 0, baseline.stderr
    env["HMWZ_DATABASE_URL"] = bot_url
    without_owner = _run_dashboard_upgrade(project, env)
    assert without_owner.returncode != 0
    env["HMWZ_MIGRATION_DATABASE_URL"] = owner_url

    for _ in range(2):
        result = _run_dashboard_upgrade(project, env)
        assert result.returncode == 0, result.stderr

    connection_url = make_url(bot_url).set(drivername="postgresql")
    with psycopg.connect(connection_url.render_as_string(hide_password=False)) as conn:
        assert conn.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "51d9f4a2c8e1",
        )
        conn.execute("SELECT * FROM snapshot_channels LIMIT 1")
        conn.execute("SELECT * FROM snapshot_routes LIMIT 1")


def test_metadata_matches_postgres_legacy_identifier_casing() -> None:
    for table in Base.metadata.tables.values():
        assert table.name == table.name.lower()
        assert all(column.name == column.name.lower() for column in table.columns)


def test_postgres_row_supports_sqlite_access_patterns() -> None:
    row = PostgresRow((1, "active"), ("Guild", "State"))

    assert row[0] == 1
    assert row["guild"] == 1
    assert row["State"] == "active"


def test_translate_postgres_schema_and_parameters() -> None:
    sql = """
        CREATE TABLE Example (
            Id INTEGER PRIMARY KEY AUTOINCREMENT,
            Guild INTEGER NOT NULL,
            Enabled INTEGER NOT NULL DEFAULT 0,
            Account TEXT NOT NULL DEFAULT '' COLLATE NOCASE,
            CreatedAt TEXT DEFAULT CURRENT_TIMESTAMP
        ) WITHOUT ROWID
    """

    translated = _translate_postgres_sql(sql)
    translated_query = _translate_postgres_sql(
        "SELECT * FROM Example WHERE Guild=? AND CreatedAt=?"
    )

    assert "GENERATED BY DEFAULT AS IDENTITY" in translated
    assert "Guild BIGINT" in translated
    assert "WITHOUT ROWID" not in translated
    assert "CURRENT_TIMESTAMP::text" in translated
    assert "Account CITEXT" in translated
    assert "Guild=%s AND CreatedAt=%s" in translated_query


def test_translate_postgres_insert_or_ignore() -> None:
    translated = _translate_postgres_sql(
        "INSERT OR IGNORE INTO Server (Guild, Name) VALUES (?, ?)"
    )

    assert translated.startswith("INSERT INTO Server")
    assert "VALUES (%s, %s)" in translated
    assert translated.endswith("ON CONFLICT DO NOTHING")


def test_create_database_uses_postgres_url_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TEST_HMWZ_DATABASE_URL", "postgresql://example/test")

    database = create_database(
        {
            "backend": "postgresql",
            "url_env": "TEST_HMWZ_DATABASE_URL",
            "manage_schema": False,
        }
    )

    assert isinstance(database, PostgresDatabase)
    assert database.manages_schema is False


def test_create_database_requires_postgres_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("TEST_HMWZ_DATABASE_URL", raising=False)

    with pytest.raises(RuntimeError, match="TEST_HMWZ_DATABASE_URL"):
        create_database({"backend": "postgresql", "url_env": "TEST_HMWZ_DATABASE_URL"})


def test_environment_overrides_configured_database_backend(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HMWZ_DATABASE_BACKEND", "postgresql")
    monkeypatch.setenv("HMWZ_DATABASE_URL", "postgresql://example/test")
    monkeypatch.setenv("HMWZ_DATABASE_MANAGE_SCHEMA", "0")

    database = create_database({"backend": "sqlite"})

    assert isinstance(database, PostgresDatabase)
    assert database.manages_schema is False


def test_migration_converts_sqlite_boolean_values(tmp_path: Path) -> None:
    module = runpy.run_path(
        str(
            Path(__file__).resolve().parents[1]
            / "scripts"
            / "migrate_sqlite_to_postgres.py"
        )
    )
    converter = module["_convert_sqlite_values"]
    connection = sqlite3.connect(tmp_path / "source.db")
    connection.row_factory = sqlite3.Row
    connection.execute("CREATE TABLE Example (Permanent BOOLEAN, Name TEXT)")
    connection.execute("INSERT INTO Example VALUES (1, 'entry')")
    rows = cast(
        list[sqlite3.Row], connection.execute("SELECT * FROM Example").fetchall()
    )

    assert converter(connection, "Example", rows) == [(True, "entry")]
    connection.close()


def test_migration_ports_constraints_and_discord_integers_to_postgres() -> None:
    module = runpy.run_path(
        str(
            Path(__file__).resolve().parents[1]
            / "scripts"
            / "migrate_sqlite_to_postgres.py"
        )
    )
    source = MetaData()
    table = Table(
        "Example",
        source,
        Column("Guild", Integer, nullable=False),
        Column("Status", Integer, nullable=False),
        CheckConstraint("Status IN (0, 1)"),
    )

    target = module["_postgres_table"](table, MetaData())

    assert isinstance(target.c.Guild.type, BigInteger)
    checks = [
        str(constraint.sqltext)
        for constraint in target.constraints
        if isinstance(constraint, CheckConstraint)
    ]
    assert '"Status" IN (0, 1)' in checks


@pytest_asyncio.fixture(params=["sqlite", "postgres"])
async def sqlalchemy_session(
    request: pytest.FixtureRequest,
) -> AsyncIterator[AsyncSession]:
    """Provide an isolated SQLAlchemy session for each backend."""
    if request.param == "sqlite":
        url = "sqlite+aiosqlite:///:memory:"
    else:
        url = os.environ.get("HMWZ_TEST_DATABASE_URL")
        if not url:
            pytest.skip("HMWZ_TEST_DATABASE_URL is not configured.")
    engine, session_factory = create_engine_and_sessionmaker(url)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    async with session_factory() as session:
        try:
            yield session
            await session.rollback()
        finally:
            await session.close()
    await engine.dispose()


def test_database_url_prefers_environment(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    configured = f"sqlite+aiosqlite:///{(tmp_path / 'chosen.db').as_posix()}"
    monkeypatch.setenv("HMWZ_TEST_URL", configured)

    url = database_url(
        {
            "url_env": "HMWZ_TEST_URL",
            "url": "sqlite+aiosqlite:///ignored.db",
        }
    )

    assert url.database == (tmp_path / "chosen.db").as_posix()


def test_database_url_creates_parent_for_configured_sqlite_url(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("DB_URL", raising=False)
    monkeypatch.delenv("HMWZ_DATABASE_URL", raising=False)
    path = tmp_path / "nested" / "data.db"

    url = database_url(
        {
            "url": "sqlite+aiosqlite:///nested/data.db",
            "url_env": "HMWZ_DATABASE_URL",
        }
    )

    assert url.database == "nested/data.db"
    assert path.parent.is_dir()


@pytest.mark.asyncio
@pytest.mark.parametrize("commit_changes", [True, False])
async def test_transaction_commits_or_rolls_back(
    tmp_path: Path, commit_changes: bool
) -> None:
    url = f"sqlite+aiosqlite:///{(tmp_path / 'unit-of-work.db').as_posix()}"
    engine, session_factory = create_engine_and_sessionmaker(url)
    async with engine.begin() as connection:
        await connection.exec_driver_sql(
            "CREATE TABLE Servers (Guild INTEGER PRIMARY KEY, Name TEXT)"
        )

    try:
        async with transaction(session_factory) as session:
            await session.execute(
                text("INSERT INTO Servers (Guild, Name) VALUES (1, 'guild')")
            )
            if not commit_changes:
                raise RuntimeError("rollback")
    except RuntimeError:
        pass

    async with session_factory() as session:
        rows = await session.execute(text("SELECT Guild FROM Servers"))
        assert rows.scalar_one_or_none() == (1 if commit_changes else None)
    await engine.dispose()


@pytest.mark.asyncio
async def test_session_fixture_supports_orm_queries(
    sqlalchemy_session: AsyncSession,
) -> None:
    sqlalchemy_session.add(Server(guild=123, name="guild"))
    await sqlalchemy_session.flush()

    row = await sqlalchemy_session.scalar(select(Server).where(Server.guild == 123))

    assert row is not None
    assert row.name == "guild"


@pytest.mark.asyncio
async def test_prepare_fresh_database_uses_alembic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("DB_URL", raising=False)
    monkeypatch.delenv("HMWZ_DATABASE_URL", raising=False)
    database = Database(folder=str(tmp_path), filename="alembic-bot.db")

    initialized = await prepare_fresh_database(
        database.async_engine, database.url
    )
    initialized_twice = await prepare_fresh_database(
        database.async_engine, database.url
    )

    assert initialized is True
    assert initialized_twice is False
    assert await database.fetch_one("SELECT version_num FROM alembic_version")
    await database.close()
