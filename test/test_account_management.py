from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock

import discord
import pytest
from sqlalchemy.engine import make_url

from hmwz.client.snapshots import SnapshotDocument
from hmwz.client.snapshots.processing import SnapshotProcessing
from hmwz.client.snapshots.registries import SnapshotProcessorRegistry
from hmwz.db.runtime import DatabaseRuntime
from hs.account.importer import apply_preview, preview_entries
from hs.account.repositories.member_game_accounts import (
    MemberGameAccountRepository,
)
from hs.account.snapshot_processor import AccountSnapshotProcessor
from hs.account.verification import (
    AccountVerificationService,
    VerificationResult,
    VerificationStart,
    VerificationStartError,
)


class FakeGuild:
    def __init__(self, members: tuple[SimpleNamespace, ...] = ()) -> None:
        self.id = 1
        self.name = "test"
        self._members = members

    def get_member(self, member_id: int) -> SimpleNamespace | None:
        return next(
            (member for member in self._members if member.id == member_id), None
        )

    async def fetch_members(self, *, limit: int | None) -> object:
        del limit
        for member in self._members:
            yield member


def fake_member(member_id: int, name: str) -> SimpleNamespace:
    return SimpleNamespace(
        id=member_id,
        name=name,
        display_name=name,
        discriminator="0",
    )


@pytest.fixture
async def account_repository() -> tuple[DatabaseRuntime, MemberGameAccountRepository]:
    database = DatabaseRuntime(make_url("sqlite+aiosqlite:///:memory:"))
    repository = MemberGameAccountRepository(database)
    assert await repository.migrate_schema()
    yield database, repository
    await database.close()


@pytest.mark.asyncio
async def test_account_repository_rename_verify_and_sync(
    account_repository: tuple[DatabaseRuntime, MemberGameAccountRepository],
) -> None:
    _, repository = account_repository
    guild = cast(discord.Guild, FakeGuild((fake_member(10, "member"),)))
    assert await repository.add(guild=guild, member=10, account="Player One")
    assert await repository.rename(
        guild=guild,
        member=10,
        account="Player One",
        new_account="Player Two",
    )
    assert await repository.verify(
        guild=guild,
        member=10,
        account="Player Two",
        account_id="player-id",
    )
    assert not await repository.rename(
        guild=guild,
        member=10,
        account="Player Two",
        new_account="Blocked",
    )
    assert await repository.synchronize_name(
        guild=guild, account_id="player-id", account_name="Player Three"
    )
    records = await repository.get(guild=guild, member=10)
    assert records is not None
    assert (records[0].account_name, records[0].account_id) == (
        "Player Three",
        "player-id",
    )


@pytest.mark.asyncio
async def test_verification_rejects_an_already_used_player_id(
    account_repository: tuple[DatabaseRuntime, MemberGameAccountRepository],
) -> None:
    _, repository = account_repository
    guild = cast(discord.Guild, FakeGuild())
    assert await repository.add(
        guild=guild, member=10, account="Alpha", account_id="same-id"
    )
    assert await repository.add(guild=guild, member=11, account="Beta")
    service = AccountVerificationService(guild, repository)
    attempt = await service.start(member=11, account="Beta")

    assert await service.process_payload(
        {
            "EventType": "RedStarStarted",
            "StarLevel": 2,
            "DarkRedStar": False,
            "Players": [{"PlayerID": "same-id", "PlayerName": "beta"}],
        }
    )
    assert await attempt.wait() is VerificationResult.CONFLICT
    records = await repository.get(guild=guild, member=11)
    assert records is not None
    assert records[0].account_id is None


@pytest.mark.asyncio
async def test_verification_matches_only_active_rr2_player_name(
    account_repository: tuple[DatabaseRuntime, MemberGameAccountRepository],
) -> None:
    _, repository = account_repository
    guild = cast(discord.Guild, FakeGuild())
    assert await repository.add(guild=guild, member=10, account="Player One")
    service = AccountVerificationService(guild, repository)
    attempt = await service.start(member=10, account="Player One")

    await service.process_payload(
        {
            "EventType": "RedStarStarted",
            "StarLevel": 1,
            "DarkRedStar": False,
            "Players": [{"PlayerID": "wrong", "PlayerName": "Player One"}],
        }
    )
    assert not attempt.future.done()
    await service.process_payload(
        {
            "EventType": "RedStarStarted",
            "StarLevel": 2,
            "DarkRedStar": False,
            "Players": [{"PlayerID": "right", "PlayerName": "PLAYER-ONE"}],
        }
    )
    assert await attempt.wait() is VerificationResult.VERIFIED
    with pytest.raises(VerificationStartError) as error:
        await service.start(member=10, account="Player One")
    assert error.value.reason is VerificationStart.ALREADY_VERIFIED


