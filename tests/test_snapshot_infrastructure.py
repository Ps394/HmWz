from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from hmwz.client import Client
from hmwz.client.repositories import ServerRepository
from hmwz.db.legacy import Database
from hmwz.modules.donation.models import DonationChannel
from hmwz.modules.donation.snapshot import DonationSnapshotExporter
from hmwz.client.snapshots import (
    Snapshot,
    SnapshotDocument,
    SnapshotProcessorRegistry,
    SnapshotService,
)
from hmwz.client.snapshots.processing import SnapshotProcessing
from hmwz.client.snapshots.commands.config import (
    SnapshotChannelSettingsView,
    SnapshotConfigView,
)
from hmwz.client.snapshots.discord_reader import DiscordJsonSnapshotReader
from hmwz.client.snapshots.repositories import SnapshotRepository
from hmwz.client.snapshots.storage import TemporarySnapshotStore
from hmwz.modules.registry import REGISTRY


@pytest.fixture
def guild() -> discord.Guild:
    return cast(
        discord.Guild,
        SimpleNamespace(id=123, name="Snapshot Guild"),
    )


def test_client_owns_snapshot_service_outside_module_registry(
    guild: discord.Guild,
    tmp_path: Path,
) -> None:
    client = object.__new__(Client)
    client._database = Database(folder=str(tmp_path), filename="snapshot-client.db")
    client._snapshot_services = {}

    first = client.get_snapshot_service(guild)
    second = client.get_snapshot_service(guild)

    assert isinstance(first, SnapshotService)
    assert second is first
    assert SnapshotService not in REGISTRY


@pytest.fixture
async def snapshot_repository(
    tmp_path: Path, guild: discord.Guild
) -> SnapshotRepository:
    database = Database(folder=str(tmp_path), filename="snapshots.db")
    servers = ServerRepository(database)
    assert await servers.ensure_schema()
    assert await servers.add(guild=guild)
    repository = SnapshotRepository(database)
    assert await repository.ensure_schema()
    return repository


@pytest.mark.asyncio
async def test_channel_can_have_read_and_write_assignments(
    snapshot_repository: SnapshotRepository, guild: discord.Guild
) -> None:
    assert await snapshot_repository.add_channel(
        guild=guild, channel_id=321, direction="read", name="Archive"
    )
    assert await snapshot_repository.add_channel(
        guild=guild, channel_id=321, direction="write", name="Archive"
    )

    read_channels = await snapshot_repository.list_channels(
        guild=guild, direction="read"
    )
    write_channels = await snapshot_repository.list_channels(
        guild=guild, direction="write"
    )

    assert [(row.channel, row.direction) for row in read_channels] == [(321, "read")]
    assert [(row.channel, row.direction) for row in write_channels] == [(321, "write")]


@pytest.mark.asyncio
async def test_removing_channel_removes_its_routes(
    snapshot_repository: SnapshotRepository, guild: discord.Guild
) -> None:
    assert await snapshot_repository.add_channel(
        guild=guild, channel_id=321, direction="write"
    )
    assert await snapshot_repository.set_route(
        guild=guild,
        module_key="donation",
        source_channel_id=789,
        channel_id=321,
        direction="write",
    )

    assert await snapshot_repository.remove_channel(
        guild=guild, channel_id=321, direction="write"
    )

    assert not await snapshot_repository.list_routes(
        guild=guild,
        module_key="donation",
        direction="write",
        source_channel_id=789,
    )


@pytest.mark.asyncio
async def test_bulk_channel_changes_are_persisted_atomically(
    snapshot_repository: SnapshotRepository, guild: discord.Guild
) -> None:
    assert await snapshot_repository.add_channels(
        guild=guild,
        channels=((321, "Archive"), (654, "Backup")),
        direction="write",
    )
    assert await snapshot_repository.remove_channels(
        guild=guild,
        channel_ids=(321,),
        direction="write",
    )

    channels = await snapshot_repository.list_channels(guild=guild, direction="write")
    assert [(channel.channel, channel.name) for channel in channels] == [
        (654, "Backup")
    ]


@pytest.mark.asyncio
async def test_main_setup_panel_contains_navigation_buttons_only(
    guild: discord.Guild,
) -> None:
    module = cast(object, SimpleNamespace(guild=guild))
    panel = SnapshotConfigView(cast(object, module), owner_id=42)

    assert len(panel.children) == 5
    assert all(isinstance(item, discord.ui.Button) for item in panel.children)
    assert {item.label for item in panel.children} == {
        "Lesekanäle hinzufügen",
        "Lesekanäle entfernen",
        "Schreibkanäle hinzufügen",
        "Schreibkanäle entfernen",
        "Schließen",
    }


