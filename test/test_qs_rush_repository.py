from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import cast

import discord
import pytest
from sqlalchemy.engine import make_url

from bot import AVAILABLE_MODULE_DESCRIPTORS
from hmwz.database_contracts import prepare_database_manifest
from hmwz.db.runtime import DatabaseRuntime
from hs.qs.donation.models import DonationType
from hs.qs.donation.repositories import QsRushDonationRepository
from hs.qs.donation.snapshot.builder import QsRushDonationSnapshotBuilder


@pytest.mark.asyncio
async def test_qs_rush_repository_preserves_history_when_resetting_cycles() -> None:
    database = DatabaseRuntime(make_url("sqlite+aiosqlite:///:memory:"))
    try:
        manifest = prepare_database_manifest(AVAILABLE_MODULE_DESCRIPTORS)
        async with database.async_engine.begin() as connection:
            await connection.run_sync(manifest.metadata.create_all)
        guild = cast(discord.Guild, SimpleNamespace(id=1, name="guild"))
        member = cast(
            discord.Member,
            SimpleNamespace(id=10, display_name="Member"),
        )
        repository = QsRushDonationRepository(database)
        started_at = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        target_at = started_at + timedelta(days=9)
        donation_type = DonationType(
            name="Rush",
            kind="time_reduction",
            unit="crystals",
            input_mode="free",
            choices=(),
            time_reductions=("1h", "8h", "24h"),
        )

        assert await repository.configure_channel(
            guild=guild,
            channel_id=20,
            title="Rush",
            description="",
            goal_hours=216,
            rush_start_at=started_at,
            target_at=target_at,
        )
        assert await repository.configure_type(
            guild=guild, channel_id=20, donation_type=donation_type
        )
        assert await repository.add_donation(
            guild=guild,
            channel_id=20,
            member=member,
            donation_type=donation_type,
            amount=Decimal(28),
            time_reduction="1h",
            rush_quoted_at=started_at,
        )

        summary = await repository.get_summary(guild=guild, channel_id=20, cycle=1)
        assert summary is not None
        assert summary.donation_count == 1
        assert summary.time_reduction_hours == 1

        assert await repository.reset_cycle(
            guild=guild,
            channel_id=20,
            rush_start_at=started_at + timedelta(days=10),
            target_at=started_at + timedelta(days=19),
        )
        channel = await repository.get_channel(guild=guild, channel_id=20)
        assert channel is not None
        assert channel.current_cycle == 2
        records = await repository.get_donations_for_export(guild=guild, channel_id=20)
        assert records is not None
        assert len(records) == 1
        assert records[0].cycle == 1

        builder = QsRushDonationSnapshotBuilder(guild=guild, donations=repository)
        snapshot = await builder.build(
            configuration=channel,
            destination_channel_id=30,
            event_type="cycle-reset",
        )
        assert snapshot is not None
        assert snapshot.payload["cycle"] == 2
        assert len(snapshot.payload["donations"]) == 1
    finally:
        await database.close()


@pytest.mark.asyncio
async def test_qs_rush_repository_rechecks_quoted_price_and_availability() -> None:
    database = DatabaseRuntime(make_url("sqlite+aiosqlite:///:memory:"))
    try:
        manifest = prepare_database_manifest(AVAILABLE_MODULE_DESCRIPTORS)
        async with database.async_engine.begin() as connection:
            await connection.run_sync(manifest.metadata.create_all)
        guild = cast(discord.Guild, SimpleNamespace(id=1, name="guild"))
        member = cast(discord.Member, SimpleNamespace(id=10, display_name="Member"))
        repository = QsRushDonationRepository(database)
        started_at = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        donation_type = DonationType(
            name="Rush",
            kind="time_reduction",
            unit="crystals",
            input_mode="free",
            choices=(),
            time_reductions=("24h",),
        )
        assert await repository.configure_channel(
            guild=guild,
            channel_id=20,
            title="Rush",
            description="",
            rush_start_at=started_at,
            target_at=started_at + timedelta(days=9),
        )
        assert await repository.configure_type(
            guild=guild, channel_id=20, donation_type=donation_type
        )

        assert not await repository.add_donation(
            guild=guild,
            channel_id=20,
            member=member,
            donation_type=donation_type,
            amount=Decimal(1),
            time_reduction="24h",
            rush_quoted_at=started_at,
        )
        summary = await repository.get_summary(guild=guild, channel_id=20, cycle=1)
        assert summary is not None
        assert summary.donation_count == 0
        assert summary.time_reduction_hours == 0
    finally:
        await database.close()
