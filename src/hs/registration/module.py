"""Guild-scoped application services for independent registrations."""

from __future__ import annotations

import asyncio
import logging

import discord
from sqlalchemy import MetaData, Table, delete, inspect
from sqlalchemy.engine import Connection
from sqlalchemy.exc import SQLAlchemyError

from hmwz import events
from hmwz.db.runtime import DatabaseBackend
from hmwz.db.repository import SessionRepository
from hmwz.i18n import t
from hmwz.modules.module import Module
from hmwz.modules.protocols import (
    AccountProvider,
    AccountRecord,
    ApplicationContext,
    MemberModuleProtocol,
    ContentModuleProtocol,
    RoleModuleProtocol,
)
from hmwz.client.overview import OverviewService
from hmwz.client.snapshots.repositories import SnapshotRepository
from hs.registration.snapshot import (
    RegistrationEventType,
    RegistrationSnapshotExporter,
)
from hmwz.ui.messages import send_temporary_followup
from hmwz.utils.loaders import fetch_role

from .overview import RegistrationOverview
from .repositories import (
    MemberRegistrationRepository,
    RegistrationRoleRepository,
    RegistrationSettingsRepository,
    RegistrationSnapshotChannelRepository,
    RegistrationSnapshotMessageRepository,
)

_logger = logging.getLogger(__name__)


class _AccountProviderProxy:
    """Resolve account capabilities only while the Hades Star extension is active."""

    def __init__(self, guild: discord.Guild, client: ApplicationContext) -> None:
        self.guild = guild
        self.client = client

    async def _provider(self) -> AccountProvider | None:
        manager = getattr(self.client, "module_manager", None)
        if manager is None:
            return None
        try:
            provider = await manager.get_module(self.guild, AccountProvider)
        except LookupError:
            return None
        return provider

    async def get(
        self,
        *,
        guild: discord.Guild,
        member: int | None = None,
        account: str | None = None,
        account_id: str | None = None,
    ) -> tuple[AccountRecord, ...] | None:
        provider = await self._provider()
        if provider is None:
            return None
        return await provider.get(
            guild=guild,
            member=member,
            account=account,
            account_id=account_id,
        )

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
        provider = await self._provider()
        if provider is None:
            return False
        return await provider.add(
            guild=guild,
            member=member,
            account=account,
            member_name=member_name,
            account_id=account_id,
            is_main=is_main,
        )

    async def remove(self, *, guild: discord.Guild, member: int, account: str) -> bool:
        provider = await self._provider()
        if provider is None:
            return True
        return await provider.remove(guild=guild, member=member, account=account)

    async def set_main(
        self, *, guild: discord.Guild, member: int, account: str
    ) -> bool:
        provider = await self._provider()
        if provider is None:
            return False
        return await provider.set_main(guild=guild, member=member, account=account)

    async def accounts_for_member(
        self, *, guild_id: int, member_id: int
    ) -> tuple[str, ...]:
        provider = await self._provider()
        if provider is None:
            return ()
        return await provider.accounts_for_member(
            guild_id=guild_id,
            member_id=member_id,
        )

    async def main_account_for(self, *, guild_id: int, member_id: int) -> str | None:
        provider = await self._provider()
        if provider is None:
            return None
        return await provider.main_account_for(
            guild_id=guild_id,
            member_id=member_id,
        )

    async def remove_guild(self, *, guild: discord.Guild) -> bool:
        provider = await self._provider()
        if provider is None:
            return True
        return await provider.remove_guild(guild=guild)


