"""Aggregated ice-planet boost participation."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class BoostParticipant:
    """One player and the number of boost events attributed to them."""

    player_name: str
    boosts: int
