"""ORM persistence for QS phase schedules and Discord threads."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from hmwz.db.models import HsQsPhase
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

from ..models import Phase


class PhaseRepository(SessionRepository):
    """Store the configured phases belonging to a channel event."""

    table_name = "HsQsPhases"
    model_type = HsQsPhase

    @property
    def table(self) -> str:
        """Return the legacy schema definition for compatibility."""
        return """
            CREATE TABLE IF NOT EXISTS HsQsPhases (
                Guild INTEGER NOT NULL,
                Channel INTEGER NOT NULL,
                Phase INTEGER NOT NULL CHECK (Phase BETWEEN 1 AND 5),
                StartsAt INTEGER NOT NULL,
                Thread INTEGER,
                Message INTEGER,
                MembersMessage INTEGER,
                DurationHours INTEGER NOT NULL DEFAULT 2
                    CHECK (DurationHours BETWEEN 1 AND 3),
                GoalNotified INTEGER NOT NULL DEFAULT 0,
                StartNotified INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (Guild, Channel, Phase),
                FOREIGN KEY (Guild, Channel) REFERENCES HsQsEvents (Guild, Channel)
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