@pytest.mark.asyncio
async def test_verification_allows_only_one_active_attempt_per_member(
    account_repository: tuple[DatabaseRuntime, MemberGameAccountRepository],
) -> None:
    _, repository = account_repository
    guild = cast(discord.Guild, FakeGuild())
    assert await repository.add(guild=guild, member=10, account="Alpha")
    service = AccountVerificationService(guild, repository)
    await service.start(member=10, account="Alpha")

    with pytest.raises(VerificationStartError) as error:
        await service.start(member=10, account="Alpha")
    assert error.value.reason is VerificationStart.ALREADY_RUNNING


@pytest.mark.asyncio
async def test_verification_expires_without_accepting_late_snapshot(
    account_repository: tuple[DatabaseRuntime, MemberGameAccountRepository],
) -> None:
    _, repository = account_repository
    guild = cast(discord.Guild, FakeGuild())
    assert await repository.add(guild=guild, member=10, account="Alpha")
    service = AccountVerificationService(
        guild, repository, duration=timedelta(seconds=0)
    )
    attempt = await service.start(member=10, account="Alpha")

    await service.process_payload(
        {
            "EventType": "RedStarStarted",
            "StarLevel": 2,
            "DarkRedStar": False,
            "Players": [{"PlayerID": "late", "PlayerName": "Alpha"}],
        }
    )
    assert await attempt.wait() is VerificationResult.EXPIRED
    records = await repository.get(guild=guild, member=10)
    assert records is not None
    assert records[0].account_id is None


@pytest.mark.asyncio
async def test_import_preview_does_not_write_until_applied(
    account_repository: tuple[DatabaseRuntime, MemberGameAccountRepository],
) -> None:
    _, repository = account_repository
    guild = cast(
        discord.Guild,
        FakeGuild((fake_member(10, "alex"), fake_member(11, "blair"))),
    )
    assert await repository.add(guild=guild, member=11, account="Existing")

    preview = await preview_entries(
        guild,
        repository,
        [
            {"discord_username": "alex", "players": ["New"]},
            {"discord_username": "alex", "players": ["Existing"]},
            {"discord_username": "unknown", "players": ["Missing"]},
        ],
    )

    assert preview.count("add") == 1
    assert preview.count("conflict") == 1
    assert preview.count("unresolved") == 1
    assert await repository.get(guild=guild, member=10) is None
    result = await apply_preview(guild, repository, preview)
    assert (result.imported, result.existing, result.skipped) == (1, 0, 2)
    assert (await repository.get(guild=guild, member=10))[0].account == "New"


@pytest.mark.asyncio
async def test_snapshot_processor_synchronizes_verified_name(
    account_repository: tuple[DatabaseRuntime, MemberGameAccountRepository],
) -> None:
    _, repository = account_repository
    guild = cast(discord.Guild, FakeGuild())
    assert await repository.add(
        guild=guild, member=10, account="Old Name", account_id="player-id"
    )
    rename_account = AsyncMock(return_value=True)
    compose_overview = AsyncMock(return_value=True)
    module = SimpleNamespace(
        guild=guild,
        account_provider=repository,
        account_verification=AccountVerificationService(guild, repository),
        registration=SimpleNamespace(
            registrations=SimpleNamespace(rename_account=rename_account),
            compose_registration_overview=compose_overview,
        ),
    )

    await AccountSnapshotProcessor(cast(object, module)).process(
        SnapshotDocument(
            source_type="test",
            source_id="1",
            payload={"Player": {"PlayerID": "player-id", "PlayerName": "New Name"}},
            guild_id=guild.id,
        )
    )

    records = await repository.get(guild=guild, account_id="player-id")
    assert records is not None
    assert records[0].account_name == "New Name"
    rename_account.assert_awaited_once_with(
        guild=guild, member=10, account="Old Name", new_account="New Name"
    )
    compose_overview.assert_awaited_once_with(force=True)


class RecordingObserver:
    def __init__(self) -> None:
        self.documents: list[SnapshotDocument] = []

    async def process(self, document: SnapshotDocument) -> bool:
        self.documents.append(document)
        return True


@pytest.mark.asyncio
async def test_snapshot_wildcard_observer_receives_every_payload() -> None:
    observer = RecordingObserver()
    registry = SnapshotProcessorRegistry()
    registry.register("account", "*", observer)
    document = SnapshotDocument(
        source_type="test",
        source_id="1",
        payload={"EventType": "UnrelatedEvent"},
        guild_id=1,
    )

    assert await SnapshotProcessing(registry).process(document)
    assert observer.documents == [document]
