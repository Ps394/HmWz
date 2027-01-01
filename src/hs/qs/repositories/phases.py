"""ORM persistence for QS phase schedules and Discord threads."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from ..models.persistence import HsQsPhase
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

from ..models import Phase


class PhaseRepository(SessionRepository):
    """Store the configured phases belonging to a channel event."""

    table_name = "hs_qs_phases"
    model_type = HsQsPhase

    @property
    def table(self) -> str:
        """Return the legacy schema definition for compatibility."""
        return """
            CREATE TABLE IF NOT EXISTS hs_qs_phases (
                guild INTEGER NOT NULL,
                channel INTEGER NOT NULL,
                phase INTEGER NOT NULL CHECK (phase BETWEEN 1 AND 5),
                starts_at INTEGER NOT NULL,
                thread INTEGER,
                message INTEGER,
                members_message INTEGER,
                duration_hours INTEGER NOT NULL DEFAULT 2
                    CHECK (duration_hours BETWEEN 1 AND 3),
                goal_notified INTEGER NOT NULL DEFAULT 0,
                start_notified INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (guild, channel, phase),
                FOREIGN KEY (guild, channel) REFERENCES hs_qs_events (guild, channel)
                    ON DELETE CASCADE
            ) WITHOUT ROWID
            """

    async def get(self, guild_id: int, channel_id: int) -> tuple[Phase, ...]:
        """Return all configured phases in display order."""
        async with self.session_factory() as session:
            rows = (
                await session.scalars(
                    select(HsQsPhase)
                    .where(
                        HsQsPhase.guild == guild_id,
                        HsQsPhase.channel == channel_id,
                    )
                    .order_by(HsQsPhase.phase)
                )
            ).all()
        return tuple(
            Phase(
                row.phase,
                row.starts_at,
                row.thread,
                row.message,
                row.duration_hours,
                bool(row.goal_notified),
                row.members_message,
                bool(row.start_notified),
            )
            for row in rows
        )

    async def save_thread(
        self,
        guild_id: int,
        channel_id: int,
        phase_index: int,
        thread_id: int,
        message_id: int | None,
    ) -> bool:
        """Persist a thread immediately, even before its message is sent."""
        try:
            async with transaction(self.session_factory) as session:
                row = await session.get(HsQsPhase, (guild_id, channel_id, phase_index))
                if row is None:
                    return False
                if row.thread != thread_id:
                    row.members_message = None
                row.thread = thread_id
                row.message = message_id
            return True
        except SQLAlchemyError:
            return False

    async def save_members_message(
        self,
        guild_id: int,
        channel_id: int,
        phase_index: int,
        message_id: int | None,
    ) -> bool:
        """Persist the separate participant overview for a phase."""
        try:
            async with transaction(self.session_factory) as session:
                row = await session.get(HsQsPhase, (guild_id, channel_id, phase_index))
                if row is None:
                    return False
                row.members_message = message_id
            return True
        except SQLAlchemyError:
            return False

    async def clear_thread(
        self, guild_id: int, channel_id: int, phase_index: int
    ) -> bool:
        """Clear a deleted Discord thread and its phase message."""
        try:
            async with transaction(self.session_factory) as session:
                phase = await session.get(
                    HsQsPhase, (guild_id, channel_id, phase_index)
                )
                if phase is None:
                    return False
                phase.thread = None
                phase.message = None
            return True
        except SQLAlchemyError:
            return False
