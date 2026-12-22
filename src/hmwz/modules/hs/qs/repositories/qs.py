"""ORM persistence owned exclusively by the QS module."""

from __future__ import annotations

from sqlalchemy import delete, select, update
from sqlalchemy.exc import SQLAlchemyError

from hmwz.db.runtime import DatabaseBackend
from hmwz.db.models import HsQsBase, HsQsBoost, HsQsEvent, HsQsMember, HsQsPhase
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

from ..models import (
    BaseReport,
    BoostParticipant,
    Configuration,
    MemberSignup,
    Phase,
    PingSettings,
    validate_schedule,
)
from .bases import BaseReportRepository
from .boosts import BoostRepository
from .members import MemberRepository
from .phases import PhaseRepository


class QsRepository(SessionRepository):
    """Persist channel events, phases, signups, and destroyed-base reports."""

    table_name = "HsQsEvents"
    model_type = HsQsEvent

    def __init__(self, database: DatabaseBackend) -> None:
        super().__init__(database)
        self._phases = PhaseRepository(database)
        self._members = MemberRepository(database)
        self._bases = BaseReportRepository(database)
        self._boosts = BoostRepository(database)

    @property
    def table(self) -> str:
        """Return the legacy event schema for compatibility."""
        return """
            CREATE TABLE IF NOT EXISTS HsQsEvents (
                Guild INTEGER NOT NULL,
                Channel INTEGER NOT NULL,
                Role INTEGER NOT NULL,
                Date TEXT NOT NULL,
                Timezone TEXT NOT NULL,
                Message INTEGER,
                BasesMessage INTEGER,
                EruptionStart INTEGER NOT NULL DEFAULT 0,
                StartNotified INTEGER NOT NULL DEFAULT 0,
                EndNotified INTEGER NOT NULL DEFAULT 0,
                State TEXT NOT NULL DEFAULT 'active',
                PingStart INTEGER NOT NULL DEFAULT 1,
                PingEnd INTEGER NOT NULL DEFAULT 1,
                PingGoal INTEGER NOT NULL DEFAULT 1,
                PingPhaseStart INTEGER NOT NULL DEFAULT 1,
                PRIMARY KEY (Guild, Channel),
                FOREIGN KEY (Guild) REFERENCES Servers (Guild) ON DELETE CASCADE
            ) WITHOUT ROWID
            """

    async def ensure_schema(self) -> bool:
        """Create and migrate QS tables in dependency order."""
        for repository in (self, self._phases, self._members, self._bases, self._boosts):
            if not await self.database.execute(repository.table):
                return False
        await self._bases.migrate_schema()
        if not await self.ensure_columns(
            (
                ("EruptionStart", "INTEGER NOT NULL DEFAULT 0"),
                ("StartNotified", "INTEGER NOT NULL DEFAULT 0"),
                ("EndNotified", "INTEGER NOT NULL DEFAULT 0"),
                ("State", "TEXT NOT NULL DEFAULT 'active'"),
                ("PingStart", "INTEGER NOT NULL DEFAULT 1"),
                ("PingEnd", "INTEGER NOT NULL DEFAULT 1"),
                ("PingGoal", "INTEGER NOT NULL DEFAULT 1"),
                ("PingPhaseStart", "INTEGER NOT NULL DEFAULT 1"),
                ("HsWebhookActive", "INTEGER NOT NULL DEFAULT 0"),
                ("HsCorporationName", "TEXT"),
                ("MissionEnabled", "INTEGER NOT NULL DEFAULT 0"),
                ("MissionThread", "INTEGER"),
                ("IcePlanetBoostEnabled", "INTEGER NOT NULL DEFAULT 0"),
                ("IcePlanetBoostThread", "INTEGER"),
                ("IcePlanetBoostMessage", "INTEGER"),
            )
        ):
            return False
        if not await self._phases.ensure_columns(
            (
                ("DurationHours", "INTEGER NOT NULL DEFAULT 2"),
                ("GoalNotified", "INTEGER NOT NULL DEFAULT 0"),
                ("MembersMessage", "INTEGER"),
                ("StartNotified", "INTEGER NOT NULL DEFAULT 0"),
            )
        ):
            return False
        if not await self._members.ensure_columns((("GameAccount", "TEXT"),)):
            return False
        if not await self._members.migrate_schema():
            return False
        return await self.database.execute(
            """
            UPDATE HsQsEvents
            SET EruptionStart=(
                SELECT MIN(StartsAt) FROM HsQsPhases
                WHERE HsQsPhases.Guild=HsQsEvents.Guild
                  AND HsQsPhases.Channel=HsQsEvents.Channel
            )
            WHERE EruptionStart=0
              AND EXISTS (
                  SELECT 1 FROM HsQsPhases
                  WHERE HsQsPhases.Guild=HsQsEvents.Guild
                    AND HsQsPhases.Channel=HsQsEvents.Channel
              )
            """
        )

    async def configure(
        self,
        guild_id: int,
        channel_id: int,
        role_id: int,
        date: str,
        timezone: str,
        starts: tuple[int, ...],
        *,
        eruption_start: int | None = None,
        durations: tuple[int, ...] | None = None,
        reset: bool = False,
        ping_settings: PingSettings | None = None,
        hs_webhook_active: bool | None = None,
        hs_corporation_name: str | None = None,
        mission_enabled: bool | None = None,
        ice_planet_boost_enabled: bool | None = None,
    ) -> None:
        """Create or update an event atomically."""
        durations = durations if durations is not None else (2,) * len(starts)
        eruption_start = (
            eruption_start if eruption_start is not None else min(starts, default=0)
        )
        validate_schedule(eruption_start, starts, durations)
        async with transaction(self.session_factory) as session:
            event = await session.get(HsQsEvent, (guild_id, channel_id))
            schedule_changed = event is None or event.eruption_start != eruption_start
            if event is None:
                event = HsQsEvent(
                    guild=guild_id,
                    channel=channel_id,
                    role=role_id,
                    date=date,
                    timezone=timezone,
                    eruption_start=eruption_start,
                )
                session.add(event)
            else:
                event.role = role_id
                event.date = date
                event.timezone = timezone
                if schedule_changed:
                    event.start_notified = 0
                    event.end_notified = 0
                event.eruption_start = eruption_start
            if ping_settings is not None:
                event.ping_start = int(ping_settings.start)
                event.ping_end = int(ping_settings.end)
                event.ping_goal = int(ping_settings.goal)
                event.ping_phase_start = int(ping_settings.phase_start)
            if hs_webhook_active is not None:
                event.hs_webhook_active = int(hs_webhook_active)
            if hs_corporation_name is not None:
                event.hs_corporation_name = hs_corporation_name.strip() or None
            if mission_enabled is not None:
                event.mission_enabled = int(mission_enabled)
            if ice_planet_boost_enabled is not None:
                event.ice_planet_boost_enabled = int(ice_planet_boost_enabled)
            if reset:
                await session.execute(
                    delete(HsQsMember).where(
                        HsQsMember.guild == guild_id,
                        HsQsMember.channel == channel_id,
                    )
                )
                await session.execute(
                    delete(HsQsBase).where(
                        HsQsBase.guild == guild_id,
                        HsQsBase.channel == channel_id,
                    )
                )
                await session.execute(
                    delete(HsQsBoost).where(
                        HsQsBoost.guild == guild_id,
                        HsQsBoost.channel == channel_id,
                    )
                )
                event.message = None
                event.bases_message = None
                event.ice_planet_boost_message = None
                event.start_notified = 0
                event.end_notified = 0
                event.state = "active"
                await session.execute(
                    update(HsQsPhase)
                    .where(
                        HsQsPhase.guild == guild_id,
                        HsQsPhase.channel == channel_id,
                    )
                    .values(
                        message=None,
                        members_message=None,
                        goal_notified=0,
                        start_notified=0,
                    )
                )
            await session.execute(
                delete(HsQsPhase).where(
                    HsQsPhase.guild == guild_id,
                    HsQsPhase.channel == channel_id,
                    HsQsPhase.phase > len(starts),
                )
            )
            for phase_index, (start, duration) in enumerate(
                zip(starts, durations, strict=True), 1
            ):
                phase = await session.get(
                    HsQsPhase, (guild_id, channel_id, phase_index)
                )
                if phase is None:
                    session.add(
                        HsQsPhase(
                            guild=guild_id,
                            channel=channel_id,
                            phase=phase_index,
                            starts_at=start,
                            duration_hours=duration,
                        )
                    )
                else:
                    if phase.starts_at != start:
                        phase.start_notified = 0
                    phase.starts_at = start
                    phase.duration_hours = duration

    @staticmethod
    def _configuration(row: HsQsEvent) -> Configuration:
        return Configuration(
            row.channel,
            row.role,
            row.date,
            row.message,
            row.bases_message,
            row.eruption_start,
            bool(row.start_notified),
            bool(row.end_notified),
            row.state,
            PingSettings(
                start=bool(row.ping_start),
                end=bool(row.ping_end),
                goal=bool(row.ping_goal),
                phase_start=bool(row.ping_phase_start),
            ),
            bool(row.hs_webhook_active),
            row.hs_corporation_name,
            bool(row.mission_enabled),
            row.mission_thread,
            bool(row.ice_planet_boost_enabled),
            row.ice_planet_boost_thread,
            row.ice_planet_boost_message,
        )

    async def get(self, guild_id: int, channel_id: int) -> Configuration | None:
        """Return one event configuration."""
        async with self.session_factory() as session:
            row = await session.get(HsQsEvent, (guild_id, channel_id))
        return self._configuration(row) if row is not None else None

    async def all(self, guild_id: int) -> tuple[Configuration, ...]:
        """Return this guild's channel configurations."""
        async with self.session_factory() as session:
            rows = (
                await session.scalars(
                    select(HsQsEvent)
                    .where(HsQsEvent.guild == guild_id)
                    .order_by(HsQsEvent.channel)
                )
            ).all()
        return tuple(self._configuration(row) for row in rows)

    async def phases(self, guild_id: int, channel_id: int) -> tuple[Phase, ...]:
        """Return all configured phases."""
        return await self._phases.get(guild_id, channel_id)

    async def save_thread(
        self,
        guild_id: int,
        channel_id: int,
        phase_index: int,
        thread_id: int,
        message_id: int | None,
    ) -> bool:
        """Persist a phase thread."""
        return await self._phases.save_thread(
            guild_id, channel_id, phase_index, thread_id, message_id
        )

    async def members(
        self, guild_id: int, channel_id: int, phase_index: int
    ) -> tuple[int, ...]:
        """Return a phase's signed-up members."""
        return await self._members.get(guild_id, channel_id, phase_index)

    async def member_signups(
        self,
        guild_id: int,
        channel_id: int,
        phase_index: int,
        *,
        now: int | None = None,
    ) -> tuple[MemberSignup, ...]:
        """Return rich signup state for a phase."""
        return await self._members.get_signups(
            guild_id, channel_id, phase_index, now=now
        )

    async def signup_phases(
        self,
        guild_id: int,
        channel_id: int,
        member_id: int,
        game_account: str | None,
    ) -> tuple[int, ...]:
        """Return phases containing an account identity."""
        return await self._members.phases_for_signup(
            guild_id, channel_id, member_id, game_account
        )

    async def save_members_message(
        self,
        guild_id: int,
        channel_id: int,
        phase_index: int,
        message_id: int | None,
    ) -> bool:
        """Save a phase's participant overview identifier."""
        return await self._phases.save_members_message(
            guild_id, channel_id, phase_index, message_id
        )

    async def clear_thread(
        self, guild_id: int, channel_id: int, phase_index: int
    ) -> bool:
        """Clear a deleted Discord thread and phase message."""
        return await self._phases.clear_thread(guild_id, channel_id, phase_index)

    async def save_overview_message(
        self, guild_id: int, channel_id: int, message_id: int | None
    ) -> bool:
        """Save the event overview message identifier."""
        try:
            async with transaction(self.session_factory) as session:
                event = await session.get(HsQsEvent, (guild_id, channel_id))
                if event is None:
                    return False
                event.message = message_id
            return True
        except SQLAlchemyError:
            return False

    async def save_bases_message(
        self, guild_id: int, channel_id: int, message_id: int | None
    ) -> bool:
        """Save or clear the event's base-list message identifier."""
        try:
            async with transaction(self.session_factory) as session:
                event = await session.get(HsQsEvent, (guild_id, channel_id))
                if event is None:
                    return False
                event.bases_message = message_id
            return True
        except SQLAlchemyError:
            return False

    async def save_auxiliary_thread(
        self,
        guild_id: int,
        channel_id: int,
        kind: str,
        thread_id: int | None,
    ) -> bool:
        """Save or clear one optional event thread identifier."""
        if kind not in ("mission", "ice_planet_boost"):
            raise ValueError("Unknown Qs auxiliary thread.")
        try:
            async with transaction(self.session_factory) as session:
                event = await session.get(HsQsEvent, (guild_id, channel_id))
                if event is None:
                    return False
                if kind == "mission":
                    event.mission_thread = thread_id
                else:
                    event.ice_planet_boost_thread = thread_id
                    if thread_id is None:
                        event.ice_planet_boost_message = None
            return True
        except SQLAlchemyError:
            return False

    async def save_ice_planet_boost_message(
        self, guild_id: int, channel_id: int, message_id: int | None
    ) -> bool:
        """Save or clear the ice-planet boost overview message."""
        try:
            async with transaction(self.session_factory) as session:
                event = await session.get(HsQsEvent, (guild_id, channel_id))
                if event is None:
                    return False
                event.ice_planet_boost_message = message_id
            return True
        except SQLAlchemyError:
            return False

    async def add_boost(
        self,
        guild_id: int,
        channel_id: int,
        event_key: str,
        player_name: str,
        created_at: int,
    ) -> bool:
        """Persist a newly observed boost event."""
        return await self._boosts.add(
            guild_id, channel_id, event_key, player_name, created_at
        )

    async def boost_participants(
        self, guild_id: int, channel_id: int
    ) -> tuple[BoostParticipant, ...]:
        """Return all players and their event counts."""
        return await self._boosts.participants(guild_id, channel_id)

    async def boost_total(self, guild_id: int, channel_id: int) -> int:
        """Return the total persisted boost count."""
        return await self._boosts.total(guild_id, channel_id)

    async def toggle(
        self,
        guild_id: int,
        channel_id: int,
        phase_index: int,
        member_id: int,
        game_account: str | None = None,
        *,
        created_at: int | None = None,
    ) -> bool:
        """Toggle one phase signup."""
        return await self._members.toggle(
            guild_id,
            channel_id,
            phase_index,
            member_id,
            game_account,
            created_at=created_at,
        )

    async def join(
        self,
        guild_id: int,
        channel_id: int,
        phase_index: int,
        member_id: int,
        game_account: str | None,
        *,
        created_at: int | None = None,
    ) -> bool:
        """Ensure one signup exists."""
        return await self._members.join(
            guild_id,
            channel_id,
            phase_index,
            member_id,
            game_account,
            created_at=created_at,
        )

    async def remove_signup(
        self,
        guild_id: int,
        channel_id: int,
        phase_index: int,
        member_id: int,
        game_account: str | None,
    ) -> bool:
        """Remove one signup."""
        return await self._members.remove_signup(
            guild_id, channel_id, phase_index, member_id, game_account
        )

    async def reports(self, guild_id: int, channel_id: int) -> tuple[BaseReport, ...]:
        """Return destroyed-base reports."""
        return await self._bases.get(guild_id, channel_id)

    async def withdraw_report(
        self,
        guild_id: int,
        channel_id: int,
        phase_index: int,
        member_id: int,
        game_account: str | None,
    ) -> bool:
        """Withdraw one account report."""
        return await self._bases.withdraw(
            guild_id, channel_id, phase_index, member_id, game_account
        )

    async def report(
        self,
        guild_id: int,
        channel_id: int,
        phase_index: int,
        member_id: int,
        game_account: str | None,
        display_name: str,
        created_at: int,
        report_key: str | None = None,
    ) -> None:
        """Insert one unique destroyed-base report."""
        await self._bases.add(
            guild_id,
            channel_id,
            phase_index,
            member_id,
            game_account,
            display_name,
            created_at,
            report_key,
        )

    async def remove(self, guild_id: int, channel_id: int | None = None) -> bool:
        """Remove event data and dependencies."""
        try:
            async with transaction(self.session_factory) as session:
                statement = delete(HsQsEvent).where(HsQsEvent.guild == guild_id)
                if channel_id is not None:
                    statement = statement.where(HsQsEvent.channel == channel_id)
                await session.execute(statement)
            return True
        except SQLAlchemyError:
            return False

    async def remove_member(
        self, guild_id: int, member_id: int, channel_id: int | None = None
    ) -> bool:
        """Remove signups but retain historical reports."""
        return await self._members.remove(guild_id, member_id, channel_id)

    async def set_state(self, guild_id: int, channel_id: int, state: str) -> bool:
        """Persist maintenance state."""
        if state not in ("active", "resetting", "removing"):
            raise ValueError("Unknown Qs maintenance state.")
        try:
            async with transaction(self.session_factory) as session:
                event = await session.get(HsQsEvent, (guild_id, channel_id))
                if event is None:
                    return False
                event.state = state
            return True
        except SQLAlchemyError:
            return False

    async def notified(
        self,
        guild_id: int,
        channel_id: int,
        event: str,
        phase_index: int | None = None,
    ) -> bool:
        """Persist notification delivery."""
        try:
            async with transaction(self.session_factory) as session:
                if event in ("goal", "phase_start") and phase_index is not None:
                    phase = await session.get(
                        HsQsPhase, (guild_id, channel_id, phase_index)
                    )
                    if phase is None:
                        return False
                    if event == "goal":
                        phase.goal_notified = 1
                    else:
                        phase.start_notified = 1
                elif event in ("start", "end"):
                    row = await session.get(HsQsEvent, (guild_id, channel_id))
                    if row is None:
                        return False
                    if event == "start":
                        row.start_notified = 1
                    else:
                        row.end_notified = 1
                else:
                    raise ValueError("Unknown Qs notification.")
            return True
        except SQLAlchemyError:
            return False
