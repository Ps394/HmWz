"""ORM persistence for unique QS destroyed-base reports."""

from __future__ import annotations

import asyncio

from sqlalchemy import delete, func, select

from hmwz.db.models import HsQsBase, MemberGameAccount
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

from ..models import BASE_TOTAL, BaseReport


class BaseLimitReached(ValueError):
    """The event already has reports for all forty destroyed bases."""


class DuplicateBaseReport(ValueError):
    """The account or display-name identity already reported a base."""


class InvalidGameAccount(ValueError):
    """The selected game account is not linked to the reporting member."""


class BaseReportRepository(SessionRepository):
    """Enforce one report per account or display-name identity."""

    table_name = "HsQsBases"
    model_type = HsQsBase

    def __init__(self, source: object) -> None:
        super().__init__(source)
        self._write_lock = asyncio.Lock()

    @property
    def table(self) -> str:
        """Return the legacy schema definition for compatibility."""
        return """
            CREATE TABLE IF NOT EXISTS HsQsBases (
                Guild INTEGER NOT NULL,
                Channel INTEGER NOT NULL,
                Phase INTEGER NOT NULL,
                Member INTEGER NOT NULL,
                ReportKey TEXT COLLATE NOCASE NOT NULL,
                Account TEXT COLLATE NOCASE,
                DisplayName TEXT NOT NULL,
                CreatedAt INTEGER NOT NULL,
                PRIMARY KEY (Guild, Channel, ReportKey),
                FOREIGN KEY (Guild, Channel, Phase)
                    REFERENCES HsQsPhases (Guild, Channel, Phase) ON DELETE CASCADE
            ) WITHOUT ROWID
            """

    async def migrate_schema(self) -> None:
        """Preserve legacy reports while adopting account-based identities."""
        async with self.database.connect() as connection:
            await connection.execute("BEGIN IMMEDIATE")
            async with connection.execute("PRAGMA table_info(HsQsBases)") as cursor:
                rows = await cursor.fetchall()
            columns = {row["name"] for row in rows}
            primary_key = tuple(
                row["name"]
                for row in sorted(rows, key=lambda row: row["pk"])
                if row["pk"]
            )
            if (
                "ReportKey" not in columns
                or "ReportKey" not in primary_key
                or "Base" in columns
            ):
                await connection.execute(
                    "ALTER TABLE HsQsBases RENAME TO HsQsBasesLegacy"
                )
                await connection.execute(self.table)
                if "Account" in columns:
                    account = (
                        "CASE WHEN Account LIKE 'legacy:%' THEN NULL ELSE Account END"
                    )
                    report_key = (
                        "CASE WHEN Account LIKE 'legacy:%' "
                        "THEN 'member:' || Member ELSE 'account:' || Account END"
                    )
                else:
                    account = "NULL"
                    report_key = "'member:' || Member"
                display_name = "DisplayName" if "DisplayName" in columns else "''"
                await connection.execute(
                    "INSERT INTO HsQsBases "
                    "(Guild, Channel, Phase, Member, ReportKey, Account, DisplayName, CreatedAt) "
                    f"SELECT Guild, Channel, Phase, Member, {report_key}, {account}, "
                    f"{display_name}, CreatedAt "
                    "FROM HsQsBasesLegacy"
                )
                await connection.execute("DROP TABLE HsQsBasesLegacy")
            await connection.commit()

    async def get(self, guild_id: int, channel_id: int) -> tuple[BaseReport, ...]:
        """Return reports in submission order."""
        async with self.session_factory() as session:
            rows = (
                await session.scalars(
                    select(HsQsBase)
                    .where(
                        HsQsBase.guild == guild_id,
                        HsQsBase.channel == channel_id,
                    )
                    .order_by(
                        HsQsBase.created_at,
                        HsQsBase.member,
                        HsQsBase.report_key,
                    )
                )
            ).all()
        return tuple(
            BaseReport(
                member_id=row.member,
                phase_index=row.phase,
                display_name=row.display_name,
                created_at=row.created_at,
                game_account=row.account,
                report_key=row.report_key,
            )
            for row in rows
        )

    async def add(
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
        """Save one report after ownership, duplicate, and limit checks."""
        report_key = report_key or (
            f"member:{member_id}" if game_account is None else f"account:{game_account}"
        )
        async with self._write_lock:
            async with transaction(self.session_factory) as session:
                count = (
                    await session.scalar(
                        select(func.count())
                        .select_from(HsQsBase)
                        .where(
                            HsQsBase.guild == guild_id,
                            HsQsBase.channel == channel_id,
                        )
                    )
                    or 0
                )
                if count >= BASE_TOTAL:
                    raise BaseLimitReached(
                        "All forty bases have already been reported."
                    )
                if game_account is not None:
                    owned = await session.scalar(
                        select(MemberGameAccount)
                        .where(
                            MemberGameAccount.guild == guild_id,
                            MemberGameAccount.member == member_id,
                            MemberGameAccount.account == game_account,
                        )
                        .limit(1)
                    )
                    if owned is None:
                        raise InvalidGameAccount(
                            "The account is not linked to this member."
                        )
                duplicate = await session.scalar(
                    select(HsQsBase)
                    .where(
                        HsQsBase.guild == guild_id,
                        HsQsBase.channel == channel_id,
                        HsQsBase.report_key == report_key,
                    )
                    .limit(1)
                )
                if duplicate is not None:
                    raise DuplicateBaseReport(
                        "This identity has already reported a base."
                    )
                session.add(
                    HsQsBase(
                        guild=guild_id,
                        channel=channel_id,
                        phase=phase_index,
                        member=member_id,
                        report_key=report_key,
                        account=game_account,
                        display_name=display_name,
                        created_at=created_at,
                    )
                )

    async def withdraw(
        self,
        guild_id: int,
        channel_id: int,
        phase_index: int,
        member_id: int,
        game_account: str | None,
    ) -> bool:
        """Delete exactly one report in the specified phase."""
        report_key = (
            f"member:{member_id}" if game_account is None else f"account:{game_account}"
        )
        async with transaction(self.session_factory) as session:
            result = await session.execute(
                delete(HsQsBase).where(
                    HsQsBase.guild == guild_id,
                    HsQsBase.channel == channel_id,
                    HsQsBase.phase == phase_index,
                    HsQsBase.member == member_id,
                    HsQsBase.report_key == report_key,
                )
            )
            return getattr(result, "rowcount", 0) == 1
