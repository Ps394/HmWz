from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import discord
import pytest
from sqlalchemy.engine import make_url

from bot import AVAILABLE_MODULE_DESCRIPTORS
from hmwz.database_contracts import prepare_database_manifest
from hmwz.db.runtime import DatabaseRuntime
from hs.fs.models import DonationType
from hs.fs.repositories import FsRepository
from hs.fs.snapshot.builder import FsSnapshotBuilder
from hs.fs.type.credit.validation import parse_amount, parse_donation_choices


def test_credit_amount_and_choice_validation() -> None:
    assert parse_amount("1000.50") == Decimal("1000.50")
    assert parse_donation_choices("100; 500; 1.000") == (
        "100",
        "500",
        "1000",
    )
    with pytest.raises(ValueError):
        parse_donation_choices("100; 100")
    with pytest.raises(ValueError):
        parse_amount("-1")


def test_fs_catalogs_are_credit_only_and_parallel() -> None:
    root = Path(__file__).parents[1] / "src" / "hs" / "fs" / "i18n"
    catalogs = {
        kind: {
            language: json.loads((root / kind / f"{language}.json").read_text())
            for language in ("de", "en")
        }
        for kind in ("runtime", "command")
    }

    for languages in catalogs.values():
        assert set(languages["de"]) == set(languages["en"])
    assert set(catalogs["runtime"]["en"]) >= {
        "fs.credit.name",
        "fs.credit.confirm",
        "fs.setup.save",
    }
    assert not any("rush" in key for key in catalogs["runtime"]["en"])
    assert {
        "command.description.fs.setup",
        "command.description.fs.remove",
        "command.description.fs.reset",
        "command.description.fs.snapshot",
        "group.description.fs.group",
    } <= set(catalogs["command"]["en"])


@pytest.mark.asyncio
async def test_fs_credit_repository_preserves_cycles_ranking_and_snapshot() -> None:
    database = DatabaseRuntime(make_url("sqlite+aiosqlite:///:memory:"))
    try:
        manifest = prepare_database_manifest(AVAILABLE_MODULE_DESCRIPTORS)
        async with database.async_engine.begin() as connection:
            await connection.run_sync(manifest.metadata.create_all)
        guild = cast(discord.Guild, SimpleNamespace(id=1, name="guild"))
        member = cast(discord.Member, SimpleNamespace(id=10, display_name="Donor"))
        repository = FsRepository(database)
        donation_type = DonationType(
            name="Credit",
            unit="credits",
            input_mode="choice",
            choices=("100", "500"),
        )

        assert await repository.configure_channel(
            guild=guild,
            channel_id=20,
            title="Credit donations",
            description="",
            show_ranking=True,
            export_channel_id=30,
        )
        assert await repository.configure_type(
            guild=guild, channel_id=20, donation_type=donation_type
        )
        assert await repository.add_donation(
            guild=guild,
            channel_id=20,
            member=member,
            donation_type=donation_type,
            amount=Decimal(100),
        )
        assert await repository.add_donation(
            guild=guild,
            channel_id=20,
            member=member,
            donation_type=donation_type,
            amount=Decimal(500),
        )

        ranking = await repository.get_ranking(
            guild=guild, channel_id=20, unit="credits"
        )
        assert [
            (rank.member_id, rank.amount, rank.donation_count) for rank in ranking
        ] == [(10, Decimal(600), 2)]
        assert await repository.reset_cycle(guild=guild, channel_id=20)
        channel = await repository.get_channel(guild=guild, channel_id=20)
        assert channel is not None
        assert channel.current_cycle == 2
        records = await repository.get_donations_for_export(guild=guild, channel_id=20)
        assert records is not None
        assert len(records) == 2

        builder = FsSnapshotBuilder(guild=guild, donations=repository)
        snapshot = await builder.build(
            configuration=channel,
            destination_channel_id=30,
            event_type="cycle-reset",
        )
        assert snapshot is not None
        assert snapshot.payload["cycle"] == 2
        assert len(snapshot.payload["donations"]) == 2
    finally:
        await database.close()


def test_fs_donation_type_has_no_rush_state() -> None:
    value = DonationType(
        name="Credit",
        unit="credits",
        input_mode="free",
        choices=(),
    )

    assert not hasattr(value, "kind")
    assert not hasattr(value, "time_reductions")