@pytest.mark.asyncio
async def test_remove_settings_only_offer_configured_channels(
    guild: discord.Guild,
) -> None:
    panel = SnapshotConfigView(
        cast(
            object,
            SimpleNamespace(guild=guild),
        ),
        owner_id=42,
    )
    settings = SnapshotChannelSettingsView(
        panel=panel,
        direction="read",
        action="remove",
        allowed_ids=(321, 654),
        options=(
            discord.SelectOption(label="Configured", value="321"),
            discord.SelectOption(label="Also configured", value="654"),
        ),
    )
    selects = [
        item for item in settings.children if isinstance(item, discord.ui.Select)
    ]

    assert len(selects) == 1
    assert {option.value for option in selects[0].options} == {"321", "654"}


@pytest.mark.asyncio
async def test_donation_export_uses_every_configured_route(
    guild: discord.Guild,
) -> None:
    configuration = DonationChannel(
        channel_id=789,
        overview_message_id=None,
        ranking_message_id=None,
        title="Credits",
        description="",
        goal_hours=None,
        export_channel_id=123,
    )
    donations = Mock()
    donations.get_channel = AsyncMock(return_value=configuration)
    routes = Mock()
    routes.list_routes = AsyncMock(
        return_value=(
            SimpleNamespace(channel=321),
            SimpleNamespace(channel=654),
        )
    )
    delivery = Mock()
    delivery.export = AsyncMock(return_value=True)
    exporter = DonationSnapshotExporter(
        guild=guild,
        donations=donations,
        snapshot_repository=routes,
        exporter=delivery,
    )
    exporter.snapshot_builder.build = AsyncMock(
        side_effect=lambda *, destination_channel_id, **_: Snapshot(
            destination_channel_id=destination_channel_id,
            filename="donation.json",
            payload={"type": "credit-donation"},
        )
    )

    assert await exporter.export(789, "credit-donation")

    assert {
        call.args[0].destination_channel_id for call in delivery.export.await_args_list
    } == {321, 654}


@pytest.mark.asyncio
async def test_discord_reader_validates_and_temporarily_stores_json(
    tmp_path: Path, guild: discord.Guild, monkeypatch: pytest.MonkeyPatch
) -> None:
    content = json.dumps({"type": "game-event", "items": []}).encode()
    attachment = Mock(spec=discord.Attachment)
    attachment.id = 444
    attachment.filename = "snapshot.json"
    attachment.size = len(content)
    attachment.read = AsyncMock(return_value=content)
    message = Mock(spec=discord.Message)
    message.id = 333
    message.attachments = [attachment]
    channel = Mock(spec=discord.TextChannel)
    channel.permissions_for.return_value = SimpleNamespace(
        view_channel=True, read_message_history=True
    )
    guild.me = Mock(spec=discord.Member)
    monkeypatch.setattr(
        "hmwz.client.snapshots.discord_reader.fetch_channel",
        AsyncMock(return_value=channel),
    )
    monkeypatch.setattr(
        "hmwz.client.snapshots.discord_reader.fetch_message",
        AsyncMock(return_value=message),
    )
    storage = TemporarySnapshotStore(tmp_path / "temporary")
    reader = DiscordJsonSnapshotReader(guild, storage=storage)

    document = await reader.read_by_message(channel_id=222, message_id=333)

    assert document.payload == {"type": "game-event", "items": []}
    assert document.sha256 is not None
    stored = tuple(storage.root.rglob("*.json"))
    assert len(stored) == 1
    assert stored[0].read_bytes() == content


@pytest.mark.asyncio
async def test_discord_reader_reads_every_json_attachment(
    tmp_path: Path, guild: discord.Guild, monkeypatch: pytest.MonkeyPatch
) -> None:
    attachments = []
    for index, event_type in enumerate(
        ("QuantumStarBaseDestroyed", "QuantumStarArtifactBoosted"), 1
    ):
        attachment = Mock(spec=discord.Attachment)
        attachment.id = 400 + index
        attachment.filename = f"event-{index}.json"
        attachment.size = 100
        attachment.read = AsyncMock(
            return_value=json.dumps(
                {"EventType": event_type, "Timestamp": "2026-12-14T17:10:10Z"}
            ).encode()
        )
        attachments.append(attachment)
    message = Mock(spec=discord.Message)
    message.id = 333
    message.attachments = attachments
    channel = Mock(spec=discord.TextChannel)
    channel.permissions_for.return_value = SimpleNamespace(
        view_channel=True, read_message_history=True
    )
    guild.me = Mock(spec=discord.Member)
    monkeypatch.setattr(
        "hmwz.client.snapshots.discord_reader.fetch_channel",
        AsyncMock(return_value=channel),
    )
    monkeypatch.setattr(
        "hmwz.client.snapshots.discord_reader.fetch_message",
        AsyncMock(return_value=message),
    )
    reader = DiscordJsonSnapshotReader(
        guild,
        storage=TemporarySnapshotStore(tmp_path / "temporary"),
    )

    documents = await reader.read_all_by_message(channel_id=222, message_id=333)

    assert len(documents) == 2
    assert [document.payload["EventType"] for document in documents] == [
        "QuantumStarBaseDestroyed",
        "QuantumStarArtifactBoosted",
    ]


