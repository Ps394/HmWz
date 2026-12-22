"""QS processor for H&S destroyed-base webhook snapshots."""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime
from typing import TYPE_CHECKING

from hmwz.client.snapshots import SnapshotDocument, SnapshotProcessor
from hmwz.modules.hs.player_matching import (
    normalize_hs_player_name,
    resolve_hs_player,
)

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
        player_id_value = player.get("PlayerID")
        player_id = (
            player_id_value.strip()
            if isinstance(player_id_value, str) and player_id_value.strip()
            else None
        )
        player_key = normalize_hs_player_name(player_name)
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

            mapping = await resolve_hs_player(
                guild=self.module.guild,
                game_accounts=self.module.game_accounts,
                player_name=player_name,
                player_id=player_id,
            )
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
                    result = await self.module.bases.record_base(
                        configuration.channel_id,
                        phase_index,
                        mapping.member_id,
                        mapping.game_account,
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


class HsWebhookArtifactBoostedProcessor(SnapshotProcessor):
    """Apply one QuantumStarArtifactBoosted event to optional QS overviews."""

    def __init__(self, module: QsModule) -> None:
        self.module = module

    async def process(self, document: SnapshotDocument) -> bool:
        payload = document.payload
        if payload.get("EventType") != "QuantumStarArtifactBoosted":
            return False
        timestamp = HsWebhookBaseDestroyedProcessor._timestamp(
            payload.get("Timestamp")
        )
        if timestamp is None:
            _logger.warning("HS boost snapshot has no valid Timestamp.")
            return False
        corporation = self._mapping_string(payload.get("Corporation"), "CorporationName")
        player_name = self._mapping_string(payload.get("Player"), "PlayerName")
        player_id = self._mapping_string(payload.get("Player"), "PlayerID")
        if corporation is None or player_name is None:
            _logger.warning(
                "HS boost snapshot has no valid CorporationName or PlayerName."
            )
            return False
        mapping = await resolve_hs_player(
            guild=self.module.guild,
            game_accounts=self.module.game_accounts,
            player_name=player_name,
            player_id=player_id,
        )
        resolved_name = mapping.display_name if mapping is not None else player_name
        event_key = self._event_key(document)
        processed = False
        for configuration in await self.module.qs.all(self.module.guild.id):
            if (
                not configuration.ice_planet_boost_enabled
                or not configuration.hs_webhook_active
                or configuration.hs_corporation_name is None
                or configuration.hs_corporation_name.strip().casefold()
                != corporation.casefold()
                or not (
                    configuration.eruption_start
                    <= timestamp
                    < configuration.eruption_end
                )
            ):
                continue
            inserted = await self.module.qs.add_boost(
                self.module.guild.id,
                configuration.channel_id,
                event_key,
                resolved_name,
                timestamp,
            )
            processed = True
            if inserted:
                async with self.module.publisher.lock(configuration.channel_id):
                    if not await self.module.publisher.refresh(
                        configuration.channel_id,
                        signup_phases=set(),
                        base_phases=set(),
                        ice_boost=True,
                    ):
                        _logger.warning(
                            "HS boost event was saved but its QS overview could "
                            "not be refreshed for channel %s.",
                            configuration.channel_id,
                        )
        return processed

    @staticmethod
    def _mapping_string(value: object, key: str) -> str | None:
        if not isinstance(value, dict):
            return None
        result = value.get(key)
        if not isinstance(result, str) or not result.strip():
            return None
        return result.strip()

    @staticmethod
    def _event_key(document: SnapshotDocument) -> str:
        if document.sha256:
            return document.sha256
        encoded = json.dumps(
            document.payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
        return hashlib.sha256(encoded).hexdigest()
