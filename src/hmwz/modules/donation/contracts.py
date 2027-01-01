"""Contracts for donation types contributed by extensions."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DonationTypeContribution:
    """Describe one extension-owned donation type."""

    key: str
    kind: str
    name_key: str
    unit_key: str
    emoji_symbol: str
    workflow: str
