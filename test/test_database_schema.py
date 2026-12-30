from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import cast

import discord
import pytest

from hmwz.client.repositories import ServerRepository
from hmwz.modules.hs.account.repositories import MemberGameAccountRepository
from hmwz.modules.hs.wz.repositories import (
    ChannelRepository,
)
from hmwz.modules.registration.repositories import (
    MemberRegistrationRepository,
    RegistrationMessageRepository,
    RegistrationRoleRepository,
    RegistrationSettingsRepository,
)
from hmwz.db.legacy import Base, Database


def make_repositories(database: Database) -> tuple[Base, ...]:
    return (
        ServerRepository(database),
        RegistrationRoleRepository(database),
        RegistrationSettingsRepository(database),
        MemberRegistrationRepository(database),
        MemberGameAccountRepository(database),
        RegistrationMessageRepository(database),
        ChannelRepository(database),
    )


async def initialize_schema(database: Database) -> tuple[Base, ...]:
    repositories = make_repositories(database)
    for repository in repositories:
        assert await database.execute(repository.table)
    return repositories


@pytest.mark.asyncio
async def test_schema_is_explicit_idempotent_and_referentially_valid(
    tmp_path: Path,
) -> None:
    database = Database(folder=str(tmp_path), filename="schema.db")
    repositories = await initialize_schema(database)

    for repository in repositories:
        assert await database.execute(repository.table)

    tables = await database.fetch_all(
        "SELECT name FROM sqlite_master WHERE type = 'table'"
    )
    table_names = {row["name"] for row in tables}
    assert table_names == {
        "servers",
        "registration_roles",
        "registration_settings",
        "registration_members",
        "game_accounts",
        "registration_messages",
        "hs_wz_channels",
    }

    for table_name in table_names - {"servers"}:
        foreign_keys = await database.fetch_all(
            f'PRAGMA foreign_key_list("{table_name}")'
        )
        for foreign_key in foreign_keys:
            assert foreign_key["table"] == "servers"

    assert not await database.fetch_all("PRAGMA foreign_key_check")


@pytest.mark.asyncio
async def test_game_accounts_schema_migrates_existing_rows(tmp_path: Path) -> None:
    database = Database(folder=str(tmp_path), filename="game-accounts.db")
    assert await database.execute(
        """
        CREATE TABLE GameAccounts (
            guild INTEGER NOT NULL,
            member INTEGER NOT NULL,
            account TEXT COLLATE NOCASE NOT NULL,
            PRIMARY KEY (guild, member, account),
            UNIQUE (guild, account)
        ) WITHOUT ROWID
        """
    )
    assert await database.execute(
        "INSERT INTO GameAccounts (guild, member, account) VALUES (?, ?, ?)",
        (123, 234, "Main"),
    )

    repository = MemberGameAccountRepository(database)
    assert await repository.migrate_schema()
    assert await repository.migrate_schema()

    columns = await database.fetch_all('PRAGMA table_info("game_accounts")')
    column_names = {column["name"] for column in columns}
    assert {
        "guild",
        "member",
        "member_name",
        "member_display_name",
        "account",
        "account_name",
        "is_main",
    }.issubset(column_names)
    migrated = await database.fetch_one(
        """
        SELECT guild, member, member_name, member_display_name, account, account_name, is_main
        FROM game_accounts
        """
    )
    assert migrated is not None
    assert tuple(migrated) == (123, 234, "", "", None, "Main", 1)


@pytest.mark.asyncio
async def test_schema_enforces_server_foreign_keys(tmp_path: Path) -> None:
    database = Database(folder=str(tmp_path), filename="foreign-keys.db")
    await initialize_schema(database)

    repository = RegistrationSettingsRepository(database)
    guild = cast(
        discord.Guild,
        SimpleNamespace(
            id=987654321,
            name="missing guild",
            get_channel_or_thread=lambda channel_id: None,
            get_member=lambda member_id: None,
        ),
    )

    executed = await repository.upsert(
        guild=guild,
        channel_id=456,
    )

    assert not executed
    assert await database.fetch_one("SELECT 1 FROM registration_settings") is None

