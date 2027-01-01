from __future__ import annotations

import pytest
from sqlalchemy import event, select, text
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
