"""Snapshot observation for account verification and Player-ID synchronization."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from hmwz.client.snapshots import SnapshotDocument

if TYPE_CHECKING:
    from hs.module import HadesStarModule

_logger = logging.getLogger(__name__)


def _player_pairs(payload: object) -> tuple[tuple[str, str], ...]:
    if not isinstance(payload, dict):
        return ()
    candidates = []
    players = payload.get("Players")
    if isinstance(players, list):
        candidates.extend(players)
    player = payload.get("Player")
    if isinstance(player, dict):
        candidates.append(player)
    pairs: list[tuple[str, str]] = []
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        player_id = candidate.get("PlayerID")
        player_name = candidate.get("PlayerName")
        if (
            isinstance(player_id, str)
            and player_id.strip()
            and isinstance(player_name, str)
            and player_name.strip()
        ):
            pairs.append((player_id.strip(), player_name.strip()))
    return tuple(pairs)


class AccountSnapshotProcessor:
    """Observe every Hades Star snapshot without owning payload dispatch."""

    def __init__(self, module: HadesStarModule) -> None:
        self.module = module

    async def process(self, document: SnapshotDocument) -> bool:
        """Verify active attempts and synchronize verified player names."""
        await self.module.account_verification.process_payload(document.payload)
        for player_id, player_name in _player_pairs(document.payload):
            records = await self.module.account_provider.get(
                guild=self.module.guild, account_id=player_id
            )
            synchronized = await self.module.account_provider.synchronize_name(
                guild=self.module.guild,
                account_id=player_id,
                account_name=player_name,
            )
            if not synchronized:
                if records:
                    _logger.warning(
                        "Account name synchronization for PlayerID %r conflicted "
                        "with another account in guild %s.",
                        player_id,
                        self.module.guild.id,
                    )
                continue
            if records and records[0].account_name != player_name:
                await self.module.registration.registrations.rename_account(
                    guild=self.module.guild,
                    member=records[0].member,
                    account=records[0].account_name,
                    new_account=player_name,
                )
                await self.module.registration.compose_registration_overview(force=True)
        return True
