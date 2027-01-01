"""Persistent channel settings and donation input configuration."""

from dataclasses import dataclass
from typing import Final, Literal

DonationInputMode = Literal["free", "choice"]
DEFAULT_DONATION_CHOICES: Final = ("10000", "100000", "1000000", "8000000")


@dataclass(frozen=True, slots=True)
class DonationType:
    """The single donation unit configured for a channel."""

    name: str
    unit: str
    input_mode: DonationInputMode
    choices: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DonationChannel:
    """Persistent overview settings for a donation channel."""

    channel_id: int
    overview_message_id: int | None
    ranking_message_id: int | None
    title: str
    description: str
    recent_limit: int = 20
    show_ranking: bool = False
    current_cycle: int = 1
    history_message_id: int | None = None
    show_donations: bool = True
    donations_enabled: bool = True
    export_channel_id: int | None = None
    ranking_channel_id: int | None = None
