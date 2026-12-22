"""ORM persistence for QS phase signups."""

from __future__ import annotations

import asyncio
import time

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError

from hmwz.db.models import (
    HsQsBase,
    HsQsMember,
    HsQsPhase,
    MemberGameAccount,
)
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

from ..models import MemberSignup


class MemberRepository(SessionRepository):
    """Store phase participation independently from destroyed-base history."""

    table_name = "HsQsMembers"
    model_type = HsQsMember

    def __init__(self, source: object) -> None:
        super().__init__(source)
        self._write_lock = asyncio.Lock()

    @property
    def table(self) -> str:
        """Return the legacy schema definition for compatibility."""
        return """
            CREATE TABLE IF NOT EXISTS HsQsMembers (
                Guild INTEGER NOT NULL,
                Channel INTEGER NOT NULL,
                Phase INTEGER NOT NULL,
                Member INTEGER NOT NULL,
                GameAccount TEXT NOT NULL DEFAULT '' COLLATE NOCASE,
                CreatedAt INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (Guild, Channel, Phase, Member, GameAccount),
                FOREIGN KEY (Guild, Channel, Phase)
                    REFERENCES HsQsPhases (Guild, Channel, Phase) ON DELETE CASCADE
            ) WITHOUT ROWID
            """

    async def migrate_schema(self) -> bool:
        """Preserve legacy rows while adopting the account-aware primary key."""
        columns = await self.database.fetch_all('PRAGMA table_info("HsQsMembers")')
        column_names = {row["name"] for row in columns}
        primary_key = tuple(
            row["name"]
            for row in sorted(columns, key=lambda row: row["pk"])
            if row["pk"]
        )
        account_column = next(row for row in columns if row["name"] == "GameAccount")
        if (
            primary_key == ("Guild", "Channel", "Phase", "Member", "GameAccount")
            and account_column["notnull"]
            and "CreatedAt" in column_names
        ):
            return True
        created_at = "CreatedAt" if "CreatedAt" in column_names else "0"
        async with self.database.connect() as connection:
            await connection.execute("BEGIN IMMEDIATE")
            await connection.execute(
                """
                CREATE TABLE HsQsMembers_new (
                    Guild INTEGER NOT NULL,
                    Channel INTEGER NOT NULL,
                    Phase INTEGER NOT NULL,
                    Member INTEGER NOT NULL,
                    GameAccount TEXT NOT NULL DEFAULT '' COLLATE NOCASE,
                    CreatedAt INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (Guild, Channel, Phase, Member, GameAccount),
                    FOREIGN KEY (Guild, Channel, Phase)
                        REFERENCES HsQsPhases (Guild, Channel, Phase)
                        ON DELETE CASCADE
                ) WITHOUT ROWID
                """
            )
            await connection.execute(
                f"""
                INSERT INTO HsQsMembers_new
                    (Guild, Channel, Phase, Member, GameAccount, CreatedAt)
                SELECT Guild, Channel, Phase, Member, COALESCE(GameAccount, ''),
                    {created_at}
                FROM HsQsMembers
                """
            )
            await connection.execute("DROP TABLE HsQsMembers")
            await connection.execute(
                "ALTER TABLE HsQsMembers_new RENAME TO HsQsMembers"
            )
            await connection.commit()
        return True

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
                    .order_by(HsQsMember.member, HsQsMember.game_account)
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
                (row.member, row.account.casefold())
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
                if report.member != 0 and report.account:
                    if (report.member, report.account.casefold()) in main_accounts:
                        return f"member:{report.member}".casefold()
                if report.report_key:
                    return report.report_key.casefold()
                if report.account:
                    return f"account:{report.account}".casefold()
                return f"member:{report.member}".casefold()

        sorted_rows: list[tuple[int, int, str, int, str]] = []
        for signup in current:
            key = canonical_signup_key(signup.member, signup.game_account)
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
                        canonical_signup_key(signup.member, signup.game_account)
                        == canonical_signup_key(other.member, other.game_account)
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
                    signup.game_account,
                    signup.member,
                    str(
                        any(report.phase == signup.phase for report in matching_reports)
                    ),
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
                statement.where(HsQsMember.game_account == account_key)
                if account_key
                else statement.where(
                    HsQsMember.game_account == "",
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
                        game_account=account_key,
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
                            game_account=account_key,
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
                        HsQsMember.game_account == (game_account or ""),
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
