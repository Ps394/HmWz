"""Resolve the Rush child service from the QS guild module."""

from __future__ import annotations

import discord

from ...donation.module import QsRushDonationModule
from ..eruption.common import get_module


async def get_rush_module(
    interaction: discord.Interaction,
) -> QsRushDonationModule | None:
    """Return the QS-owned Rush service for one valid guild interaction."""
    module = await get_module(interaction)
    return module.donation if module is not None else None
