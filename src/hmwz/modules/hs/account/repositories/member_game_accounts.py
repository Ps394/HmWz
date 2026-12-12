"""ORM persistence for game accounts linked to Discord members."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import discord
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from hmwz.db.models import MemberGameAccount
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

_logger = logging.getLogger(__name__)


class MemberGameAccountRepository(SessionRepository):
    """Store game accounts linked to Discord members in each guild."""

    table_name = "GameAccounts"
    model_type = MemberGameAccount

    @property
    def table(self) -> str:
        """Return the legacy schema definition for compatibility."""
        return """
        CREATE TABLE IF NOT EXISTS GameAccounts (
            Guild INTEGER NOT NULL,
            Member INTEGER NOT NULL,
            Account TEXT COLLATE NOCASE NOT NULL,
            PRIMARY KEY (Guild, Member, Account),
            UNIQUE (Guild, Account)
        ) WITHOUT ROWID
        """

    @dataclass(frozen=True, slots=True)
    class _Data:
        guild_id: int
        member: int
        account: str

    type Records = tuple[_Data, ...] | None

    async def add(self, *, guild: discord.Guild, member: int, account: str) -> bool:
        """Link one unique account to a member."""
        account = account.strip()
        if not account:
            return False
        try:
            async with transaction(self.session_factory) as session:
                session.add(
                    MemberGameAccount(
                        guild=guild.id,
                        member=member,
                        account=account,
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
            statement = statement.order_by(MemberGameAccount.account)
            async with self.session_factory() as session:
                rows = (await session.scalars(statement)).all()
            return (
                tuple(
                    self._Data(
                        guild_id=row.guild,
                        member=row.member,
                        account=row.account,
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

    async def member_for_account(self, *, guild_id: int, account: str) -> int | None:
        """Return the owner of a guild-scoped account, if it is linked."""
        async with self.session_factory() as session:
            return await session.scalar(
                select(MemberGameAccount.member).where(
                    MemberGameAccount.guild == guild_id,
                    MemberGameAccount.account == account,
                )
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
