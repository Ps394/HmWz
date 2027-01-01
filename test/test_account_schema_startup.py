from __future__ import annotations

import pytest
from sqlalchemy import event, inspect, select, text
from sqlalchemy.engine import make_url

from hmwz.db.runtime import DatabaseRuntime
from hs.account.models.game_account import MemberGameAccount
from hs.account.repositories.member_game_accounts import MemberGameAccountRepository


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("manage_schema", "has_alembic"), [(True, True), (False, False)]
)
async def test_managed_account_startup_needs_no_schema_privileges(
    manage_schema: bool, has_alembic: bool
) -> None:
    database = DatabaseRuntime(
        make_url("sqlite+aiosqlite:///:memory:"), manage_schema=manage_schema
    )
    try:
        async with database.async_engine.begin() as connection:
            await connection.run_sync(MemberGameAccount.metadata.create_all)
            if has_alembic:
                await connection.execute(
                    text("CREATE TABLE alembic_version (version_num TEXT)")
                )
                await connection.execute(
                    text("INSERT INTO alembic_version VALUES ('current')")
                )
            await connection.execute(
                MemberGameAccount.__table__.insert(),
                [
                    {"guild": 1, "member": 2, "account_name": "Alpha"},
                    {"guild": 1, "member": 2, "account_name": "Beta"},
                ],
            )

        def forbid_ddl(conn, cursor, statement, parameters, context, executemany):
            if statement.lstrip().upper().startswith(("CREATE ", "ALTER ", "DROP ")):
                raise AssertionError(f"Unexpected schema change: {statement}")

        event.listen(
            database.async_engine.sync_engine, "before_cursor_execute", forbid_ddl
        )
        repository = MemberGameAccountRepository(database)
        assert await repository.migrate_schema()
        async with database.session_factory() as session:
            rows = (
                await session.scalars(
                    select(MemberGameAccount).order_by(MemberGameAccount.account_name)
                )
            ).all()
            assert [(row.account_name, row.is_main) for row in rows] == [
                ("Alpha", True),
                ("Beta", False),
            ]
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_unmanaged_account_startup_still_creates_schema() -> None:
    database = DatabaseRuntime(make_url("sqlite+aiosqlite:///:memory:"))
    try:
        repository = MemberGameAccountRepository(database)
        assert await repository.migrate_schema()
        async with database.session_factory() as session:
            assert (await session.scalars(select(MemberGameAccount))).all() == []
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_unmanaged_legacy_accounts_are_migrated() -> None:
    database = DatabaseRuntime(make_url("sqlite+aiosqlite:///:memory:"))
    try:
        async with database.async_engine.begin() as connection:
            await connection.execute(
                text(
                    "CREATE TABLE gameaccounts (guild INTEGER NOT NULL, "
                    "member_id INTEGER NOT NULL, account TEXT NOT NULL, "
                    "account_id TEXT, PRIMARY KEY (guild, member_id, account))"
                )
            )
            await connection.execute(
                text("INSERT INTO gameaccounts VALUES (1, 2, 'Alpha', 'game-id')")
            )
        repository = MemberGameAccountRepository(database)
        assert await repository.migrate_schema()
        async with database.session_factory() as session:
            row = (await session.scalars(select(MemberGameAccount))).one()
            assert (row.account_name, row.account, row.is_main) == (
                "Alpha",
                "game-id",
                True,
            )
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_unmanaged_game_accounts_table_is_renamed_without_data_loss() -> None:
    database = DatabaseRuntime(make_url("sqlite+aiosqlite:///:memory:"))
    try:
        async with database.async_engine.begin() as connection:
            await connection.execute(
                text(
                    "CREATE TABLE game_accounts ("
                    "guild INTEGER NOT NULL, member INTEGER NOT NULL, "
                    "member_name TEXT NOT NULL DEFAULT '', "
                    "member_display_name TEXT NOT NULL DEFAULT '', "
                    "account TEXT, account_name TEXT COLLATE NOCASE NOT NULL, "
                    "is_main BOOLEAN NOT NULL DEFAULT FALSE, "
                    "PRIMARY KEY (guild, member, account_name))"
                )
            )
            await connection.execute(
                text(
                    "INSERT INTO game_accounts "
                    "(guild, member, account_name, is_main) "
                    "VALUES (1, 2, 'Alpha', TRUE)"
                )
            )

        repository = MemberGameAccountRepository(database)
        assert await repository.migrate_schema()
        async with database.async_engine.connect() as connection:
            table_names = await connection.run_sync(
                lambda sync: set(inspect(sync).get_table_names())
            )
        assert "hs_accounts" in table_names
        assert "game_accounts" not in table_names
        async with database.session_factory() as session:
            rows = (await session.scalars(select(MemberGameAccount))).all()
            assert [(row.account_name, row.is_main) for row in rows] == [
                ("Alpha", True)
            ]
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_unmanaged_account_migration_rejects_ambiguous_tables(
    caplog: pytest.LogCaptureFixture,
) -> None:
    database = DatabaseRuntime(make_url("sqlite+aiosqlite:///:memory:"))
    try:
        async with database.async_engine.begin() as connection:
            await connection.execute(
                text("CREATE TABLE game_accounts (id INTEGER PRIMARY KEY)")
            )
            await connection.execute(
                text("CREATE TABLE hs_accounts (id INTEGER PRIMARY KEY)")
            )

        assert not await MemberGameAccountRepository(database).migrate_schema()
        assert "legacy and current tables coexist" in caplog.text
        async with database.async_engine.connect() as connection:
            table_names = await connection.run_sync(
                lambda sync: set(inspect(sync).get_table_names())
            )
        assert {"game_accounts", "hs_accounts"} <= table_names
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_managed_database_with_missing_account_table_reports_failure(
    caplog: pytest.LogCaptureFixture,
) -> None:
    database = DatabaseRuntime(make_url("sqlite+aiosqlite:///:memory:"))
    try:
        async with database.async_engine.begin() as connection:
            await connection.execute(
                text("CREATE TABLE alembic_version (version_num TEXT)")
            )
            await connection.execute(
                text("INSERT INTO alembic_version VALUES ('current')")
            )
        assert not await MemberGameAccountRepository(database).migrate_schema()
        assert "Failed to normalize main game accounts." in caplog.text
    finally:
        await database.close()
