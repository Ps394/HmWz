"""QS processor for H&S destroyed-base webhook snapshots."""

from __future__ import annotations

import logging
from datetime import datetime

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

_logger = logging.getLogger(__name__)


class HsWebhookBaseDestroyedProcessor(SnapshotProcessor):
    """Apply one QuantumStarBaseDestroyed payload to matching QS events."""

    def __init__(self, module: object) -> None:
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
        player_id = player.get("PlayerID")
        if not isinstance(player_name, str) or not player_name.strip():
            player_name = str(player_id or "Unbekannter Spieler")
        else:
            player_name = player_name.strip()
        player_id_text = str(player_id).strip() if player_id is not None else ""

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

            mapping = await self._resolve_player(
                player_name=player_name,
                player_id=player_id_text,
            )
            try:
                if mapping is None:
                    result = await self.module.bases.record_external_base(
                        configuration.channel_id,
                        phase_index,
                        player_id=player_id_text or player_name,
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
        player_id: str,
    ) -> tuple[int, str | None] | None:
        del player_id
        async with self.module.game_accounts.session_factory() as session:
            records = (
                await session.scalars(
                    select(MemberGameAccount).where(
                        MemberGameAccount.guild == self.module.guild.id
                    )
                )
            ).all()
        for record in records:
            if record.account.strip().casefold() == player_name.casefold():
                return record.member, record.account

        members = getattr(self.module.guild, "members", None)
        if not isinstance(members, (list, tuple, set)):
            members = tuple()
        for member in members:
            if not isinstance(member, discord.Member):
                continue
            names = (
                getattr(member, "display_name", ""),
                getattr(member, "name", ""),
                getattr(member, "global_name", ""),
            )
            if any(
                isinstance(name, str)
                and name.strip().casefold() == player_name.casefold()
                for name in names
            ):
                return member.id, None
        return None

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
