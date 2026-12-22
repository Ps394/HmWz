"""ORM persistence for game accounts linked to Discord members."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import discord
from sqlalchemy import delete, inspect, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from hmwz.db.models import MemberGameAccount
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

_logger = logging.getLogger(__name__)


class MemberGameAccountRepository(SessionRepository):
    """Store game accounts linked to Discord members in each guild."""

    table_name = "gameaccounts"
    model_type = MemberGameAccount

    @property
    def table(self) -> str:
        """Return the legacy schema definition for compatibility."""
        return """
        CREATE TABLE IF NOT EXISTS GameAccounts (
            guild INTEGER NOT NULL,
            member_id INTEGER NOT NULL,
            member_name TEXT NOT NULL DEFAULT '',
            account_id TEXT,
            account TEXT COLLATE NOCASE NOT NULL,
            isMain BOOLEAN NOT NULL DEFAULT FALSE,
            PRIMARY KEY (guild, member_id, account),
            UNIQUE (guild, account),
            UNIQUE (guild, account_id)
        ) WITHOUT ROWID
        """

    @dataclass(frozen=True, slots=True)
    class _Data:
        guild_id: int
        member_id: int
        member_name: str
        account_id: str | None
        account: str
        is_main: bool

        @property
        def member(self) -> int:
            """Return the legacy member identifier alias."""
            return self.member_id

    type Records = tuple[_Data, ...] | None

    async def migrate_schema(self) -> bool:
        """Migrate legacy account rows to the expanded schema."""
        try:
            async with self.engine.begin() as connection:
                columns = await connection.run_sync(
                    lambda sync: {
                        column["name"].casefold(): column["name"]
                        for column in inspect(sync).get_columns(self.table_name)
                    }
                )
                quote = connection.dialect.identifier_preparer.quote
                if "member_id" not in columns and "member" in columns:
                    await connection.exec_driver_sql(
                        f"ALTER TABLE {quote(self.table_name)} "
                        f"RENAME COLUMN {quote(columns['member'])} "
                        f"TO {quote('member_id')}"
                    )
                    columns["member_id"] = "member_id"

                boolean_default = (
                    "false" if connection.dialect.name == "postgresql" else "0"
                )
                additions = (
                    ("member_name", "TEXT NOT NULL DEFAULT ''"),
                    ("account_id", "TEXT"),
                    ("ismain", f"BOOLEAN NOT NULL DEFAULT {boolean_default}"),
                )
                physical_names = {
                    "member_name": "member_name",
                    "account_id": "account_id",
                    "ismain": "isMain",
                }
                for key, definition in additions:
                    if key not in columns:
                        await connection.exec_driver_sql(
                            f"ALTER TABLE {quote(self.table_name)} "
                            f"ADD COLUMN {quote(physical_names[key])} {definition}"
                        )

                await connection.exec_driver_sql(
                    f"CREATE UNIQUE INDEX IF NOT EXISTS "
                    f"{quote('uq_gameaccounts_guild_account_id')} "
                    f"ON {quote(self.table_name)} "
                    f"({quote('guild')}, {quote('account_id')})"
                )
            return True
        except SQLAlchemyError:
            _logger.exception("Failed to migrate the game account schema.")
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
        account = account.strip()
        if not account:
            return False
        if member_name is None:
            get_member = getattr(guild, "get_member", None)
            known_member = get_member(member) if get_member is not None else None
            member_name = known_member.name if known_member is not None else ""
        member_name = member_name.strip()
        account_id = account_id.strip() if account_id else None
        if account_id is not None and len(account_id) > 64:
            return False
        try:
            async with transaction(self.session_factory) as session:
                session.add(
                    MemberGameAccount(
                        guild=guild.id,
                        member=member,
                        member_name=member_name,
                        account_id=account_id,
                        account=account,
                        is_main=is_main,
                    )
                )
            return True
        except IntegrityError:
            return False
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to add game account %r for member %s.",
                self.log_prefix(guild),
                account,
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
                statement = statement.where(MemberGameAccount.account == account)
            if account_id is not None:
                statement = statement.where(MemberGameAccount.account_id == account_id)
            statement = statement.order_by(MemberGameAccount.account)
            async with self.session_factory() as session:
                rows = (await session.scalars(statement)).all()
            return (
                tuple(
                    self._Data(
                        guild_id=row.guild,
                        member_id=row.member,
                        member_name=row.member_name,
                        account_id=row.account_id,
                        account=row.account,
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
                        select(MemberGameAccount.account)
                        .where(
                            MemberGameAccount.guild == guild_id,
                            MemberGameAccount.member == member_id,
                        )
                        .order_by(MemberGameAccount.account)
                    )
                ).all()
            )

    async def remove(self, *, guild: discord.Guild, member: int, account: str) -> bool:
        """Remove one case-insensitive account mapping."""
        try:
            async with transaction(self.session_factory) as session:
                await session.execute(
                    delete(MemberGameAccount).where(
                        MemberGameAccount.guild == guild.id,
                        MemberGameAccount.member == member,
                        MemberGameAccount.account == account,
                    )
                )
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to remove game account %r for member %s.",
                self.log_prefix(guild),
                account,
                member,
            )
            return False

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