@pytest.mark.asyncio
async def test_processing_dispatches_hs_event_type() -> None:
    processor = Mock()
    processor.process = AsyncMock(return_value=True)
    registry = SnapshotProcessorRegistry()
    registry.register("qs", "QuantumStarBaseDestroyed", processor)
    processing = SnapshotProcessing(registry)
    document = SnapshotDocument(
        source_type="discord",
        source_id="333",
        guild_id=123,
        payload={"EventType": "QuantumStarBaseDestroyed"},
    )

    assert await processing.process(document)
    processor.process.assert_awaited_once_with(document)


@pytest.mark.asyncio
async def test_global_processing_dispatches_all_matching_processors() -> None:
    qs_processor = Mock()
    qs_processor.process = AsyncMock(return_value=True)
    registration_processor = Mock()
    registration_processor.process = AsyncMock(return_value=True)
    registry = SnapshotProcessorRegistry()
    registry.register("qs", "QuantumStarBaseDestroyed", qs_processor)
    registry.register(
        "registration", "QuantumStarBaseDestroyed", registration_processor
    )
    processing = SnapshotProcessing(registry)
    document = SnapshotDocument(
        source_type="discord",
        source_id="333",
        guild_id=123,
        payload={"EventType": "QuantumStarBaseDestroyed"},
    )

    assert await processing.process(document)
    qs_processor.process.assert_awaited_once_with(document)
    registration_processor.process.assert_awaited_once_with(document)


@pytest.mark.asyncio
async def test_temporary_storage_purges_files_after_fourteen_days(
    tmp_path: Path,
) -> None:
    from datetime import UTC, datetime, timedelta
    import os

    storage = TemporarySnapshotStore(tmp_path / "temporary")
    guild_directory = storage.ensure_root(123) / "123"
    old_file = guild_directory / "old.json"
    recent_file = guild_directory / "recent.json"
    old_file.write_text("{}")
    recent_file.write_text("{}")
    now = datetime.now(UTC)
    os.utime(old_file, (now.timestamp() - timedelta(days=15).total_seconds(),) * 2)

    removed = await storage.purge_expired(now=now)

    assert removed == 1
    assert not old_file.exists()
    assert recent_file.exists()


@pytest.mark.asyncio
async def test_snapshot_module_rechecks_recent_message_from_temporary_storage(
    tmp_path: Path,
    guild: discord.Guild,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import UTC, datetime
    from hmwz.client.snapshots import SnapshotService

    content = json.dumps({"type": "game-event", "items": []}).encode()
    attachment = Mock(spec=discord.Attachment)
    attachment.id = 444
    attachment.filename = "snapshot.json"
    attachment.size = len(content)
    attachment.read = AsyncMock(return_value=content)
    message = Mock(spec=discord.Message)
    message.id = 333
    message.attachments = [attachment]
    message.created_at = datetime.now(UTC)
    message.channel = SimpleNamespace(id=222)
    message.guild = guild

    channel = Mock(spec=discord.TextChannel)
    channel.id = 222
    channel.permissions_for.return_value = SimpleNamespace(
        view_channel=True, read_message_history=True
    )
    guild.me = Mock(spec=discord.Member)

    async def history(*, limit: int):
        assert limit == 100
        yield message

    channel.history = history
    guild.get_channel_or_thread = Mock(return_value=channel)

    monkeypatch.setattr(
        "hmwz.client.snapshots.discord_reader.fetch_channel",
        AsyncMock(return_value=channel),
    )
    monkeypatch.setattr(
        "hmwz.client.snapshots.discord_reader.fetch_message",
        AsyncMock(return_value=message),
    )

    client = SimpleNamespace(
        _database=Database(folder=str(tmp_path), filename="snapshot-module.db")
    )
    module = SnapshotService(guild, client)
    storage = TemporarySnapshotStore(tmp_path / "temporary")
    module.reader = DiscordJsonSnapshotReader(guild, storage=storage)
    module.repository.list_channels = AsyncMock(
        return_value=(SimpleNamespace(channel=222),)
    )
    module.repository.list_routes = AsyncMock(return_value=())

    assert await module.ensure()
    assert await module.ensure()
    assert attachment.read.await_count == 1
