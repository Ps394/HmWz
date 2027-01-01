"""ORM persistence for guild-wide WZ roles."""

from __future__ import annotations

import asyncio
import logging
from typing import cast

import discord
from sqlalchemy import Table, delete, func, inspect, select
from sqlalchemy.exc import SQLAlchemyError

from ..models.persistence import HsWzRole
from hmwz.db.repository import SessionRepository
from hmwz.db.session import transaction

from ..models import Role

_logger = logging.getLogger(__name__)


class RoleRepository(SessionRepository):
    """Store WZ roles per guild independently of registration data."""

    table_name = "hs_wz_roles"
    model_type = HsWzRole

    def __init__(self, source: object) -> None:
        super().__init__(source)
        self._write_lock = asyncio.Lock()

    @property
    def table(self) -> str:
        """Return the legacy schema definition for compatibility with old tests."""
        return f"""
        CREATE TABLE IF NOT EXISTS {self.table_name} (
            guild INTEGER NOT NULL,
            role INTEGER NOT NULL,
            PRIMARY KEY (guild, role),
            FOREIGN KEY (guild) REFERENCES servers(guild)
        ) WITHOUT ROWID
        """

    async def migrate_schema(self) -> bool:
        """Create the current model table and remove legacy permanence metadata."""
        try:
            async with self.engine.begin() as connection:
                await connection.run_sync(
                    lambda sync: cast(Table, HsWzRole.__table__).create(
                        sync, checkfirst=True
                    )
                )
                columns = await connection.run_sync(
                    lambda sync: {
                        column["name"].casefold(): column["name"]
                        for column in inspect(sync).get_columns(
                            cast(Table, HsWzRole.__table__).name
                        )
                    }
                )
                permanent_column = columns.get("permanent")
                if permanent_column is not None:
                    preparer = connection.dialect.identifier_preparer
                    await connection.exec_driver_sql(
                        f"ALTER TABLE "
                        f"{preparer.quote(cast(Table, HsWzRole.__table__).name)} "
                        f"DROP COLUMN {preparer.quote(permanent_column)}"
                    )
            return True
        except SQLAlchemyError:
            _logger.exception("%s Failed to migrate WZ role schema.", self.log_prefix())
            return False

    async def get(self, *, guild: discord.Guild) -> tuple[Role, ...] | None:
        """Return the guild's configured WZ roles."""
        try:
            async with self.session_factory() as session:
                values = (
                    await session.scalars(
                        select(HsWzRole.role)
                        .where(HsWzRole.guild == guild.id)
                        .order_by(HsWzRole.role)
                    )
                ).all()
            return (
                tuple(Role(guild_id=guild.id, role=value) for value in values) or None
            )
        except SQLAlchemyError:
            _logger.exception("%s Failed to get WZ roles.", self.log_prefix(guild))
            return None

    async def add(self, *, guild: discord.Guild, role: int) -> bool:
        """Add a role without exceeding the guild's atomic role limit."""
        async with self._write_lock:
            try:
                async with transaction(self.session_factory) as session:
                    if await session.get(HsWzRole, (guild.id, role)) is not None:
                        return True
                    count = await session.scalar(
                        select(func.count())
                        .select_from(HsWzRole)
                        .where(HsWzRole.guild == guild.id)
                    )
                    if (count or 0) >= Role.MAX_PER_GUILD:
                        _logger.warning(
                            "%s Cannot add WZ role %s: guild limit reached.",
                            self.log_prefix(guild),
                            role,
                        )
                        return False
                    session.add(HsWzRole(guild=guild.id, role=role))
                return True
            except SQLAlchemyError:
                _logger.exception(
                    "%s Failed to add WZ role %s.", self.log_prefix(guild), role
                )
                return False

    async def remove(
        self,
        *,
        guild: discord.Guild,
        role: int | None = None,
        roles: list[int] | None = None,
    ) -> bool:
        """Remove selected WZ roles, or all roles for a leaving guild."""
        if role is not None and roles is not None:
            raise ValueError("Specify either role or roles, not both.")
        if roles == []:
            return True
        selected = [role] if role is not None else roles
        try:
            async with transaction(self.session_factory) as session:
                statement = delete(HsWzRole).where(HsWzRole.guild == guild.id)
                if selected is not None:
                    statement = statement.where(HsWzRole.role.in_(selected))
                await session.execute(statement)
            return True
        except SQLAlchemyError:
            _logger.exception("%s Failed to remove WZ roles.", self.log_prefix(guild))
            return False
