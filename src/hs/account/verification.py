"""Runtime verification state for Hades Star accounts."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import TYPE_CHECKING

from hs.player_matching import normalize_hs_player_name

if TYPE_CHECKING:
    import discord

    from .repositories import MemberGameAccountRepository

_DEFAULT_DURATION = timedelta(seconds=120)


class VerificationStart(StrEnum):
    """Controlled failures when starting an account verification."""

    NOT_OWNED = "not_owned"
    ALREADY_VERIFIED = "already_verified"
    ALREADY_RUNNING = "already_running"


class VerificationResult(StrEnum):
    """Terminal result of one account verification attempt."""

    VERIFIED = "verified"
    CONFLICT = "conflict"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class VerificationStartError(RuntimeError):
    """Raised when an account cannot enter verification."""

    def __init__(self, reason: VerificationStart) -> None:
        super().__init__(reason.value)
        self.reason = reason


@dataclass(slots=True)
class VerificationAttempt:
    """One expiring verification request."""

    member: int
    account: str
    expires_at: datetime
    future: asyncio.Future[VerificationResult]

    async def wait(self) -> VerificationResult:
        """Wait until the attempt completes or expires."""
        try:
            return await asyncio.wait_for(
                asyncio.shield(self.future),
                timeout=max(
                    0.0,
                    (self.expires_at - datetime.now(UTC)).total_seconds(),
                ),
            )
        except TimeoutError:
            return VerificationResult.EXPIRED


class AccountVerificationService:
    """Coordinate short-lived RR2 verification attempts for one guild."""

    def __init__(
        self,
        guild: discord.Guild,
        repository: MemberGameAccountRepository,
        *,
        duration: timedelta = _DEFAULT_DURATION,
    ) -> None:
        self.guild = guild
        self.repository = repository
        self.duration = duration
        self._attempts: dict[int, VerificationAttempt] = {}

    async def start(self, *, member: int, account: str) -> VerificationAttempt:
        """Create a single active verification attempt for a member."""
        self.expire()
        if member in self._attempts:
            raise VerificationStartError(VerificationStart.ALREADY_RUNNING)
        records = await self.repository.get(
            guild=self.guild, member=member, account=account
        )
        if not records:
            raise VerificationStartError(VerificationStart.NOT_OWNED)
        if records[0].account_id is not None:
            raise VerificationStartError(VerificationStart.ALREADY_VERIFIED)
        loop = asyncio.get_running_loop()
        attempt = VerificationAttempt(
            member=member,
            account=records[0].account_name,
            expires_at=datetime.now(UTC) + self.duration,
            future=loop.create_future(),
        )
        self._attempts[member] = attempt
        return attempt

    async def process_payload(self, payload: object) -> bool:
        """Apply a valid RR2 payload to matching active attempts."""
        if not isinstance(payload, dict):
            return True
        self.expire()
        if (
            payload.get("EventType") != "RedStarStarted"
            or payload.get("StarLevel") != 2
            or payload.get("DarkRedStar") is not False
        ):
            return True
        players = payload.get("Players")
        if not isinstance(players, list):
            return True
        indexed_players: dict[str, set[str]] = {}
        for player in players:
            if not isinstance(player, dict):
                continue
            player_id = player.get("PlayerID")
            player_name = player.get("PlayerName")
            if (
                isinstance(player_id, str)
                and player_id.strip()
                and isinstance(player_name, str)
                and normalize_hs_player_name(player_name)
            ):
                indexed_players.setdefault(
                    normalize_hs_player_name(player_name), set()
                ).add(player_id.strip())

        for member, attempt in tuple(self._attempts.items()):
            matching_ids = indexed_players.get(
                normalize_hs_player_name(attempt.account), set()
            )
            if len(matching_ids) != 1:
                continue
            player_id = next(iter(matching_ids))
            verified = await self.repository.verify(
                guild=self.guild,
                member=member,
                account=attempt.account,
                account_id=player_id,
            )
            self._finish(
                member,
                VerificationResult.VERIFIED
                if verified
                else VerificationResult.CONFLICT,
            )
        return True

    def cancel_all(self) -> None:
        """Cancel all attempts during guild service shutdown."""
        for member in tuple(self._attempts):
            self._finish(member, VerificationResult.CANCELLED)

    def expire(self) -> None:
        """Resolve attempts whose verification window has elapsed."""
        now = datetime.now(UTC)
        for member, attempt in tuple(self._attempts.items()):
            if attempt.expires_at <= now:
                self._finish(member, VerificationResult.EXPIRED)

    def _finish(self, member: int, result: VerificationResult) -> None:
        attempt = self._attempts.pop(member, None)
        if attempt is not None and not attempt.future.done():
            attempt.future.set_result(result)
