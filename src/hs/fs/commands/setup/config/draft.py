"""Mutable configuration collected by the guided setup."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING
from hmwz.utils.timezones import DEFAULT_GUILD_TIMEZONE

if TYPE_CHECKING:
    from ....module import FsModule


@dataclass(slots=True)
class DonationSetupDraft:
    """Mutable settings collected by the donation setup menu."""

    module: FsModule
    channel_id: int
    owner_id: int
    title: str
    description: str
    unit: str
    choices: tuple[str, ...]
    recent_limit: int
    show_ranking: bool
    timezone_name: str = DEFAULT_GUILD_TIMEZONE
    show_donations: bool = True
    donations_enabled: bool = True
    export_channel_id: int | None = None
    ranking_channel_id: int | None = None
