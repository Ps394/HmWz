"""ORM persistence for QS phase signups."""

from __future__ import annotations

import asyncio
import time

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError

from hmwz.modules.hs.account.models import MemberGameAccount
from ..models.persistence import (
    HsQsBase,
    HsQsMember,
    HsQsPhase,
)
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

from ..models import MemberSignup


class MemberRepository(SessionRepository):
    """Store phase participation independently from destroyed-base history."""

    table_name = "hs_qs_members"
    model_type = HsQsMember

    def __init__(self, source: object) -> None:
        super().__init__(source)
        self._write_lock = asyncio.Lock()

    @property
    def table(self) -> str:
        """Return the legacy schema definition for compatibility."""
        return """
            CREATE TABLE IF NOT EXISTS hs_qs_members (
                guild INTEGER NOT NULL,
                channel INTEGER NOT NULL,
                phase INTEGER NOT NULL,
                member INTEGER NOT NULL,
                account_name TEXT NOT NULL DEFAULT '' COLLATE NOCASE,
                created_at INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (guild, channel, phase, member, account_name),
                FOREIGN KEY (guild, channel, phase)
                    REFERENCES hs_qs_phases (guild, channel, phase) ON DELETE CASCADE
            ) WITHOUT ROWID
            """


    async def get(
        self, guild_id: int, channel_id: int, phase_index: int
    ) -> tuple[int, ...]:
        """Return a phase's signed-up Discord members."""
        async with self.session_factory() as session:
            rows = (
                await session.scalars(
                    select(HsQsMember.member)
                    .where(
                        HsQsMember.guild == guild_id,
                        HsQsMember.channel == channel_id,
                        HsQsMember.phase == phase_index,
                    )
                    .order_by(HsQsMember.member, HsQsMember.account_name)
                )
            ).all()
        return tuple(rows)

    async def get_signups(
        self,
        guild_id: int,
        channel_id: int,
        phase_index: int,
        *,
        now: int | None = None,
    ) -> tuple[MemberSignup, ...]:
        """Return signups ordered by previous report and active account priority."""
        current_time = int(time.time()) if now is None else now
        async with self.session_factory() as session:
            current = (
                await session.scalars(
                    select(HsQsMember).where(
                        HsQsMember.guild == guild_id,
                        HsQsMember.channel == channel_id,
                        HsQsMember.phase == phase_index,
                    )
                )
            ).all()
            reports = (
                await session.scalars(
                    select(HsQsBase).where(
                        HsQsBase.guild == guild_id,
                        HsQsBase.channel == channel_id,
                    )
                )
            ).all()
            all_signups = (
                await session.scalars(
                    select(HsQsMember)
                    .join(
                        HsQsPhase,
                        (
                            (HsQsMember.guild == HsQsPhase.guild)
                            & (HsQsMember.channel == HsQsPhase.channel)
                            & (HsQsMember.phase == HsQsPhase.phase)
                        ),
                    )
                    .where(
                        HsQsMember.guild == guild_id,
                        HsQsMember.channel == channel_id,
                    )
                )
            ).all()
            phases = {
                phase.phase: phase
                for phase in (
                    await session.scalars(
                        select(HsQsPhase).where(
                            HsQsPhase.guild == guild_id,
                            HsQsPhase.channel == channel_id,
                        )
                    )
                ).all()
            }
            game_accounts = (
                await session.scalars(
                    select(MemberGameAccount).where(MemberGameAccount.guild == guild_id)
                )
            ).all()
            main_accounts = {
                (row.member, row.account_name.casefold())
                for row in game_accounts
                if row.is_main
            }

            def canonical_signup_key(member_id: int, account: str | None) -> str:
                if account:
                    if (member_id, account.casefold()) in main_accounts:
                        return f"member:{member_id}".casefold()
                    return f"account:{account}".casefold()
                return f"member:{member_id}".casefold()

            def canonical_report_key(report: HsQsBase) -> str:
                if report.member != 0 and report.account_name:
                    if (report.member, report.account_name.casefold()) in main_accounts:
                        return f"member:{report.member}".casefold()
                if report.report_key:
                    return report.report_key.casefold()
                if report.account_name:
                    return f"account:{report.account_name}".casefold()
                return f"member:{report.member}".casefold()

        sorted_rows: list[tuple[int, int, str, int, str]] = []
        for signup in current:
            key = canonical_signup_key(signup.member, signup.account_name)
            matching_reports = [
                report for report in reports if canonical_report_key(report) == key
            ]
            priority = (
                999
                if any(report.phase < signup.phase for report in matching_reports)
                else sum(
                    1
                    for other in all_signups
                    if (
                        canonical_signup_key(signup.member, signup.account_name)
                        == canonical_signup_key(other.member, other.account_name)
                    )
                    and (
                        other.phase == signup.phase
                        or phases[other.phase].starts_at
                        + phases[other.phase].duration_hours * 3600
                        > current_time
                    )
                )
            )
            sorted_rows.append(
                (
                    priority,
                    signup.created_at,
                    signup.account_name,
                    signup.member,
                    str(any(report.phase <= signup.phase for report in matching_reports)),
                )
            )
        sorted_rows.sort(
            key=lambda item: (item[0], item[1], item[3], item[2].casefold())
        )
        return tuple(
            MemberSignup(member, account or None, destroyed == "True")
            for _, _, account, member, destroyed in sorted_rows
        )

    async def phases_for_signup(
        self,
        guild_id: int,
        channel_id: int,
        member_id: int,
        game_account: str | None,
    ) -> tuple[int, ...]:
        """Return every phase containing the same account identity."""
        account_key = game_account or ""
        async with self.session_factory() as session:
            statement = select(HsQsMember.phase).where(
                HsQsMember.guild == guild_id,
                HsQsMember.channel == channel_id,
            )
            statement = (
                statement.where(HsQsMember.account_name == account_key)
                if account_key
                else statement.where(
                    HsQsMember.account_name == "",
                    HsQsMember.member == member_id,
                )
            )
            values = (await session.scalars(statement.order_by(HsQsMember.phase))).all()
        return tuple(values)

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
        """Atomically toggle one account signup."""
        account_key = game_account or ""
        key = (guild_id, channel_id, phase_index, member_id, account_key)
        async with self._write_lock:
            async with transaction(self.session_factory) as session:
                existing = await session.get(HsQsMember, key)
                if existing is not None:
                    await session.delete(existing)
                    return False
                session.add(
                    HsQsMember(
                        guild=guild_id,
                        channel=channel_id,
                        phase=phase_index,
                        member=member_id,
                        account_name=account_key,
                        created_at=(
                            time.time_ns() if created_at is None else created_at
                        ),
                    )
                )
                return True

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
        """Ensure one account signup exists."""
        account_key = game_account or ""
        key = (guild_id, channel_id, phase_index, member_id, account_key)
        try:
            async with transaction(self.session_factory) as session:
                if await session.get(HsQsMember, key) is None:
                    session.add(
                        HsQsMember(
                            guild=guild_id,
                            channel=channel_id,
                            phase=phase_index,
                            member=member_id,
                            account_name=account_key,
                            created_at=(
                                time.time_ns() if created_at is None else created_at
                            ),
                        )
                    )
            return True
        except SQLAlchemyError:
            return False

    async def remove_signup(
        self,
        guild_id: int,
        channel_id: int,
        phase_index: int,
        member_id: int,
        game_account: str | None,
    ) -> bool:
        """Remove one account signup."""
        try:
            async with transaction(self.session_factory) as session:
                await session.execute(
                    delete(HsQsMember).where(
                        HsQsMember.guild == guild_id,
                        HsQsMember.channel == channel_id,
                        HsQsMember.phase == phase_index,
                        HsQsMember.member == member_id,
                        HsQsMember.account_name == (game_account or ""),
                    )
                )
            return True
        except SQLAlchemyError:
            return False

    async def remove(
        self, guild_id: int, member_id: int, channel_id: int | None = None
    ) -> bool:
        """Remove signups while retaining destroyed-base reports."""
        try:
            async with transaction(self.session_factory) as session:
                statement = delete(HsQsMember).where(
                    HsQsMember.guild == guild_id,
                    HsQsMember.member == member_id,
                )
                if channel_id is not None:
                    statement = statement.where(HsQsMember.channel == channel_id)
                await session.execute(statement)
            return True
        except SQLAlchemyError:
            return False
