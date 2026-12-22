"""Resolve H&S player names to configured Discord identities."""

from __future__ import annotations

import logging
import unicodedata
from dataclasses import dataclass
from typing import TYPE_CHECKING

import discord
from sqlalchemy import select

from hmwz.db.models import MemberGameAccount

if TYPE_CHECKING:
    from hmwz.db.repository import SessionRepository

_logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ResolvedHsPlayer:
    """A unique Discord identity matched from an H&S player name."""

    member_id: int
    game_account: str | None
    display_name: str


def normalize_hs_player_name(value: str) -> str:
    """Normalize letters and digits for tolerant H&S name matching."""
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return "".join(
        character
        for character in normalized
        if unicodedata.category(character)[0] in {"L", "N"}
    )


async def resolve_hs_player(
    *,
    guild: discord.Guild,
    game_accounts: SessionRepository,
    player_name: str,
) -> ResolvedHsPlayer | None:
    """Resolve an H&S name by unique account match, then Discord display name."""
    exact_name = player_name.strip().casefold()
    normalized_name = normalize_hs_player_name(player_name)
    if not normalized_name:
        return None
    async with game_accounts.session_factory() as session:
        records = (
            await session.scalars(
                select(MemberGameAccount).where(
                    MemberGameAccount.guild == guild.id
                )
            )
        ).all()

    account_candidates = {
        (record.member, record.account)
        for record in records
        if record.account.strip().casefold() == exact_name
    }
    if len(account_candidates) == 1:
        member_id, account = account_candidates.pop()
        return ResolvedHsPlayer(member_id, account, account)
    if not account_candidates:
        account_candidates = {
            (record.member, record.account)
            for record in records
            if normalize_hs_player_name(record.account) == normalized_name
        }
        if len(account_candidates) == 1:
            member_id, account = account_candidates.pop()
            return ResolvedHsPlayer(member_id, account, account)

    candidates: set[tuple[int, str | None, str]] = set()
    members = getattr(guild, "members", ())
    if not isinstance(members, (list, tuple, set)):
        members = ()
    for member in members:
        if not isinstance(member, discord.Member):
            continue
        display_name = member.display_name.strip()
        if (
            display_name.casefold() == exact_name
            or normalize_hs_player_name(display_name) == normalized_name
        ):
            candidates.add((member.id, None, display_name))
    if len(candidates) == 1:
        member_id, game_account, display_name = candidates.pop()
        return ResolvedHsPlayer(member_id, game_account, display_name)
    if len(account_candidates) > 1 or len(candidates) > 1:
        _logger.warning(
            "H&S player %r matched multiple identities in guild %s.",
            player_name,
            guild.id,
        )
    return None
