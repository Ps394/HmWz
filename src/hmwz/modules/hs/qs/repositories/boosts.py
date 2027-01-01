"""Persistence for deduplicated QS ice-planet boost events."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..models.persistence import HsQsBoost
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

from hmwz.modules.hs.player_matching import normalize_hs_player_name

from ..models import BoostParticipant


class BoostRepository(SessionRepository):
    """Store one row per inbound boost snapshot event."""

    table_name = "hs_qs_boosts"
    model_type = HsQsBoost

    @property
    def table(self) -> str:
        """Return the legacy-compatible boost event schema."""
        return """
            CREATE TABLE IF NOT EXISTS hs_qs_boosts (
                guild INTEGER NOT NULL,
                channel INTEGER NOT NULL,
                event_key TEXT NOT NULL,
                account_name TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                PRIMARY KEY (guild, channel, event_key),
                FOREIGN KEY (guild, channel)
                    REFERENCES hs_qs_events (guild, channel) ON DELETE CASCADE
            ) WITHOUT ROWID
            """

    async def add(
        self,
        guild_id: int,
        channel_id: int,
        event_key: str,
        player_name: str,
        created_at: int,
    ) -> bool:
        """Persist one event and report whether it was newly inserted."""
        try:
            async with transaction(self.session_factory) as session:
                key = (guild_id, channel_id, event_key)
                if await session.get(HsQsBoost, key) is not None:
                    return False
                session.add(
                    HsQsBoost(
                        guild=guild_id,
                        channel=channel_id,
                        event_key=event_key,
                        account_name=player_name,
                        created_at=created_at,
                    )
                )
        except IntegrityError:
            return False
        return True

    async def participants(
        self, guild_id: int, channel_id: int
    ) -> tuple[BoostParticipant, ...]:
        """Return players and boost counts ordered by count and name."""
        async with self.session_factory() as session:
            rows = (
                await session.scalars(
                    select(HsQsBoost)
                    .where(
                        HsQsBoost.guild == guild_id,
                        HsQsBoost.channel == channel_id,
                    )
                    .order_by(HsQsBoost.created_at.desc())
                )
            ).all()
        grouped: dict[str, list[HsQsBoost]] = {}
        for row in rows:
            key = normalize_hs_player_name(row.account_name)
            grouped.setdefault(key, []).append(row)
        participants = [
            BoostParticipant(events[0].account_name, len(events))
            for events in grouped.values()
        ]
        participants.sort(key=lambda item: (-item.boosts, item.player_name.casefold()))
        return tuple(participants)

    async def total(self, guild_id: int, channel_id: int) -> int:
        """Return the number of persisted boost events."""
        async with self.session_factory() as session:
            value = await session.scalar(
                select(func.count(HsQsBoost.event_key)).where(
                    HsQsBoost.guild == guild_id,
                    HsQsBoost.channel == channel_id,
                )
            )
        return int(value or 0)
