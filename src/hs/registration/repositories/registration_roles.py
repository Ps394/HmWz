"""Persistence for roles available in registration channels."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import discord
from sqlalchemy import delete, func, select
from sqlalchemy.exc import SQLAlchemyError

from ..models.persistence import RegistrationRole
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

_logger = logging.getLogger(__name__)


class RegistrationRoleRepository(SessionRepository):
    """Store registration role settings for guild channels."""

    table_name = "hs_registration_roles"
    model_type = RegistrationRole
    legacy_table_name = "Roles"
    settings_table_name = "hs_registration_settings"

    @dataclass(frozen=True)
    class TableCols:
        """Column names used by the registration role table."""

        Guild: str = "guild"
        Channel: str = "channel"
        Role: str = "role"
        Permanent: str = "permanent"
        Score: str = "score"

    @property
    def table(self) -> str:
        """
        Return the SQL statement that creates the registration role table.
        """
        return f"""
        CREATE TABLE IF NOT EXISTS {self.table_name}(
        {self.TableCols.Guild} INTEGER NOT NULL,
        {self.TableCols.Channel} INTEGER NOT NULL DEFAULT 0,
        {self.TableCols.Role} INTEGER NOT NULL,
        {self.TableCols.Permanent} BOOLEAN,
        {self.TableCols.Score} INTEGER DEFAULT 1,
        PRIMARY KEY ({self.TableCols.Guild}, {self.TableCols.Role})
        )WITHOUT ROWID
        """

    async def migrate_schema(self) -> bool:
        """Add channel scope to legacy role records and remove cached names."""
        if not await self.ensure_columns(
            ((self.TableCols.Channel, "INTEGER NOT NULL DEFAULT 0"),)
        ):
            return False
        if not await self._migrate_legacy_table():
            return False
        if not await self.database.execute(
            f"""
            UPDATE {self.table_name}
            SET {self.TableCols.Channel} = COALESCE(
                (SELECT Channel FROM {self.settings_table_name}
                 WHERE Guild = {self.table_name}.Guild
                 ORDER BY Channel LIMIT 1),
                0
            )
            WHERE {self.TableCols.Channel} = 0
            """
        ):
            return False
        return await self.drop_columns(("GuildName", "RoleName"))

    async def _migrate_legacy_table(self) -> bool:
        """Move role assignments from the former ``Roles`` table."""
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
                channel_value = (
                    f"""
                    COALESCE(
                        NULLIF(legacy."{self.TableCols.Channel}", 0),
                        (SELECT Channel FROM "{self.settings_table_name}"
                         WHERE Guild = legacy."{self.TableCols.Guild}"
                         ORDER BY Channel LIMIT 1),
                        0
                    )
                    """
                    if self.TableCols.Channel in column_names
                    else f"""
                    COALESCE(
                        (SELECT Channel FROM "{self.settings_table_name}"
                         WHERE Guild = legacy."{self.TableCols.Guild}"
                         ORDER BY Channel LIMIT 1),
                        0
                    )
                    """
                )
                permanent_value = (
                    f'legacy."{self.TableCols.Permanent}"'
                    if self.TableCols.Permanent in column_names
                    else "0"
                )
                score_value = (
                    f'legacy."{self.TableCols.Score}"'
                    if self.TableCols.Score in column_names
                    else "1"
                )
                await connection.execute(
                    f"""
                    INSERT OR IGNORE INTO "{self.table_name}"
                        (Guild, Channel, Role, Permanent, Score)
                    SELECT legacy."{self.TableCols.Guild}", {channel_value},
                           legacy."{self.TableCols.Role}", {permanent_value},
                           {score_value}
                    FROM "{self.legacy_table_name}" AS legacy
                    """
                )
                await connection.execute(f'DROP TABLE "{self.legacy_table_name}"')
                await connection.commit()
            return True
        except Exception:
            _logger.exception(
                "%s Failed to migrate role assignments from %s.",
                self.log_prefix(),
                self.legacy_table_name,
            )
            return False

    @dataclass(frozen=True)
    class _Data:
        guild_id: int
        role: int
        permanent: bool
        score: int
        channel_id: int = 0

    type Record = _Data | None
    """A registration role record, or ``None`` when no record exists."""

    type Records = tuple[_Data, ...] | None
    """A tuple of registration role records, or ``None`` when none are found."""

    async def count(
        self,
        *,
        guild: discord.Guild,
        permanent: bool | None = None,
        roles: list[int] | None = None,
        channel_id: int | None = None,
    ) -> int:
        """
        Count registration roles matching the supplied filters.

        Args:
            guild: Guild whose roles should be counted.
            permanent: Optional permanence filter.
            roles: Optional role identifiers to count.
            channel_id: Optional channel identifier to filter by.

        Returns:
            Number of matching roles, or zero if the query fails.

        Conflicting ``permanent`` and ``roles`` filters are rejected and logged.
        """
        try:
            if permanent is not None and roles:
                raise ValueError("Cannot provide both permanent and roles filters.")

            statement = (
                select(func.count())
                .select_from(RegistrationRole)
                .where(RegistrationRole.guild == guild.id)
            )
            if channel_id is not None:
                statement = statement.where(RegistrationRole.channel == channel_id)

            if permanent is not None:
                statement = statement.where(RegistrationRole.permanent == permanent)
            elif roles:
                statement = statement.where(RegistrationRole.role.in_(roles))

            async with self.session_factory() as session:
                count = await session.scalar(statement)
            _logger.debug(f"{self.log_prefix(guild)} WZ registration roles counted.")
            return count or 0
        except (SQLAlchemyError, ValueError) as e:
            _logger.exception(
                f"{self.log_prefix(guild)} Failed to count WZ registration roles: {e}"
            )
            return 0

    async def get(
        self,
        *,
        guild: discord.Guild,
        permanent: bool | None = None,
        channel_id: int | None = None,
    ) -> Records:
        """
        Retrieve registration roles matching the supplied filters.

        Args:
            guild: Guild whose roles should be retrieved.
            permanent: Optional permanence filter.
            channel_id: Optional channel identifier to filter by.

        Returns:
            Matching role records, or ``None`` if none are found or the query fails.
        """
        try:
            statement = select(RegistrationRole).where(
                RegistrationRole.guild == guild.id
            )
            if channel_id is not None:
                statement = statement.where(RegistrationRole.channel == channel_id)

            if permanent is not None:
                statement = statement.where(RegistrationRole.permanent == permanent)
            async with self.session_factory() as session:
                records = (await session.scalars(statement)).all()
            if not records:
                return None
            return tuple(
                self._Data(
                    guild_id=guild.id,
                    role=record.role,
                    permanent=bool(record.permanent),
                    score=record.score,
                    channel_id=record.channel,
                )
                for record in records
            )
        except SQLAlchemyError as e:
            _logger.exception(
                f"{self.log_prefix(guild)} Failed to get WZ registration roles: {e}"
            )
            return None

    async def add(
        self,
        *,
        guild: discord.Guild,
        role: int,
        permanent: bool | None = False,
        score: int | None = 1,
        channel_id: int = 0,
    ) -> bool:
        """
        Insert or update a registration role for a guild channel.

        Args:
            guild: Guild that owns the registration role.
            role: Discord role identifier.
            permanent: Whether the role is permanent.
            score: Score associated with the role.
            channel_id: Registration channel identifier.

        Returns:
            Whether the database write succeeded.
        """
        role_name = f"unknown role ({role})"
        try:
            resolved_role_name = await self.role_name(guild, role)
            role_name = (
                f"{resolved_role_name} ({role})"
                if resolved_role_name is not None
                else role_name
            )
            async with transaction(self.session_factory) as session:
                record = await session.get(RegistrationRole, (guild.id, role))
                if record is None:
                    session.add(
                        RegistrationRole(
                            guild=guild.id,
                            channel=channel_id,
                            role=role,
                            permanent=bool(permanent),
                            score=score or 1,
                        )
                    )
                elif record.channel == channel_id:
                    record.permanent = bool(permanent)
                    record.score = score or 1
                else:
                    return False
            _logger.debug(
                f"{self.log_prefix(guild)} Added WZ registration role {role_name}."
            )
            return True
        except SQLAlchemyError as e:
            _logger.exception(
                f"{self.log_prefix(guild)} Failed to add WZ registration role "
                f"{role_name}: {e}"
            )
            return False

    async def remove(
        self,
        *,
        guild: discord.Guild,
        role: int | None = None,
        roles: list[int] | None = None,
        channel_id: int | None = None,
    ) -> bool:
        """
        Remove registration roles matching the supplied filters.

        Args:
            guild: Guild whose roles should be removed.
            role: Optional role identifier to remove.
            roles: Optional role identifiers to remove.
            channel_id: Optional channel identifier to filter by.

        Returns:
            Whether the database operation succeeded.

        Conflicting ``role`` and ``roles`` filters are rejected and logged.
        """
        target = "roles"
        try:
            role_names = (
                [await self.role_log_name(guild, role)]
                if role is not None
                else [
                    await self.role_log_name(guild, role_id) for role_id in roles or ()
                ]
            )
            if role and roles:
                raise ValueError("Cannot provide both role and roles filters.")
            statement = delete(RegistrationRole).where(
                RegistrationRole.guild == guild.id
            )
            if channel_id is not None:
                statement = statement.where(RegistrationRole.channel == channel_id)
            if role:
                statement = statement.where(RegistrationRole.role == role)
                target = f"role {role_names[0]}"
            elif roles:
                statement = statement.where(RegistrationRole.role.in_(roles))
                target = f"roles {role_names}"
            else:
                target = "all roles"
            async with transaction(self.session_factory) as session:
                await session.execute(statement)
            _logger.debug(
                f"{self.log_prefix(guild)} Removed WZ registration role {target}."
            )
            return True
        except (SQLAlchemyError, ValueError) as e:
            _logger.exception(
                f"{self.log_prefix(guild)} Failed to remove WZ registration role {target}: {e}"
            )
            return False
