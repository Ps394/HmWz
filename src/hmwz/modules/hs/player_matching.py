"""Resolve H&S player names to configured Discord identities."""

from __future__ import annotations

import logging
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import TYPE_CHECKING

import discord
from sqlalchemy import select

from hmwz.db.models import MemberGameAccount

if TYPE_CHECKING:
    from hmwz.db.repository import SessionRepository

_logger = logging.getLogger(__name__)
_MIN_NAME_SIMILARITY = 0.95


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


def find_similar_name(
    value: str,
    candidates: Iterable[str],
    *,
    min_similarity: float = _MIN_NAME_SIMILARITY,
) -> str | None:
    """Return the unique highest-scoring candidate above the similarity threshold."""
    if not 0 <= min_similarity <= 1:
        raise ValueError("min_similarity must be between 0 and 1.")
    normalized_value = normalize_hs_player_name(value)
    if not normalized_value:
        return None

    best_candidate: str | None = None
    best_score = -1.0
    tied = False
    for candidate in candidates:
        normalized_candidate = normalize_hs_player_name(candidate)
        if not normalized_candidate:
            continue
        score = SequenceMatcher(
            None, normalized_value, normalized_candidate, autojunk=False
        ).ratio()
        if score < min_similarity:
            continue
        if score > best_score:
            best_candidate = candidate
            best_score = score
            tied = False
        elif score == best_score:
            tied = True
    return None if tied else best_candidate


async def resolve_hs_player(
    *,
    guild: discord.Guild,
    game_accounts: SessionRepository,
    player_name: str,
    player_id: str | None = None,
) -> ResolvedHsPlayer | None:
    """Resolve an H&S player ID or name to a configured Discord identity."""
    exact_name = player_name.strip().casefold()
    normalized_name = normalize_hs_player_name(player_name)
    if not normalized_name:
        return None
    exact_id = player_id.strip() if player_id is not None else ""
    async with game_accounts.session_factory() as session:
        records = (
            await session.scalars(
                select(MemberGameAccount).where(
                    MemberGameAccount.guild == guild.id
                )
            )
        ).all()

    if exact_id:
        id_candidates = {
            (record.member, record.account)
            for record in records
            if record.account_id == exact_id
        }
        if len(id_candidates) == 1:
            member_id, account = id_candidates.pop()
            return ResolvedHsPlayer(member_id, account, account)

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
    if not account_candidates and not candidates:
        similar_account = find_similar_name(
            player_name,
            tuple(record.account for record in records),
        )
        if similar_account is not None:
            similar_candidates = [
                (record.member, record.account)
                for record in records
                if record.account == similar_account
            ]
            if len(similar_candidates) == 1:
                member_id, account = similar_candidates[0]
                return ResolvedHsPlayer(member_id, account, account)
    if len(account_candidates) > 1 or len(candidates) > 1:
        _logger.warning(
            "H&S player %r matched multiple identities in guild %s.",
            player_name,
            guild.id,
        )
    return None
