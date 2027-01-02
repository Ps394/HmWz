from __future__ import annotations

import asyncio
import logging
from decimal import Decimal

import discord
from sqlalchemy.exc import SQLAlchemyError

from hmwz.db.errors import DatabaseError
from hmwz.db.runtime import DatabaseBackend
from hmwz.db.session import transaction
from hmwz.client.resources import MessageSpec, resources_for
from hmwz.ui.messages import edit_interaction_response, send_initial_response
from hmwz.i18n import t
from hmwz.modules.module import Module
from hmwz.modules.protocols import (
    ApplicationContext,
    ChannelModuleProtocol,
    ContentModuleProtocol,
    GuildModuleProtocol,
)
from hmwz.client.snapshots.repositories import SnapshotRepository

from .overview import DonationOverview
from .confirmation import DonationConfirmationView
from hmwz.ui.messages import send_temporary_response as _send_temporary_response
from hmwz.ui.messages import delete_temporary_message
from .models import DonationType
from .repositories import FsRepository
from .snapshot import FsSnapshotExporter
from .type.credit import service as credit_service
from .views import DonationOverviewView

_logger = logging.getLogger(__name__)


class FsModule(
    Module, ContentModuleProtocol, ChannelModuleProtocol, GuildModuleProtocol
):
    """Guild-scoped donation tracking with channel-specific summaries."""

    module_key: str = "fs"

    def __init__(self, guild: discord.Guild, client: ApplicationContext) -> None:
        super().__init__(guild, client)
        if not isinstance(self.database, DatabaseBackend):
            raise RuntimeError("FS module requires a database.")
        self.donations = FsRepository(self.database)
        self.snapshot_repository = SnapshotRepository(self.database)
        self._snapshot_exporter = FsSnapshotExporter(
            guild=guild,
            donations=self.donations,
            snapshot_repository=self.snapshot_repository,
        )
        self._cycle_locks: dict[int, asyncio.Lock] = {}
        self._pending_donations: dict[int, DonationConfirmationView] = {}
        self._confirmation_locks: dict[int, asyncio.Lock] = {}

    async def clear_fs_credit_confirmation(self, owner_id: int) -> None:
        """Invalidate and remove this user's previous unconfirmed fs."""
        async with self._confirmation_locks.setdefault(owner_id, asyncio.Lock()):
            previous = self._pending_donations.pop(owner_id, None)
            if previous is not None:
                previous.stop()
                await delete_temporary_message(previous.message)

    async def show_fs_credit_confirmation(
        self,
        interaction: discord.Interaction,
        view: DonationConfirmationView,
        content: str,
        *,
        replace_prompt: bool = False,
    ) -> None:
        """Replace any pending donation with a single active confirmation."""
        async with self._confirmation_locks.setdefault(view.owner_id, asyncio.Lock()):
            previous = self._pending_donations.pop(view.owner_id, None)
            if previous is not None:
                previous.stop()
                await delete_temporary_message(previous.message)
            if replace_prompt:
                await edit_interaction_response(
                    interaction, content=content, view=view
                )
                view.message = interaction.message
            else:
                await send_initial_response(
                    interaction, content, view=view, ephemeral=True
                )
                view.message = await interaction.original_response()
            self._pending_donations[view.owner_id] = view

    async def sync(self, startup: bool = False) -> bool:
        """Ensure the donation schema exists."""
        if await self.donations.database.is_alembic_managed():
            return True
        if not self.donations.database.manages_schema:
            return True
        return all(
            (
                await self.donations.ensure_schema(),
                await self.snapshot_repository.ensure_schema(),
            )
        )

    async def ensure(self) -> bool:
        """Refresh configured overviews and register their persistent views."""
        channels = await self.donations.get_channels(guild=self.guild)
        if not channels:
            return True
        results = [await self.compose_overview(channel_id) for channel_id in channels]
        return all(results)

    async def configure_donation(
        self,
        channel_id: int,
        *,
        title: str,
        description: str,
        donation_type: DonationType,
        recent_limit: int = 20,
        show_ranking: bool = False,
        show_donations: bool = True,
        donations_enabled: bool = True,
        export_channel_id: int | None = None,
        ranking_channel_id: int | None = None,
    ) -> bool:
        """Persist the channel's single-unit donation setup and publish it."""
        async with self._cycle_lock(channel_id):
            timezone_name = await self.client.get_guild_timezone(self.guild.id)
            history_units = await self.donations.get_history_units(
                guild=self.guild, channel_id=channel_id
            )
            if history_units is None or (
                history_units and set(history_units) != {donation_type.unit}
            ):
                _logger.error(
                    "%s Cannot change donation unit for channel %s because history "
                    "already contains donations with another unit.",
                    self.guild.name,
                    channel_id,
                )
                return False
            current = await self.donations.get_channel(
                guild=self.guild, channel_id=channel_id
            )
            if (
                current is not None
                and (current.ranking_channel_id or channel_id)
                != (ranking_channel_id or channel_id)
                and not await self._clear_ranking_message(
                    channel_id,
                    current.ranking_message_id,
                    ranking_channel_id=current.ranking_channel_id,
                )
            ):
                return False
            database = self.database
            if database is None:
                _logger.error("%s Donation module has no database.", self.guild.name)
                return False
            try:
                if getattr(database, "session_factory", None) is not None:
                    context = transaction(database.session_factory)
                else:
                    context = getattr(database, "transaction")()
                async with context as connection:
                    configured = await self.donations.configure_channel(
                        connection=connection,
                        guild=self.guild,
                        channel_id=channel_id,
                        title=title,
                        description=description,
                        recent_limit=recent_limit,
                        show_ranking=show_ranking,
                        timezone_name=timezone_name,
                        show_donations=show_donations,
                        donations_enabled=donations_enabled,
                        export_channel_id=export_channel_id,
                        ranking_channel_id=ranking_channel_id,
                    )
                    if not configured:
                        raise RuntimeError("Failed to configure donation channel.")
                    configured_type = await self.donations.configure_type(
                        connection=connection,
                        guild=self.guild,
                        channel_id=channel_id,
                        donation_type=donation_type,
                    )
                    if not configured_type:
                        raise RuntimeError("Failed to configure donation type.")
            except (DatabaseError, SQLAlchemyError, RuntimeError):
                _logger.exception(
                    "%s Failed to configure donation channel %s.",
                    self.guild.name,
                    channel_id,
                )
                return False
        return await self.compose_overview(channel_id)

    async def remove_channel(self, channel_id: int) -> bool:
        """Remove a channel's setup, messages, and donation history."""
        return await self._remove_channel(channel_id)

    async def delete_channel(self, channel_id: int) -> bool:
        """Permanently remove a channel's setup, messages, and donation history."""
        return await self._remove_channel(channel_id)

    async def _remove_channel(self, channel_id: int) -> bool:
        configuration = await self.donations.get_channel(
            guild=self.guild, channel_id=channel_id
        )
        if configuration is None:
            return False
        channel = self.guild.get_channel(channel_id)
        ranking_channel = (
            self.guild.get_channel(configuration.ranking_channel_id)
            if configuration.ranking_channel_id is not None
            else channel
        )
        local_message_ids = (
            configuration.overview_message_id,
            configuration.history_message_id,
        )
        local_ranking_message_id = (
            configuration.ranking_message_id
            if configuration.ranking_channel_id is None
            else None
        )
        if any(
            message_id is not None
            for message_id in (*local_message_ids, local_ranking_message_id)
        ) and not isinstance(channel, discord.TextChannel):
            _logger.error(
                "%s Cannot remove donation messages because channel %s is unavailable.",
                self.guild.name,
                channel_id,
            )
            return False

        if not await self.donations.delete_channel(
            guild=self.guild, channel_id=channel_id
        ):
            return False

        success = True
        deletions = (
            (channel, configuration.overview_message_id),
            (ranking_channel, configuration.ranking_message_id),
            (channel, configuration.history_message_id),
        )
        for key, target, message_id in (
            (
                f"fs:{self.guild.id}:{channel_id}:overview",
                channel,
                deletions[0][1],
            ),
            (
                f"fs:{self.guild.id}:{channel_id}:ranking",
                ranking_channel,
                deletions[1][1],
            ),
            (
                f"fs:{self.guild.id}:{channel_id}:history",
                channel,
                deletions[2][1],
            ),
        ):
            if message_id is None or not isinstance(target, discord.TextChannel):
                continue
            try:
                if not await resources_for(self).delete_message(
                    key=key, target=target, message_id=message_id
                ):
                    success = False
            except discord.HTTPException:
                _logger.exception(
                    "%s Failed to remove donation message %s in channel %s.",
                    self.guild.name,
                    message_id,
                    target.id,
                )
                success = False
        return success

    async def start_donation(
        self,
        interaction: discord.Interaction,
        channel_id: int,
    ) -> None:
        """Start a configured donation flow."""
        await self.clear_fs_credit_confirmation(interaction.user.id)
        if channel_id not in await self.donations.get_channels(guild=self.guild):
            await _send_temporary_response(
                interaction, t(interaction, "fs.error.not_configured")
            )
            return
        configuration = await self.donations.get_channel(
            guild=self.guild, channel_id=channel_id
        )
        if configuration is None:
            await _send_temporary_response(
                interaction, t(interaction, "fs.error.not_configured")
            )
            return
        if not configuration.donations_enabled:
            await _send_temporary_response(
                interaction, t(interaction, "fs.error.stopped")
            )
            return
        donation_type = await self.donations.get_type(
            guild=self.guild, channel_id=channel_id
        )
        if donation_type is None:
            await _send_temporary_response(
                interaction, t(interaction, "fs.error.not_configured")
            )
            return
        await credit_service.start_donation(
            self,
            interaction,
            channel_id,
            donation_type,
        )

    async def record_donation(
        self,
        interaction: discord.Interaction,
        channel_id: int,
        donation_type: DonationType,
        amount: Decimal,
        *,
        expected_cycle: int | None = None,
    ) -> tuple[bool, bool]:
        """Delegate credit validation and recording to the credit workflow."""
        return await credit_service.record_donation(
            self,
            interaction,
            channel_id,
            donation_type,
            amount,
            expected_cycle=expected_cycle,
        )

    async def reset_cycle(
        self,
        channel_id: int,
    ) -> tuple[bool, bool, bool]:
        """Export all history and reset the cycle before refreshing messages."""
        async with self._cycle_lock(channel_id):
            if not await self.export_current_cycle(channel_id):
                return False, False, True
            if not await self.donations.reset_cycle(
                guild=self.guild,
                channel_id=channel_id,
            ):
                return False, False, False
        return True, await self.compose_overview(channel_id), False

    async def export_current_cycle(self, channel_id: int) -> bool:
        """Export the all-time donation history when a destination is set."""
        return await self._snapshot_exporter.export(channel_id, "cycle-reset")

    async def export_donation_snapshot(self, channel_id: int) -> bool:
        """Export the all-time history on request without changing any donations."""
        donation_type = await self.donations.get_type(
            guild=self.guild, channel_id=channel_id
        )
        if donation_type is None:
            return False
        async with self._cycle_lock(channel_id):
            return await self._snapshot_exporter.export(channel_id, "credit-donation")

    def _cycle_lock(self, channel_id: int) -> asyncio.Lock:
        """Return the lock protecting donation writes and cycle resets."""
        return self._cycle_locks.setdefault(channel_id, asyncio.Lock())

    async def compose_overview(self, channel_id: int) -> bool:
        """Create or update the overview and ranking messages in a channel."""
        configuration = await self.donations.get_channel(
            guild=self.guild, channel_id=channel_id
        )
        donation_type = await self.donations.get_type(
            guild=self.guild, channel_id=channel_id
        )
        if configuration is None or donation_type is None:
            return False

        channel = self.guild.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel):
            _logger.error(
                "%s Donation channel %s is unavailable or is not a text channel.",
                self.guild.name,
                channel_id,
            )
            return False

        donations = await self.donations.get_donations(
            guild=self.guild,
            channel_id=channel_id,
            limit=None,
            cycle=configuration.current_cycle,
        )
        ranking = (
            await self.donations.get_ranking(
                guild=self.guild,
                channel_id=channel_id,
                unit=donation_type.unit,
            )
            if configuration.show_ranking
            else ()
        )
        summary = await self.donations.get_summary(
            guild=self.guild,
            channel_id=channel_id,
            cycle=configuration.current_cycle,
        )
        if summary is None:
            return False
        overview_embed = DonationOverview.create_embed(
            self.guild,
            configuration,
            donations_enabled=configuration.donations_enabled,
        )
        stored_view = (
            self.resources.views.get(configuration.overview_message_id)
            if configuration.overview_message_id is not None
            else None
        )
        view = (
            stored_view
            if isinstance(stored_view, DonationOverviewView)
            and not stored_view.is_finished()
            else None
        )
        if (
            view is None
            or view.donation_type != donation_type
            or view.donations_enabled != configuration.donations_enabled
        ):
            view = DonationOverviewView(
                self,
                channel_id,
                donation_type,
                donations_enabled=configuration.donations_enabled,
            )
        overview_ok = await self._sync_message(
            channel=channel,
            channel_id=channel_id,
            message_id=configuration.overview_message_id,
            embed=overview_embed,
            view=view,
        )
        if configuration.show_ranking:
            ranking_channel: discord.abc.GuildChannel | None = channel
            if configuration.ranking_channel_id is not None:
                ranking_channel = self.guild.get_channel(
                    configuration.ranking_channel_id
                )
            if not isinstance(ranking_channel, discord.TextChannel):
                _logger.error(
                    "%s Donation ranking channel %s is unavailable or is not a "
                    "text channel.",
                    self.guild.name,
                    configuration.ranking_channel_id,
                )
                ranking_ok = False
            else:
                ranking_embed = DonationOverview.create_ranking_embed(
                    self.guild,
                    donation_type,
                    ranking,
                    donation_title=configuration.title,
                )
                ranking_ok = await self._sync_message(
                    channel=ranking_channel,
                    channel_id=channel_id,
                    message_id=configuration.ranking_message_id,
                    embed=ranking_embed,
                    ranking=True,
                )
        else:
            ranking_ok = await self._clear_ranking_message(
                channel_id,
                configuration.ranking_message_id,
                ranking_channel_id=configuration.ranking_channel_id,
            )
        if configuration.show_donations:
            history_embed = DonationOverview.create_history_embed(
                self.guild,
                donation_type,
                donations,
                summary,
            )
            history_ok = await self._sync_message(
                channel=channel,
                channel_id=channel_id,
                message_id=configuration.history_message_id,
                embed=history_embed,
                history=True,
            )
        else:
            history_ok = await self._clear_history_message(
                channel_id, configuration.history_message_id
            )
        return overview_ok and ranking_ok and history_ok

    async def _sync_message(
        self,
        *,
        channel: discord.TextChannel,
        channel_id: int,
        message_id: int | None,
        embed: discord.Embed,
        view: discord.ui.View | None = None,
        ranking: bool = False,
        history: bool = False,
    ) -> bool:
        """Create or update one persistent message and store its identifier."""
        resource_kind = "ranking" if ranking else "history" if history else "overview"
        guild_id = getattr(self.guild, "id", 0)

        async def write_message_id(persisted_id: int | None) -> bool:
            return await self.donations.set_message(
                guild=self.guild,
                channel_id=channel_id,
                message_id=persisted_id,
                ranking=ranking,
                history=history,
            )

        try:
            await resources_for(self).publish_message(
                key=f"fs:{guild_id}:{channel_id}:{resource_kind}",
                target=channel,
                message_id=message_id,
                spec=MessageSpec(embed=embed, view=view),
                write_id=write_message_id,
            )
            return True
        except (discord.HTTPException, RuntimeError):
            _logger.exception(
                "%s Failed to publish donation message in channel %s.",
                self.guild.name,
                channel_id,
            )
            return False

    async def on_guild_join(self, guild: discord.Guild) -> bool:
        """Initialize this guild's persisted donation schema."""
        return guild.id == self.guild.id and await self.sync(startup=True)

    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> bool:
        """Confirm that a new channel belongs to this module's guild."""
        return channel.guild.id == self.guild.id

    async def on_guild_channel_update(
        self, before: discord.abc.GuildChannel, after: discord.abc.GuildChannel
    ) -> bool:
        """Confirm that an updated channel belongs to this module's guild."""
        return after.guild.id == self.guild.id

    async def on_guild_remove(self, guild: discord.Guild) -> bool:
        """Remove donation data when the bot leaves this guild."""
        if guild.id != self.guild.id:
            return False
        return await self.donations.remove_guild(guild=guild)

    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> bool:
        """Remove the channel setup and detach rankings when a channel is deleted."""
        if channel.guild.id != self.guild.id:
            return False
        configuration = await self.donations.get_channel(
            guild=self.guild, channel_id=channel.id
        )
        if not await self.donations.remove_channel(
            guild=self.guild, channel_id=channel.id
        ):
            return False
        ranking_removed = True
        if (
            configuration is not None
            and configuration.ranking_channel_id is not None
            and configuration.ranking_channel_id != channel.id
            and configuration.ranking_message_id is not None
        ):
            ranking_channel = self.guild.get_channel(configuration.ranking_channel_id)
            if not isinstance(ranking_channel, discord.TextChannel):
                _logger.error(
                    "%s Cannot remove donation ranking in unavailable channel %s.",
                    self.guild.name,
                    configuration.ranking_channel_id,
                )
                ranking_removed = False
            else:
                try:
                    ranking_removed = await resources_for(self).delete_message(
                        key=f"fs:{self.guild.id}:{channel.id}:ranking",
                        target=ranking_channel,
                        message_id=configuration.ranking_message_id,
                    )
                except discord.HTTPException:
                    _logger.exception(
                        "%s Failed to remove donation ranking in channel %s.",
                        self.guild.name,
                        configuration.ranking_channel_id,
                    )
                    ranking_removed = False
        affected = await self.donations.clear_ranking_channel(
            guild=self.guild, ranking_channel_id=channel.id
        )
        if affected is None:
            return False
        results = [await self.compose_overview(channel_id) for channel_id in affected]
        return ranking_removed and all(results)

    async def _clear_ranking_message(
        self,
        channel_id: int,
        message_id: int | None,
        *,
        ranking_channel_id: int | None = None,
    ) -> bool:
        """Delete the old ranking before a recreated overview to retain ordering."""
        if message_id is None:
            return True
        channel = self.guild.get_channel(ranking_channel_id or channel_id)
        if not isinstance(channel, discord.TextChannel):
            return False

        async def clear_message_id(persisted_id: int | None) -> bool:
            return await self.donations.set_message(
                guild=self.guild,
                channel_id=channel_id,
                message_id=persisted_id,
                ranking=True,
            )

        return await resources_for(self).delete_managed_message(
            key=f"fs:{self.guild.id}:{channel_id}:ranking",
            target=channel,
            message_id=message_id,
            write_id=clear_message_id,
        )

    async def _clear_history_message(
        self, channel_id: int, message_id: int | None
    ) -> bool:
        """Delete and forget the optional public donation history message."""
        if message_id is None:
            return True
        channel = self.guild.get_channel(channel_id)
        if not isinstance(channel, discord.TextChannel):
            return False

        async def clear_message_id(persisted_id: int | None) -> bool:
            return await self.donations.set_message(
                guild=self.guild,
                channel_id=channel_id,
                message_id=persisted_id,
                history=True,
            )

        return await resources_for(self).delete_managed_message(
            key=f"fs:{self.guild.id}:{channel_id}:history",
            target=channel,
            message_id=message_id,
            write_id=clear_message_id,
        )