class RegistrationModule(
    Module, ContentModuleProtocol, RoleModuleProtocol, MemberModuleProtocol
):
    """Guild-scoped module for independent registration configurations."""

    module_key: str = "registration"
    max_players: int | None = None

    def __init__(self, guild: discord.Guild, client: ApplicationContext) -> None:
        super().__init__(guild, client)
        database = self.database
        if not isinstance(database, DatabaseBackend):
            raise RuntimeError("Registration module requires a database.")
        self.registration = RegistrationSettingsRepository(database)
        self.roles = RegistrationRoleRepository(database)
        self.registrations = MemberRegistrationRepository(database)
        self.game_accounts = _AccountProviderProxy(guild, client)
        self._schema_ready = False
        self._initialize_registration(
            registration=self.registration,
            roles=self.roles,
            registrations=self.registrations,
        )

    registration: RegistrationSettingsRepository
    roles: RegistrationRoleRepository
    registrations: MemberRegistrationRepository
    registration_event_channel: RegistrationSnapshotChannelRepository
    registration_snapshot_messages: RegistrationSnapshotMessageRepository

    def _initialize_registration(
        self,
        *,
        registration: RegistrationSettingsRepository,
        roles: RegistrationRoleRepository,
        registrations: MemberRegistrationRepository,
    ) -> None:
        database = self.database
        if database is None:
            raise RuntimeError("Registration module requires a database.")
        self.registration = registration
        self.roles = roles
        self.registrations = registrations
        self.registration_event_channel = RegistrationSnapshotChannelRepository(
            database
        )
        self.registration_snapshot_messages = RegistrationSnapshotMessageRepository(
            database
        )
        self.snapshot_repository = SnapshotRepository(database)
        self._registration_snapshot_exporter = RegistrationSnapshotExporter(
            client=self.client,
            guild=self.guild,
            module_key=self.module_key,
            event_channel=self.registration_event_channel,
            registration=self.registration,
            registrations=self.registrations,
            snapshot_messages=self.registration_snapshot_messages,
            snapshot_repository=self.snapshot_repository,
        )
        get_overview_service = getattr(self.client, "get_overview_service", None)
        self._overview_module = (
            get_overview_service(self.guild)
            if get_overview_service is not None
            else OverviewService(self.guild, self.client)
        )
        self._overviews: dict[int, RegistrationOverview] = {}
        self._registration_locks: dict[int, asyncio.Lock] = {}

    def _overview_for(self, channel_id: int) -> RegistrationOverview:
        overview = self._overviews.get(channel_id)
        if overview is None:
            overview = RegistrationOverview(
                guild=self.guild,
                client=self.client,
                registration=self.registration,
                roles=self.roles,
                registrations=self.registrations,
                registration_handler=self._handle_registration,
                overview_module=self._overview_module,
                channel_id=channel_id,
                module_key=self.module_key,
                max_players=self.max_players,
            )
            self._overviews[channel_id] = overview
        return overview

    async def _handle_registration(
        self,
        interaction: discord.Interaction,
        role: discord.Role,
        *,
        response_deferred: bool = False,
    ) -> None:
        """Add, change, or remove the invoking member's registration."""
        guild = interaction.guild
        member = interaction.user
        channel_id = interaction.channel_id
        if (
            guild is None
            or not isinstance(member, discord.Member)
            or channel_id is None
        ):
            return

        if not response_deferred:
            await interaction.response.defer(ephemeral=True)

        lock = self._registration_locks.setdefault(channel_id, asyncio.Lock())
        async with lock:
            accounts = await self.game_accounts.get(guild=guild, member=member.id)
            main_account = next(
                (record.account for record in accounts or () if record.is_main), None
            )
            if main_account is None:
                await send_temporary_followup(
                    interaction,
                    t(interaction, "wz.registration.account.not_linked"),
                    ephemeral=True,
                )
                return
            records = await self.registrations.get(
                guild=guild,
                member=member.id,
                account=main_account,
                channel_id=channel_id,
            )
            current = records[0] if records else None
            if current is not None and current.role == role.id:
                await self._remove_member_registration(
                    interaction,
                    guild,
                    member,
                    role,
                    channel_id,
                    main_account,
                )
                return

            await self._add_member_registration(
                interaction,
                guild,
                member,
                role,
                channel_id,
                main_account,
                current,
            )

    async def _remove_member_registration(
        self,
        interaction: discord.Interaction,
        guild: discord.Guild,
        member: discord.Member,
        role: discord.Role,
        channel_id: int,
        account: str,
    ) -> None:
        if not await self.registrations.remove(
            guild=guild,
            member=member.id,
            account=account,
            channel_id=channel_id,
        ):
            await self._send_registration_error(interaction)
            return

        remaining = await self.registrations.get(
            guild=guild, member=member.id, channel_id=channel_id
        )
        if role.id not in {
            item.role for item in remaining or () if item.role is not None
        }:
            await member.remove_roles(
                role, reason=f"{self.module_key.upper()} deregistration"
            )
        await send_temporary_followup(
            interaction,
            t(
                interaction,
                f"{self.module_key}.overview.registration.remove_registration",
                role_name=role.name,
            ),
            ephemeral=True,
        )
        await self.compose_registration_overview(force=True, channel_id=channel_id)

    async def _add_member_registration(
        self,
        interaction: discord.Interaction,
        guild: discord.Guild,
        member: discord.Member,
        role: discord.Role,
        channel_id: int,
        account: str,
        current: MemberRegistrationRepository._Data | None,
    ) -> None:
        if current is None and self.max_players is not None:
            count = await self.registrations.count(guild=guild, channel_id=channel_id)
            if count >= self.max_players:
                await send_temporary_followup(
                    interaction,
                    t(
                        interaction,
                        f"{self.module_key}.overview.registration.full",
                        max_players=self.max_players,
                    ),
                    ephemeral=True,
                )
                return

        if not await self.registrations.add(
            guild=guild,
            member=member.id,
            role=role.id,
            account=account,
            channel_id=channel_id,
            member_username=member.name,
            member_display_name=member.display_name,
            role_name=role.name,
        ):
            await self._send_registration_error(interaction)
            return

        is_update = current is not None and current.role != role.id
        if current is not None and current.role is not None and current.role != role.id:
            await self._remove_previous_role(guild, member, current.role, channel_id)
        await member.add_roles(role, reason=f"{self.module_key.upper()} registration")
        response_key = "update_registration" if is_update else "new_registration"
        await send_temporary_followup(
            interaction,
            t(
                interaction,
                f"{self.module_key}.overview.registration.{response_key}",
                role_name=role.name,
            ),
            ephemeral=True,
        )
        await self.compose_registration_overview(force=True, channel_id=channel_id)

    async def _remove_previous_role(
        self,
        guild: discord.Guild,
        member: discord.Member,
        role_id: int,
        channel_id: int,
    ) -> None:
        remaining = await self.registrations.get(
            guild=guild, member=member.id, channel_id=channel_id
        )
        if any(item.role == role_id for item in remaining or ()):
            return
        old_role = await fetch_role(guild, role_id)
        if old_role is not None:
            await member.remove_roles(
                old_role,
                reason=f"{self.module_key.upper()} registration update",
            )

    async def export_registration_snapshot(
        self, channel_id: int, event_type: RegistrationEventType
    ) -> bool:
        """Export the current registration snapshot through the shared contract."""
        return await self._registration_snapshot_exporter.export(channel_id, event_type)

    async def sync(self, startup: bool = False) -> bool:
        """Migrate registration schemas to the current version.

        Args:
            startup: Accepted for the shared module contract; snapshots are
                exported only on explicit commands.

        Returns:
            Whether the schema migration succeeded.
        """
        return await self.migrate_schema()

    async def ensure(self) -> bool:
        """Restore overview messages for all configured registration channels.

        Returns:
            Whether every configured overview was synchronized successfully.
        """
        if not await self._overview_module.sync():
            return False
        configurations = await self.registration.get_all(guild=self.guild)
        if not configurations:
            return True
        return all(
            await asyncio.gather(
                *(
                    self.compose_registration_overview(
                        force=True, channel_id=configuration.channel
                    )
                    for configuration in configurations
                    if configuration.channel is not None
                )
            )
        )

    async def on_guild_join(self, guild: discord.Guild) -> bool:
        """Initialize this module when the bot joins its guild."""
        return guild.id == self.guild.id and await self.sync(startup=True)

    async def on_guild_remove(self, guild: discord.Guild) -> bool:
        """Remove managed messages and persisted registration data for a guild."""
        if guild.id != self.guild.id:
            return False
        overviews_removed = await self._overview_module.on_guild_remove(guild)
        data_removed = await self._remove_guild_data(guild)
        return overviews_removed and data_removed

    async def _remove_guild_data(self, guild: discord.Guild) -> bool:
        """Delete all registration-owned guild records through repositories."""
        database = self.database
        if database is None:
            _logger.error(
                "%s Cannot remove registration data without a database.",
                SessionRepository.log_prefix(guild),
            )
            return False
        results = [
            await self.registration_snapshot_messages.remove_guild(guild=guild),
            await self.registration_event_channel.remove(guild=guild),
            await self.registrations.remove(guild=guild),
            await self.roles.remove(guild=guild),
            await self.registration.remove(guild=guild),
            await self.game_accounts.remove_guild(guild=guild),
        ]
        try:
            async with database.async_engine.begin() as connection:
                names = await connection.run_sync(
                    lambda sync: set(inspect(sync).get_table_names())
                )
                for name in (
                    self.registration_event_channel.legacy_table_name,
                    "hs_registration_messages",
                    self.registrations.legacy_table_name,
                    self.roles.legacy_table_name,
                ):
                    if name is None or name not in names:
                        continue

                    def reflect_table(
                        sync: Connection, table_name: str = name
                    ) -> Table:
                        return Table(table_name, MetaData(), autoload_with=sync)

                    table = await connection.run_sync(reflect_table)
                    await connection.execute(
                        delete(table).where(table.c.Guild == guild.id)
                    )
        except SQLAlchemyError:
            results.append(False)
        if not all(results):
            _logger.error(
                "%s Failed to remove registration data for guild.",
                self._overview_module.guild.name,
            )
        return all(results)

    async def on_guild_role_create(self, role: discord.Role) -> bool:
        """Confirm that a newly created role belongs to this module's guild."""
        return role.guild.id == self.guild.id

    async def on_guild_role_update(
        self, before: discord.Role, after: discord.Role
    ) -> bool:
        """Refresh this guild's overview after a role is updated."""
        if before.guild.id != self.guild.id:
            return False
        return await self.compose_registration_overview(force=True)

    async def on_guild_role_delete(self, role: discord.Role) -> bool:
        """Remove a deleted role and its registrations from the guild."""
        if role.guild.id != self.guild.id:
            return False
        if not await self.roles.remove(guild=self.guild, role=role.id):
            return False
        if not await self.registrations.remove(guild=self.guild, role=role.id):
            return False
        return await self.compose_registration_overview(force=True)

    async def on_raw_member_remove(self, payload: events.RawMemberRemoveEvent) -> bool:
        """Remove registrations belonging to a member who left this guild."""
        if payload.guild_id != self.guild.id:
            return False
        if not await self.registrations.remove(
            guild=self.guild, member=payload.user.id
        ):
            return False
        return await self.compose_registration_overview(force=True)

    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> bool:
        """Confirm that a newly created channel belongs to this guild."""
        return channel.guild.id == self.guild.id

    async def on_guild_channel_update(
        self,
        before: discord.abc.GuildChannel,
        after: discord.abc.GuildChannel,
    ) -> bool:
        """Refresh this guild's registration overview after a channel update."""
        if before.guild.id != self.guild.id:
            return False
        return await self.compose_registration_overview(force=True)

    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> bool:
        """Remove configuration and overview data for a deleted channel."""
        if channel.guild.id != self.guild.id:
            return False
        overview_id = self._overview_for(channel.id).overview_id
        overview_records = await self._overview_module.overviews.get_all(
            guild=self.guild
        )
        status = True
        for overview in overview_records:
            if overview.overview_id == overview_id or overview.overview_id.startswith(
                f"{overview_id}-list-"
            ):
                status = (
                    await self._overview_module.delete(overview_id=overview.overview_id)
                    and status
                )
        status = (
            await self.registrations.remove(guild=self.guild, channel_id=channel.id)
            and status
        )
        status = (
            await self.roles.remove(guild=self.guild, channel_id=channel.id) and status
        )
        status = (
            await self.registration.remove(guild=self.guild, channel_id=channel.id)
            and status
        )
        return status

    async def _send_registration_error(self, interaction: discord.Interaction) -> None:
        await send_temporary_followup(
            interaction,
            t(
                interaction,
                f"{self.module_key}.overview.registration.error_registration",
            ),
            ephemeral=True,
        )

    async def migrate_schema(self) -> bool:
        """Ensure shared registration tables exist and migrate their schema."""
        if not self.registration.database.manages_schema:
            return True
        if await self.registration.database.is_alembic_managed():
            return True
        if not await self._ensure_registration_schema():
            return False
        for repository in (
            self.registration,
            self.roles,
            self.registrations,
        ):
            if not await repository.migrate_schema():
                _logger.error(
                    "%s Failed to synchronize %s table %s.",
                    SessionRepository.log_prefix(self.guild),
                    self.module_key.upper(),
                    repository.table_name,
                )
                return False
        if not await self.registration_event_channel.migrate_schema():
            return False
        return True

    async def on_member_update(
        self, before: discord.Member, after: discord.Member
    ) -> bool:
        """Keep manually changed registration roles in sync with stored signups."""
        if before.guild.id != self.guild.id:
            return False
        if not await self.migrate_schema():
            return False

        before_role_ids = {role.id for role in before.roles}
        after_role_ids = {role.id for role in after.roles}
        added_role_ids = after_role_ids - before_role_ids
        removed_role_ids = before_role_ids - after_role_ids
        if not added_role_ids and not removed_role_ids:
            return True

        configured_roles = await self.roles.get(guild=self.guild)
        if not configured_roles:
            return True

        role_channels = {role.role: role.channel_id for role in configured_roles}
        registration_role_ids = set(role_channels)
        added_registration_roles = added_role_ids & registration_role_ids
        removed_registration_roles = removed_role_ids & registration_role_ids
        if not added_registration_roles and not removed_registration_roles:
            return True

        member_registrations = await self.registrations.get(
            guild=self.guild,
            member=after.id,
        )
        tracked_roles = {
            record.role
            for record in member_registrations or ()
            if record.role is not None
        }
        removed_channels = await self._remove_member_role_registrations(
            after,
            removed_registration_roles & tracked_roles,
            role_channels,
        )
        additions_changed, added_channels = await self._add_member_role_registrations(
            after,
            added_registration_roles,
            removed_registration_roles,
            role_channels,
            after_role_ids,
        )
        changed_channels = removed_channels | added_channels
        if removed_channels or additions_changed:
            await self._publish_registration_changes(changed_channels)
        return True

    async def _remove_member_role_registrations(
        self,
        member: discord.Member,
        role_ids: set[int],
        role_channels: dict[int, int],
    ) -> set[int]:
        changed_channels: set[int] = set()
        for role_id in role_ids:
            channel_id = role_channels[role_id]
            if await self.registrations.remove_member_role(
                guild=self.guild,
                member=member.id,
                role=role_id,
                channel_id=channel_id,
            ):
                changed_channels.add(channel_id)
        return changed_channels

    async def _add_member_role_registrations(
        self,
        member: discord.Member,
        role_ids: set[int],
        removed_role_ids: set[int],
        role_channels: dict[int, int],
        member_role_ids: set[int],
    ) -> tuple[bool, set[int]]:
        added_by_channel: dict[int, list[int]] = {}
        for role_id in role_ids:
            added_by_channel.setdefault(role_channels[role_id], []).append(role_id)

        changed = False
        changed_channels: set[int] = set()
        for channel_id, channel_role_ids in added_by_channel.items():
            accounts = await self.game_accounts.get(guild=self.guild, member=member.id)
            main_account = next(
                (record.account for record in accounts or () if record.is_main), None
            )
            if main_account is None:
                continue
            current = await self.registrations.get(
                guild=self.guild,
                member=member.id,
                account=main_account,
                channel_id=channel_id,
            )
            current_registration = current[0] if current else None
            if (
                current_registration is not None
                and current_registration.role not in removed_role_ids
                and current_registration.role in member_role_ids
            ):
                continue

            selected_role_id = min(channel_role_ids)
            selected_role = self.guild.get_role(selected_role_id)
            changed = (
                await self.registrations.add(
                    guild=self.guild,
                    member=member.id,
                    role=selected_role_id,
                    account=main_account,
                    channel_id=channel_id,
                    member_username=member.name,
                    member_display_name=member.display_name,
                    role_name=selected_role.name if selected_role is not None else None,
                )
                or changed
            )
            changed_channels.add(channel_id)
        return changed, changed_channels

    async def _publish_registration_changes(self, channel_ids: set[int]) -> None:
        for channel_id in channel_ids:
            await self.compose_registration_overview(force=True, channel_id=channel_id)

    async def compose_registration_overview(
        self, force: bool = False, channel_id: int | None = None
    ) -> bool:
        """Compose one registration overview or all configured overviews."""
        if channel_id is not None:
            return await self._overview_for(channel_id).compose(force=force)
        configurations = await self.registration.get_all(guild=self.guild)
        if not configurations:
            return False
        results = await asyncio.gather(
            *(
                self._overview_for(configuration.channel).compose(force=force)
                for configuration in configurations
                if configuration.channel is not None
            )
        )
        return all(results)

    async def _ensure_registration_schema(self) -> bool:
        database = self.database
        if database is None:
            _logger.error(
                "%s Cannot create %s schema without a database.",
                SessionRepository.log_prefix(self.guild),
                self.module_key.upper(),
            )
            return False
        for repository in (
            self.registration,
            self.registration_event_channel,
            self.registration_snapshot_messages,
            self.roles,
            self.registrations,
        ):
            execute = getattr(database, "execute", None)
            if execute is None:
                return await database.is_alembic_managed()
            if not await execute(repository.table):
                _logger.error(
                    "%s Failed to create %s table %s.",
                    SessionRepository.log_prefix(self.guild),
                    self.module_key.upper(),
                    repository.table_name,
                )
                return False
        return True
