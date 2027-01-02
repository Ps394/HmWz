"""Persistence for member registrations within guild channels."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime

import discord
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import SQLAlchemyError

from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

from ..models.persistence import RegistrationMember

_logger = logging.getLogger(__name__)


class MemberRegistrationRepository(SessionRepository):
    """Store member registrations scoped to a guild and channel."""

    table_name = "hs_registration_members"
    model_type = RegistrationMember
    legacy_table_name: str | None = "Registrations_Member"
    settings_table_name = "hs_registration_settings"

    @dataclass(frozen=True)
    class TableCols:
        """Column names used by the member registration table."""

        Guild: str = "guild"
        Channel: str = "channel"
        Member: str = "member"
        Account: str = "account_name"
        Role: str = "role"
        Timestamp: str = "timestamp"
        MemberUsername: str = "member_name"
        MemberDisplayName: str = "member_display_name"
        RoleName: str = "role_name"

    @property
    def table(self) -> str:
        """Return the SQL statement that creates the registration table."""
        return f"""
        CREATE TABLE IF NOT EXISTS {self.table_name} (
            {self.TableCols.Guild} INTEGER,
            {self.TableCols.Channel} INTEGER NOT NULL DEFAULT 0,
            {self.TableCols.Member} INTEGER,
            {self.TableCols.Account} TEXT NOT NULL DEFAULT '',
            {self.TableCols.Role} INTEGER,
            {self.TableCols.Timestamp} TEXT DEFAULT CURRENT_TIMESTAMP,
            {self.TableCols.MemberUsername} TEXT,
            {self.TableCols.MemberDisplayName} TEXT,
            {self.TableCols.RoleName} TEXT,
            PRIMARY KEY (
                {self.TableCols.Guild}, {self.TableCols.Channel},
                {self.TableCols.Member}, {self.TableCols.Account}
            )
        ) WITHOUT ROWID
        """

    async def migrate_schema(self) -> bool:
        """Migrate legacy registration records while preserving alternate accounts."""
        if not await self.ensure_columns(
            (
                (self.TableCols.Channel, "INTEGER NOT NULL DEFAULT 0"),
                (self.TableCols.MemberUsername, "TEXT"),
                (self.TableCols.MemberDisplayName, "TEXT"),
                (self.TableCols.RoleName, "TEXT"),
            )
        ):
            return False
        if not await self._migrate_account_key():
            return False
        if not await self._migrate_legacy_table():
            return False
        return await self.drop_columns(("GuildName",))

    async def _migrate_account_key(self) -> bool:
        """Move legacy registrations to a key that supports multiple accounts."""
        try:
            async with self.database.connect() as connection:
                await connection.execute("BEGIN IMMEDIATE")
                cursor = await connection.execute(
                    f'PRAGMA table_info("{self.table_name}")'
                )
                columns = await cursor.fetchall()
                column_names = {column["name"] for column in columns}
                primary_key = {column["name"] for column in columns if column["pk"] > 0}
                alias_column = (
                    "Alias"
                    if "Alias" in column_names
                    else "Account"
                    if "Account" in column_names
                    else None
                )
                if {"Guild", "Channel", "Member", "Alias"}.issubset(
                    primary_key
                ) and "Account" not in column_names:
                    await connection.commit()
                    return True

                account_value = (
                    f"COALESCE(legacy.\"{alias_column}\", '')"
                    if alias_column is not None
                    else "''"
                )
                if "Channel" in primary_key:
                    channel_value = 'COALESCE(legacy."Channel", 0)'
                else:
                    stored_channel = (
                        'NULLIF(legacy."Channel", 0)'
                        if "Channel" in column_names
                        else "NULL"
                    )
                    channel_value = f"""COALESCE(
                            {stored_channel},
                            (SELECT Channel FROM "{self.settings_table_name}"
                             WHERE Guild = legacy.Guild
                             ORDER BY Channel LIMIT 1),
                            0
                        )
                    """
                role_value = 'legacy."Role"' if "Role" in column_names else "NULL"
                timestamp_value = (
                    'legacy."Timestamp"'
                    if "Timestamp" in column_names
                    else "CURRENT_TIMESTAMP"
                )
                member_username_value = (
                    'legacy."MemberUsername"'
                    if "MemberUsername" in column_names
                    else "NULL"
                )
                member_display_name_value = (
                    'legacy."MemberDisplayName"'
                    if "MemberDisplayName" in column_names
                    else "NULL"
                )
                role_name_value = (
                    'legacy."RoleName"' if "RoleName" in column_names else "NULL"
                )
                await connection.execute(
                    f"""
                    CREATE TABLE "{self.table_name}_new" (
                        Guild INTEGER,
                        Channel INTEGER NOT NULL DEFAULT 0,
                        Member INTEGER,
                        Alias TEXT NOT NULL DEFAULT '',
                        Role INTEGER,
                        Timestamp TEXT DEFAULT CURRENT_TIMESTAMP,
                        MemberUsername TEXT,
                        MemberDisplayName TEXT,
                        RoleName TEXT,
                        PRIMARY KEY (Guild, Channel, Member, Alias)
                    ) WITHOUT ROWID
                    """
                )
                await connection.execute(
                    f"""
                    INSERT OR IGNORE INTO "{self.table_name}_new"
                    (Guild, Channel, Member, Alias, Role, Timestamp,
                     MemberUsername, MemberDisplayName, RoleName)
                    SELECT legacy."Guild", {channel_value}, legacy."Member",
                           {account_value}, {role_value}, {timestamp_value},
                           {member_username_value}, {member_display_name_value},
                           {role_name_value}
                    FROM "{self.table_name}" AS legacy
                    """
                )
                await connection.execute(f'DROP TABLE "{self.table_name}"')
                await connection.execute(
                    f'ALTER TABLE "{self.table_name}_new" RENAME TO "{self.table_name}"'
                )
                await connection.commit()
            return True
        except Exception:
            _logger.exception(
                "%s Failed to migrate WZ registrations for multiple accounts.",
                self.log_prefix(),
            )
            return False

    async def _migrate_legacy_table(self) -> bool:
        """Copy registrations from the former table name before removing it."""
        if self.legacy_table_name is None:
            return True

        try:
            legacy_table = await self.database.fetch_one(
                "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
                (self.legacy_table_name,),
            )
            if legacy_table is None:
                return True

            async with self.database.connect() as connection:
                await connection.execute("BEGIN IMMEDIATE")
                cursor = await connection.execute(
                    f'PRAGMA table_info("{self.legacy_table_name}")'
                )
                columns = await cursor.fetchall()
                column_names = {column["name"] for column in columns}
                primary_key = {column["name"] for column in columns if column["pk"] > 0}
                alias_column = (
                    "Alias"
                    if "Alias" in column_names
                    else "Account"
                    if "Account" in column_names
                    else None
                )
                alias_value = (
                    f"COALESCE(legacy.\"{alias_column}\", '')"
                    if alias_column is not None
                    else "''"
                )
                if "Channel" in primary_key:
                    channel_value = 'COALESCE(legacy."Channel", 0)'
                else:
                    stored_channel = (
                        'NULLIF(legacy."Channel", 0)'
                        if "Channel" in column_names
                        else "NULL"
                    )
                    channel_value = f"""COALESCE(
                        {stored_channel},
                        (SELECT Channel FROM "{self.settings_table_name}"
                         WHERE Guild = legacy.Guild
                         ORDER BY Channel LIMIT 1),
                        0
                    )"""
                role_value = 'legacy."Role"' if "Role" in column_names else "NULL"
                timestamp_value = (
                    'legacy."Timestamp"'
                    if "Timestamp" in column_names
                    else "CURRENT_TIMESTAMP"
                )
                member_username_value = (
                    'legacy."MemberUsername"'
                    if "MemberUsername" in column_names
                    else "NULL"
                )
                member_display_name_value = (
                    'legacy."MemberDisplayName"'
                    if "MemberDisplayName" in column_names
                    else "NULL"
                )
                role_name_value = (
                    'legacy."RoleName"' if "RoleName" in column_names else "NULL"
                )
                await connection.execute(
                    f"""
                    INSERT OR IGNORE INTO "{self.table_name}"
                        (Guild, Channel, Member, Alias, Role, Timestamp,
                         MemberUsername, MemberDisplayName, RoleName)
                    SELECT legacy."Guild", {channel_value}, legacy."Member",
                           {alias_value}, {role_value}, {timestamp_value},
                           {member_username_value}, {member_display_name_value},
                           {role_name_value}
                    FROM "{self.legacy_table_name}" AS legacy
                    """
                )
                await connection.execute(f'DROP TABLE "{self.legacy_table_name}"')
                await connection.commit()
            return True
        except Exception:
            _logger.exception(
                "%s Failed to migrate registrations from legacy table %s.",
                self.log_prefix(),
                self.legacy_table_name,
            )
            return False

    @dataclass(frozen=True)
    class _Data:
        guild_id: int
        channel_id: int
        member: int | None
        account: str
        role: int | None
        timestamp: str
        member_username: str | None
        member_display_name: str | None
        role_name: str | None

        @property
        def has_member(self) -> bool:
            """Whether this record identifies a member."""
            return self.member is not None

        @property
        def has_role(self) -> bool:
            """Whether this record identifies a role."""
            return self.role is not None

    type Record = _Data | None
    type Records = tuple[_Data, ...] | None

    async def count(
        self,
        *,
        guild: discord.Guild,
        role: int | None = None,
        roles: list[int] | None = None,
        channel_id: int | None = None,
    ) -> int:
        """Count registrations matching the supplied filters.

        Args:
            guild: Guild whose registrations should be counted.
            role: Optional role identifier to filter by.
            roles: Optional role identifiers to filter by.
            channel_id: Optional channel identifier to filter by.

        Returns:
            The number of matching registrations, or zero if the query fails.

        Conflicting ``role`` and ``roles`` filters are rejected and logged.
        """
        try:
            if role is not None and roles:
                raise ValueError("Cannot provide both role and roles filters.")

            statement = (
                select(func.count())
                .select_from(RegistrationMember)
                .where(RegistrationMember.guild == guild.id)
            )
            if channel_id is not None:
                statement = statement.where(RegistrationMember.channel == channel_id)

            if role is not None:
                statement = statement.where(RegistrationMember.role == role)
            elif roles:
                statement = statement.where(RegistrationMember.role.in_(roles))

            async with self.session_factory() as session:
                return (await session.scalar(statement)) or 0
        except (SQLAlchemyError, ValueError) as e:
            _logger.exception(
                f"{self.log_prefix(guild)} Failed to count WZ registrations: {e}"
            )
            return 0

    async def get(
        self,
        *,
        guild: discord.Guild,
        member: int | None = None,
        account: str | None = None,
        role: int | None = None,
        roles: list[int] | None = None,
        channel_id: int | None = None,
    ) -> Records:
        """Retrieve registrations matching the supplied filters.

        Args:
            guild: Guild whose registrations should be retrieved.
            member: Optional member identifier to filter by.
            account: Optional account name, valid only with ``member``.
            role: Optional role identifier to filter by.
            roles: Optional role identifiers to filter by.
            channel_id: Optional channel identifier to filter by.

        Returns:
            Matching registrations, or ``None`` if none are found or the query fails.

        Incompatible filters are rejected and logged.
        """
        try:
            if member is not None and (role is not None or roles):
                raise ValueError("Cannot combine member with role or roles filters.")
            if account is not None and (member is None or role is not None or roles):
                raise ValueError("Account filters require a member filter only.")
            if role is not None and roles:
                raise ValueError("Cannot provide both role and roles filters.")

            statement = select(RegistrationMember).where(
                RegistrationMember.guild == guild.id
            )
            if channel_id is not None:
                statement = statement.where(RegistrationMember.channel == channel_id)

            if member is not None:
                statement = statement.where(RegistrationMember.member == member)
                if account is not None:
                    statement = statement.where(
                        RegistrationMember.account_name == account
                    )
            elif roles:
                statement = statement.where(RegistrationMember.role.in_(roles))
            elif role is not None:
                statement = statement.where(RegistrationMember.role == role)

            async with self.session_factory() as session:
                records = (await session.scalars(statement)).all()
            if not records:
                return None
            return tuple(
                self._Data(
                    guild_id=guild.id,
                    channel_id=record.channel,
                    member=record.member,
                    account=record.account_name,
                    role=record.role,
                    timestamp=record.timestamp or "",
                    member_username=record.member_name,
                    member_display_name=record.member_display_name,
                    role_name=record.role_name,
                )
                for record in records
            )
        except (SQLAlchemyError, ValueError) as e:
            _logger.exception(
                f"{self.log_prefix(guild)} Failed to get WZ registrations: {e}"
            )
            return None

    async def add(
        self,
        *,
        guild: discord.Guild,
        member: int,
        role: int,
        account: str = "",
        channel_id: int = 0,
        member_username: str | None = None,
        member_display_name: str | None = None,
        role_name: str | None = None,
    ) -> bool:
        """Insert or replace a member's registration.

        Args:
            guild: Guild that owns the registration.
            member: Member identifier.
            role: Selected role identifier.
            account: In-game account associated with the registration.
            channel_id: Registration channel identifier.
            member_username: Optional username snapshot for exports.
            member_display_name: Optional display-name snapshot for exports.
            role_name: Optional role-name snapshot for exports.

        Returns:
            Whether the database write succeeded.
        """
        member_name = f"unknown member ({member})"
        try:
            member_names = await self.member_names(guild, member)
            if member_names is not None:
                member_name = f"{member_names[0]} / {member_names[1]} ({member})"
            key = (guild.id, channel_id, member, account)
            timestamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S")
            async with transaction(self.session_factory) as session:
                record = await session.get(RegistrationMember, key)
                if record is None:
                    session.add(
                        RegistrationMember(
                            guild=guild.id,
                            channel=channel_id,
                            member=member,
                            account_name=account,
                            role=role,
                            timestamp=timestamp,
                            member_name=member_username,
                            member_display_name=member_display_name,
                            role_name=role_name,
                        )
                    )
                else:
                    record.role = role
                    record.timestamp = timestamp
                    record.member_name = member_username
                    record.member_display_name = member_display_name
                    record.role_name = role_name
            _logger.info(
                f"{self.log_prefix(guild)} Added WZ registration for member {member_name}."
            )
            return True
        except SQLAlchemyError as e:
            _logger.exception(
                f"{self.log_prefix(guild)} Failed to add WZ registration for "
                f"member {member_name}: {e}"
            )
            return False

    async def remove(
        self,
        *,
        guild: discord.Guild,
        member: int | None = None,
        account: str | None = None,
        role: int | None = None,
        roles: list[int] | None = None,
        channel_id: int | None = None,
    ) -> bool:
        """Remove registrations matching the supplied filters.

        Args:
            guild: Guild whose registrations should be removed.
            member: Optional member identifier to filter by.
            account: Optional account name, valid only with ``member``.
            role: Optional role identifier to filter by.
            roles: Optional role identifiers to filter by.
            channel_id: Optional channel identifier to filter by.

        Returns:
            Whether the database write succeeded.

        Incompatible filters are rejected and logged.
        """
        target = "registrations"
        try:
            if member is not None and (role is not None or roles):
                raise ValueError("Cannot combine member with role or roles filters.")
            if account is not None and (member is None or role is not None or roles):
                raise ValueError("Account filters require a member filter only.")
            if role is not None and roles:
                raise ValueError("Cannot provide both role and roles filters.")

            statement = delete(RegistrationMember).where(
                RegistrationMember.guild == guild.id
            )
            if channel_id is not None:
                statement = statement.where(RegistrationMember.channel == channel_id)

            if member is not None:
                statement = statement.where(RegistrationMember.member == member)
                if account is not None:
                    statement = statement.where(
                        RegistrationMember.account_name == account
                    )
                target = f"member {await self.member_log_name(guild, member)}"
            elif role is not None:
                statement = statement.where(RegistrationMember.role == role)
                target = f"role {await self.role_log_name(guild, role)}"
            elif roles:
                statement = statement.where(RegistrationMember.role.in_(roles))
                target = "roles " + str(
                    [await self.role_log_name(guild, role_id) for role_id in roles]
                )
            else:
                target = "all registrations"

            async with transaction(self.session_factory) as session:
                await session.execute(statement)
            _logger.debug(f"{self.log_prefix(guild)} Removed WZ {target}.")
            return True
        except (SQLAlchemyError, ValueError) as e:
            _logger.exception(
                f"{self.log_prefix(guild)} Failed to remove WZ {target}: {e}"
            )
            return False

    async def rename_account(
        self,
        *,
        guild: discord.Guild,
        member: int,
        account: str,
        new_account: str,
    ) -> bool:
        """Update registration references after an account rename."""
        try:
            async with transaction(self.session_factory) as session:
                await session.execute(
                    update(RegistrationMember)
                    .where(
                        RegistrationMember.guild == guild.id,
                        RegistrationMember.member == member,
                        RegistrationMember.account_name == account,
                    )
                    .values(account_name=new_account)
                )
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to rename registrations from %r to %r for member %s.",
                self.log_prefix(guild),
                account,
                new_account,
                member,
            )
            return False

    async def remove_member_role(
        self,
        *,
        guild: discord.Guild,
        member: int,
        role: int,
        channel_id: int | None = None,
    ) -> bool:
        """Remove registrations for one member and one role across their accounts."""
        try:
            async with transaction(self.session_factory) as session:
                statement = delete(RegistrationMember).where(
                    RegistrationMember.guild == guild.id,
                    RegistrationMember.member == member,
                    RegistrationMember.role == role,
                )
                if channel_id is not None:
                    statement = statement.where(
                        RegistrationMember.channel == channel_id
                    )
                await session.execute(statement)
            return True
        except SQLAlchemyError:
            _logger.exception(
                "%s Failed to remove role %s registrations for member %s.",
                self.log_prefix(guild),
                role,
                member,
            )
            return False
