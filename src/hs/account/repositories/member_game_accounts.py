"""ORM persistence for game accounts linked to Discord members."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import cast

import discord
from sqlalchemy import Table, delete, inspect, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

from ..models.game_account import MemberGameAccount

_logger = logging.getLogger(__name__)


class MemberGameAccountRepository(SessionRepository):
    """Store game accounts linked to Discord members in each guild."""

    table_name = "hs_accounts"
    model_type = MemberGameAccount

    @property
    def table(self) -> str:
        """Return the legacy schema definition for compatibility."""
        return """
        CREATE TABLE IF NOT EXISTS hs_accounts (
            guild INTEGER NOT NULL,
            member INTEGER NOT NULL,
            member_name TEXT NOT NULL DEFAULT '',
            member_display_name TEXT NOT NULL DEFAULT '',
            account TEXT,
            account_name TEXT COLLATE NOCASE NOT NULL,
            is_main BOOLEAN NOT NULL DEFAULT FALSE,
            PRIMARY KEY (guild, member, account_name),
            UNIQUE (guild, account_name),
            UNIQUE (guild, account)
        ) WITHOUT ROWID
        """

    @dataclass(frozen=True, slots=True)
    class _Data:
        guild_id: int
        member_id: int
        member_name: str
        member_display_name: str
        account_id: str | None
        account_name: str
        is_main: bool

        @property
        def member(self) -> int:
            """Return the Discord member identifier."""
            return self.member_id

        @property
        def account(self) -> str:
            """Return the ingame account name."""
            return self.account_name

    type Records = tuple[_Data, ...] | None

    async def migrate_schema(self) -> bool:
        """Migrate unmanaged schemas and normalize account rows."""
        is_alembic_managed = getattr(self.database, "is_alembic_managed", None)
        if not getattr(self.database, "manages_schema", True) or (
            is_alembic_managed is not None and await is_alembic_managed()
        ):
            return await self._normalize_accounts()
        try:
            async with self.engine.begin() as connection:
                table_names = await connection.run_sync(
                    lambda sync: {
                        name.casefold(): name
                        for name in inspect(sync).get_table_names()
                    }
                )
                quote = connection.dialect.identifier_preparer.quote
                legacy_names = [
                    table_names[name]
                    for name in ("gameaccounts", "game_accounts")
                    if name in table_names
                ]
                current_name = table_names.get(self.table_name)
                if legacy_names and (current_name is not None or len(legacy_names) > 1):
                    _logger.error(
                        "Cannot migrate game accounts because legacy and current "
                        "tables coexist."
                    )
                    return False
                if legacy_names:
                    await connection.exec_driver_sql(
                        f"ALTER TABLE {quote(legacy_names[0])} "
                        f"RENAME TO {quote(self.table_name)}"
                    )
                await connection.run_sync(
                    lambda sync: cast(Table, MemberGameAccount.__table__).create(
                        sync, checkfirst=True
                    )
                )
                columns = await connection.run_sync(
                    lambda sync: {
                        column["name"].casefold(): column["name"]
                        for column in inspect(sync).get_columns(self.table_name)
                    }
                )
                renames = (
                    ("member_id", "member"),
                    ("account", "account_name"),
                    ("account_id", "account"),
                    ("ismain", "is_main"),
                )
                for old_name, new_name in renames:
                    actual = columns.get(old_name)
                    if (
                        actual is not None
                        and actual.casefold() != new_name
                        and new_name not in columns
                    ):
                        await connection.exec_driver_sql(
                            f"ALTER TABLE {quote(self.table_name)} "
                            f"RENAME COLUMN {quote(actual)} "
                            f"TO {quote(new_name)}"
                        )
                        columns.pop(old_name, None)
                        columns[new_name] = new_name
                if "account_name" not in columns:
                    await connection.exec_driver_sql(
                        f"ALTER TABLE {quote(self.table_name)} "
                        f"ADD COLUMN {quote('account_name')} TEXT NOT NULL DEFAULT ''"
                    )

                boolean_default = (
                    "false" if connection.dialect.name == "postgresql" else "0"
                )
                additions = (
                    ("member_name", "TEXT NOT NULL DEFAULT ''"),
                    ("member_display_name", "TEXT NOT NULL DEFAULT ''"),
                    ("account", "TEXT"),
                    ("is_main", f"BOOLEAN NOT NULL DEFAULT {boolean_default}"),
                )
                for key, definition in additions:
                    if key not in columns:
                        await connection.exec_driver_sql(
                            f"ALTER TABLE {quote(self.table_name)} "
                            f"ADD COLUMN {quote(key)} {definition}"
                        )

                await connection.exec_driver_sql(
                    f"CREATE UNIQUE INDEX IF NOT EXISTS "
                    f"{quote('uq_hs_accounts_guild_account')} "
                    f"ON {quote(self.table_name)} "
                    f"({quote('guild')}, {quote('account')})"
                )
            return await self._normalize_accounts()
        except SQLAlchemyError:
            _logger.exception("Failed to migrate the game account schema.")
            return False

    async def _normalize_accounts(self) -> bool:
        try:
            async with transaction(self.session_factory) as session:
                rows = (
                    await session.scalars(
                        select(MemberGameAccount).order_by(
                            MemberGameAccount.guild,
                            MemberGameAccount.member,
                            MemberGameAccount.account_name,
                        )
                    )
                ).all()
                await self._normalize_main_accounts(session, rows)
            return True
        except SQLAlchemyError:
            _logger.exception("Failed to normalize main game accounts.")
            return False

    async def add(
        self,
        *,
        guild: discord.Guild,
        member: int,
        account: str,
        member_name: str | None = None,
        account_id: str | None = None,
        is_main: bool = False,
    ) -> bool:
        """Link one unique account to a member."""
        account_name = account.strip()
        if not account_name:
            return False
        if member_name is None:
            get_member = getattr(guild, "get_member", None)
            known_member = get_member(member) if get_member is not None else None
            member_name = known_member.name if known_member is not None else ""
        member_name = member_name.strip()
        get_member = getattr(guild, "get_member", None)
        known_member = get_member(member) if get_member is not None else None
        member_display_name = (
            known_member.display_name if known_member is not None else member_name
        )
        account_id = account_id.strip() if account_id else None
        if account_id is not None and len(account_id) > 64:
            return False
        try:
            async with transaction(self.session_factory) as session:
                existing = (
                    await session.scalars(
                        select(MemberGameAccount)
                        .where(
                            MemberGameAccount.guild == guild.id,
                            MemberGameAccount.member == member,
                        )
                        .order_by(MemberGameAccount.account_name)
                    )
                ).all()
                current_main = next((row for row in existing if row.is_main), None)
                promote_existing = current_main is None and bool(existing)
                effective_main = is_main or not existing
                if effective_main:
                    for row in existing:
                        row.is_main = False
                elif promote_existing:
                    existing[0].is_main = True
                session.add(
                    MemberGameAccount(
                        guild=guild.id,
                        member=member,
                        member_name=member_name,
                        member_display_name=member_display_name,
                        account=account_id,
                        account_name=account_name,
                        is_main=effective_main,
                    )
                )
            return True
        except IntegrityError:
            return False
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to add game account %r for member %s.",
                self.log_prefix(guild),
                account_name,
                member,
            )
            return False

    async def get(
        self,
        *,
        guild: discord.Guild,
        member: int | None = None,
        account: str | None = None,
        account_id: str | None = None,
    ) -> Records:
        """Return accounts filtered by guild, member, or case-insensitive name."""
        try:
            statement = select(MemberGameAccount).where(
                MemberGameAccount.guild == guild.id
            )
            if member is not None:
                statement = statement.where(MemberGameAccount.member == member)
            if account is not None:
                statement = statement.where(MemberGameAccount.account_name == account)
            if account_id is not None:
                statement = statement.where(MemberGameAccount.account == account_id)
            statement = statement.order_by(
                MemberGameAccount.is_main.desc(), MemberGameAccount.account_name
            )
            async with self.session_factory() as session:
                rows = (await session.scalars(statement)).all()
            return (
                tuple(
                    self._Data(
                        guild_id=row.guild,
                        member_id=row.member,
                        member_name=row.member_name,
                        member_display_name=row.member_display_name,
                        account_id=row.account,
                        account_name=row.account_name,
                        is_main=row.is_main,
                    )
                    for row in rows
                )
                or None
            )
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to get game accounts for member %s.",
                self.log_prefix(guild),
                member,
            )
            return None

    async def accounts_for_member(
        self, *, guild_id: int, member_id: int
    ) -> tuple[str, ...]:
        """Return account names, propagating database errors."""
        async with self.session_factory() as session:
            return tuple(
                (
                    await session.scalars(
                        select(MemberGameAccount.account_name)
                        .where(
                            MemberGameAccount.guild == guild_id,
                            MemberGameAccount.member == member_id,
                        )
                        .order_by(
                            MemberGameAccount.is_main.desc(),
                            MemberGameAccount.account_name,
                        )
                    )
                ).all()
            )

    async def main_account_for(self, *, guild_id: int, member_id: int) -> str | None:
        """Return the member's main account, propagating database errors."""
        async with self.session_factory() as session:
            return await session.scalar(
                select(MemberGameAccount.account_name)
                .where(
                    MemberGameAccount.guild == guild_id,
                    MemberGameAccount.member == member_id,
                    MemberGameAccount.is_main.is_(True),
                )
                .limit(1)
            )

    async def remove(self, *, guild: discord.Guild, member: int, account: str) -> bool:
        """Remove one case-insensitive account mapping."""
        try:
            async with transaction(self.session_factory) as session:
                removed = await session.scalar(
                    select(MemberGameAccount).where(
                        MemberGameAccount.guild == guild.id,
                        MemberGameAccount.member == member,
                        MemberGameAccount.account_name == account,
                    )
                )
                was_main = removed is not None and removed.is_main
                await session.execute(
                    delete(MemberGameAccount).where(
                        MemberGameAccount.guild == guild.id,
                        MemberGameAccount.member == member,
                        MemberGameAccount.account_name == account,
                    )
                )
                if was_main:
                    replacement = await session.scalar(
                        select(MemberGameAccount)
                        .where(
                            MemberGameAccount.guild == guild.id,
                            MemberGameAccount.member == member,
                        )
                        .order_by(MemberGameAccount.account_name)
                        .limit(1)
                    )
                    if replacement is not None:
                        replacement.is_main = True
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to remove game account %r for member %s.",
                self.log_prefix(guild),
                account,
                member,
            )
            return False

    async def set_main(
        self, *, guild: discord.Guild, member: int, account: str
    ) -> bool:
        """Set exactly one linked account as the member's main account."""
        try:
            async with transaction(self.session_factory) as session:
                records = (
                    await session.scalars(
                        select(MemberGameAccount).where(
                            MemberGameAccount.guild == guild.id,
                            MemberGameAccount.member == member,
                        )
                    )
                ).all()
                selected = next(
                    (
                        record
                        for record in records
                        if record.account_name.casefold() == account.casefold()
                    ),
                    None,
                )
                if selected is None:
                    return False
                for record in records:
                    record.is_main = record is selected
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to set the main game account %r for member %s.",
                self.log_prefix(guild),
                account,
                member,
            )
            return False

    async def rename(
        self,
        *,
        guild: discord.Guild,
        member: int,
        account: str,
        new_account: str,
    ) -> bool:
        """Rename one owned, unverified account."""
        new_account = new_account.strip()
        if not new_account or len(new_account) > 100:
            return False
        try:
            async with transaction(self.session_factory) as session:
                record = await session.scalar(
                    select(MemberGameAccount).where(
                        MemberGameAccount.guild == guild.id,
                        MemberGameAccount.member == member,
                        MemberGameAccount.account_name == account,
                    )
                )
                if record is None or record.account is not None:
                    return False
                record.account_name = new_account
            return True
        except IntegrityError:
            return False
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to rename game account %r for member %s.",
                self.log_prefix(guild),
                account,
                member,
            )
            return False

    async def verify(
        self,
        *,
        guild: discord.Guild,
        member: int,
        account: str,
        account_id: str,
    ) -> bool:
        """Assign a Player-ID to one owned, currently unverified account."""
        account_id = account_id.strip()
        if not account_id or len(account_id) > 64:
            return False
        try:
            async with transaction(self.session_factory) as session:
                record = await session.scalar(
                    select(MemberGameAccount).where(
                        MemberGameAccount.guild == guild.id,
                        MemberGameAccount.member == member,
                        MemberGameAccount.account_name == account,
                    )
                )
                if record is None or record.account is not None:
                    return False
                record.account = account_id
            return True
        except IntegrityError:
            return False
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to verify game account %r for member %s.",
                self.log_prefix(guild),
                account,
                member,
            )
            return False

    async def synchronize_name(
        self,
        *,
        guild: discord.Guild,
        account_id: str,
        account_name: str,
    ) -> bool:
        """Update a verified account name from an authoritative snapshot."""
        account_id = account_id.strip()
        account_name = account_name.strip()
        if (
            not account_id
            or len(account_id) > 64
            or not account_name
            or len(account_name) > 100
        ):
            return False
        try:
            async with transaction(self.session_factory) as session:
                record = await session.scalar(
                    select(MemberGameAccount).where(
                        MemberGameAccount.guild == guild.id,
                        MemberGameAccount.account == account_id,
                    )
                )
                if record is None:
                    return False
                if record.account_name == account_name:
                    return True
                record.account_name = account_name
            return True
        except IntegrityError:
            return False
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to synchronize game account %r.",
                self.log_prefix(guild),
                account_id,
            )
            return False

    @staticmethod
    async def _normalize_main_accounts(
        session: AsyncSession, records: Sequence[MemberGameAccount]
    ) -> None:
        grouped: dict[tuple[int, int], list[MemberGameAccount]] = {}
        for record in records:
            grouped.setdefault((record.guild, record.member), []).append(record)
        for member_records in grouped.values():
            selected = next(
                (record for record in member_records if record.is_main),
                member_records[0],
            )
            for record in member_records:
                record.is_main = record is selected
        await session.flush()

    async def remove_member(self, *, guild: discord.Guild, member: int) -> bool:
        """Remove every linked account for a member."""
        try:
            async with transaction(self.session_factory) as session:
                await session.execute(
                    delete(MemberGameAccount).where(
                        MemberGameAccount.guild == guild.id,
                        MemberGameAccount.member == member,
                    )
                )
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to remove game accounts for member %s.",
                self.log_prefix(guild),
                member,
            )
            return False

    async def remove_guild(self, *, guild: discord.Guild) -> bool:
        """Remove every linked account for a guild."""
        try:
            async with transaction(self.session_factory) as session:
                await session.execute(
                    delete(MemberGameAccount).where(MemberGameAccount.guild == guild.id)
                )
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to remove all game accounts.", self.log_prefix(guild)
            )
            return False
