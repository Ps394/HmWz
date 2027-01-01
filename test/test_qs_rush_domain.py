from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import discord
import pytest

from hs.qs.donation.type.rush.pricing import (
    available_rush_durations,
    rush_donation_cost,
)


def test_qs_rush_pricing_preserves_duration_and_boundary_rules() -> None:
    started_at = datetime(2027, 1, 1, tzinfo=UTC)

    assert available_rush_durations(
        started_at=started_at,
        now=started_at,
        accelerated_hours=0,
    ) == (24, 8, 1)
    assert (
        rush_donation_cost(
            started_at=started_at,
            now=started_at,
            duration_hours=24,
            accelerated_hours=48,
        )
        == 667
    )
    assert (
        rush_donation_cost(
            started_at=started_at,
            now=started_at,
            duration_hours=24,
            accelerated_hours=120,
        )
        == 1334
    )


def test_qs_rush_catalogs_own_parallel_runtime_and_command_keys() -> None:
    root = Path(__file__).parents[1] / "src" / "hs" / "qs" / "i18n"
    runtime = {
        language: json.loads((root / "runtime" / f"{language}.json").read_text())
        for language in ("de", "en")
    }
    command = {
        language: json.loads((root / "command" / f"{language}.json").read_text())
        for language in ("de", "en")
    }

    assert set(runtime["de"]) == set(runtime["en"])
    assert set(command["de"]) == set(command["en"])
    assert "qs.donation.rush.pricing" in runtime["en"]
    assert not any("credit" in key for key in runtime["en"] if key.startswith("qs."))
    assert {
        "qs.donation.command.remove",
        "qs.donation.command.reset",
        "qs.donation.command.snapshot",
    } <= set(command["en"])


@pytest.mark.asyncio
async def test_rush_setup_uses_the_qs_eruption_as_its_target() -> None:
    from hs.qs.donation.setup import rush_setup_draft

    eruption_start = int(datetime(2027, 1, 12, tzinfo=UTC).timestamp())
    repository = SimpleNamespace(
        get_channel=lambda **kwargs: None,
        get_type=lambda **kwargs: None,
        get_summary=lambda **kwargs: SimpleNamespace(time_reduction_hours=0),
    )
    module = cast(
        object,
        SimpleNamespace(
            guild=cast(discord.Guild, SimpleNamespace(id=1)),
            client=SimpleNamespace(
                get_guild_timezone=lambda guild_id: "UTC",
            ),
            donations=repository,
        ),
    )

    async def get_channel(**kwargs):
        return None

    async def get_type(**kwargs):
        return None

    async def get_summary(**kwargs):
        return SimpleNamespace(time_reduction_hours=0)

    async def get_timezone(guild_id: int) -> str:
        return "UTC"

    repository.get_channel = get_channel
    repository.get_type = get_type
    repository.get_summary = get_summary
    module.client.get_guild_timezone = get_timezone
    interaction = cast(discord.Interaction, SimpleNamespace())

    draft = await rush_setup_draft(
        module, 5, 6, interaction, eruption_start=eruption_start
    )

    assert draft.target_at == datetime.fromtimestamp(eruption_start, UTC)
    assert draft.rush_start_at is not None
    assert draft.rush_start_at < draft.target_at
