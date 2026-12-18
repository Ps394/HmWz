"""QS processor for H&S destroyed-base webhook snapshots."""

from __future__ import annotations

import logging
import unicodedata
from datetime import datetime
from typing import TYPE_CHECKING

import discord
from sqlalchemy import select

from hmwz.modules.snapshots import SnapshotDocument, SnapshotProcessor
from hmwz.db.models import MemberGameAccount

from .phases.bases.service import (
    BaseLimitReached,
    QsEventUnavailable,
    QsPhaseNotStarted,
    QsPhaseUnavailable,
)
from .repositories.bases import DuplicateBaseReport

if TYPE_CHECKING:
    from .module import QsModule

_logger = logging.getLogger(__name__)


class HsWebhookBaseDestroyedProcessor(SnapshotProcessor):
    """Apply one QuantumStarBaseDestroyed payload to matching QS events."""

    def __init__(self, module: QsModule) -> None:
        self.module = module

    async def process(self, document: SnapshotDocument) -> bool:
        payload = document.payload
        if payload.get("EventType") != "QuantumStarBaseDestroyed":
            return False

        timestamp = self._timestamp(payload.get("Timestamp"))
        if timestamp is None:
            _logger.warning("HS base snapshot has no valid Timestamp.")
            return False

        corporation = payload.get("Corporation")
        if not isinstance(corporation, dict):
            _logger.warning("HS base snapshot has no valid Corporation.")
            return False
        corporation_name = corporation.get("CorporationName")
        if not isinstance(corporation_name, str) or not corporation_name.strip():
            _logger.warning("HS base snapshot has no valid CorporationName.")
            return False

        player = payload.get("Player")
        if not isinstance(player, dict):
            _logger.warning("HS base snapshot has no valid Player.")
            return False
        player_name = player.get("PlayerName")
        if not isinstance(player_name, str) or not player_name.strip():
            _logger.warning("HS base snapshot has no valid PlayerName.")
            return False
        player_name = player_name.strip()
        player_key = self._normalize_player_name(player_name)
        if not player_key:
            _logger.warning("HS base snapshot has no matchable PlayerName.")
            return False

        processed = False
        configurations = await self.module.qs.all(self.module.guild.id)
        for configuration in configurations:
            if not configuration.hs_webhook_active:
                continue
            configured_name = configuration.hs_corporation_name
            if (
                configured_name is None
                or configured_name.strip().casefold()
                != corporation_name.strip().casefold()
            ):
                continue

            phases = await self.module.qs.phases(
                self.module.guild.id, configuration.channel_id
            )
            phase_index = self._phase_index(phases, timestamp)
            if phase_index is None:
                continue

            mapping = await self._resolve_player(player_name=player_name)
            try:
                if mapping is None:
                    result = await self.module.bases.record_external_base(
                        configuration.channel_id,
                        phase_index,
                        player_key=player_key,
                        player_name=player_name,
                        created_at=timestamp,
                    )
                else:
                    member_id, game_account = mapping
                    result = await self.module.bases.record_base(
                        configuration.channel_id,
                        phase_index,
                        member_id,
                        game_account,
                        player_name,
                        created_at=timestamp,
                    )
                del result
                processed = True
                _logger.info(
                    "HS base snapshot processed for guild %s, QS channel %s, "
                    "phase %s, player %r.",
                    self.module.guild.id,
                    configuration.channel_id,
                    phase_index,
                    player_name,
                )
            except DuplicateBaseReport:
                processed = True
                _logger.info(
                    "HS base snapshot was already processed for guild %s, "
                    "QS channel %s, phase %s, player %r; duplicate ignored.",
                    self.module.guild.id,
                    configuration.channel_id,
                    phase_index,
                    player_name,
                )
            except (
                BaseLimitReached,
                QsEventUnavailable,
                QsPhaseUnavailable,
                QsPhaseNotStarted,
            ) as error:
                _logger.warning(
                    "HS base snapshot failed for QS channel %s, phase %s, "
                    "player %r: %s",
                    configuration.channel_id,
                    phase_index,
                    player_name,
                    error,
                )
        return processed

    async def _resolve_player(
        self,
        *,
        player_name: str,
    ) -> tuple[int, str | None] | None:
        exact_name = player_name.strip().casefold()
        normalized_name = self._normalize_player_name(player_name)
        async with self.module.game_accounts.session_factory() as session:
            records = (
                await session.scalars(
                    select(MemberGameAccount).where(
                        MemberGameAccount.guild == self.module.guild.id
                    )
                )
            ).all()
        candidates: set[tuple[int, str | None]] = set()
        for record in records:
            account = record.account.strip()
            if account.casefold() == exact_name:
                candidates.add((record.member, record.account))
        if len(candidates) == 1:
            return candidates.pop()
        if not candidates:
            for record in records:
                if self._normalize_player_name(record.account) == normalized_name:
                    candidates.add((record.member, record.account))
            if len(candidates) == 1:
                return candidates.pop()

        members = getattr(self.module.guild, "members", None)
        if not isinstance(members, (list, tuple, set)):
            members = tuple()
        for member in members:
            if not isinstance(member, discord.Member):
                continue
            display_name = getattr(member, "display_name", "")
            if isinstance(display_name, str) and (
                display_name.strip().casefold() == exact_name
                or self._normalize_player_name(display_name) == normalized_name
            ):
                candidates.add((member.id, None))
        if len(candidates) == 1:
            return candidates.pop()
        if len(candidates) > 1:
            _logger.warning(
                "HS base snapshot player %r matched multiple Discord identities.",
                player_name,
            )
        return None

    @staticmethod
    def _normalize_player_name(value: str) -> str:
        normalized = unicodedata.normalize("NFKC", value).casefold()
        return "".join(
            character
            for character in normalized
            if unicodedata.category(character)[0] in {"L", "N"}
        )

    @staticmethod
    def _timestamp(value: object) -> int | None:
        if not isinstance(value, str):
            return None
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                return None
            return int(parsed.timestamp())
        except ValueError:
            return None

    @staticmethod
    def _phase_index(phases: tuple[object, ...], timestamp: int) -> int | None:
        for phase in phases:
            starts_at = getattr(phase, "starts_at", None)
            duration = getattr(phase, "duration_hours", None)
            index = getattr(phase, "index", None)
            if (
                isinstance(starts_at, int)
                and isinstance(duration, int)
                and isinstance(index, int)
                and starts_at <= timestamp < starts_at + duration * 3600
            ):
                return index
        return None
