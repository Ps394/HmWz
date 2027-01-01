"""Domain content coordination for Qs overview, listing and phase messages."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

import discord

from hmwz.client.resources import MessageSpec, ThreadSpec
from hmwz.db.errors import DatabaseError
from hmwz.i18n import t
from hmwz.utils.interactions import log_guild
from hmwz.utils.loaders import fetch_message
from .models import Configuration, Phase
from .overview import (
    OverviewView,
    bases_embeds,
    ice_planet_boost_embeds,
    overview_embed,
)
from .phases.embeds import phase_title
from .phases.publishing import publish_phase

if TYPE_CHECKING:
    from .module import QsModule

_logger = logging.getLogger(__name__)


class QsPublisher:
    """Compose Qs content and batch refreshes; delegate resource lifecycle centrally."""

    def __init__(self, module: QsModule) -> None:
        self.module = module
        self.pending_updates: dict[
            int, tuple[set[int], set[int], asyncio.Task[bool]]
        ] = {}
        self.update_tasks: set[asyncio.Task[bool]] = set()

    def lock(self, channel_id: int) -> asyncio.Lock:
        """Return the client-owned lock for one Qs publishing scope."""
        return self.module.resources.lock(
            f"qs:{self.module.guild.id}:{channel_id}:publisher"
        )

    @property
    def views(self) -> dict[int, discord.ui.View]:
        """Expose centrally managed views to Qs interaction handlers."""
        return self.module.resources.views

    def queue_update(
        self, channel_id: int, phase_index: int, *, bases: bool = False
    ) -> asyncio.Task[bool]:
        """Merge mutations into a bounded 250 ms channel update window."""
        pending = self.pending_updates.get(channel_id)
        if pending is None:
            signups: set[int] = set()
            reports: set[int] = set()
            task = asyncio.create_task(self._flush_update(channel_id, signups, reports))
            self.update_tasks.add(task)
            task.add_done_callback(self.update_tasks.discard)
            pending = (signups, reports, task)
            self.pending_updates[channel_id] = pending
        if bases:
            pending[1].add(phase_index)
        else:
            pending[0].add(phase_index)
        return pending[2]

    async def _flush_update(
        self, channel_id: int, signups: set[int], reports: set[int]
    ) -> bool:
        """Publish a batch under the channel lock using current persisted data."""
        await asyncio.sleep(0.25)
        async with self.lock(channel_id):
            self.pending_updates.pop(channel_id, None)
            return await self.refresh(
                channel_id, signup_phases=signups, base_phases=reports
            )

    async def message(
        self,
        target: discord.TextChannel | discord.Thread,
        message_id: int | None,
        key: str,
        write_id: Callable[[int | None], Awaitable[bool]],
        *,
        embeds: list[discord.Embed],
        view: discord.ui.View | None = None,
    ) -> discord.Message:
        """Publish one persistent message through the client resource service."""
        result = await self.module.resources.publish_message(
            key=key,
            target=target,
            message_id=message_id,
            spec=MessageSpec(
                embeds=embeds,
                view=view,
                allowed_mentions=discord.AllowedMentions.none(),
                clear_view=True,
            ),
            write_id=write_id,
            load=fetch_message,
        )
        if message_id is not None and message_id != result.id:
            self.module.resources.stop_view(message_id)
        return result

    async def refresh(
        self,
        channel_id: int,
        *,
        signup_phases: set[int] | None = None,
        base_phases: set[int] | None = None,
        ice_boost: bool = False,
    ) -> bool:
        """Restore everything or patch only messages affected by a mutation batch."""
        module = self.module
        guild = module.guild
        full = signup_phases is None and base_phases is None
        try:
            configuration = await module.qs.get(guild.id, channel_id)
            channel = guild.get_channel(channel_id)
            if (
                configuration is None
                or configuration.state != "active"
                or not isinstance(channel, discord.TextChannel)
            ):
                _logger.warning(
                    "%s Cannot restore Qs channel %s.", log_guild(guild), channel_id
                )
                return False
            timezone = await module.client.get_guild_timezone(guild.id)
            phases = await module.qs.phases(guild.id, channel_id)
            reports = await module.qs.reports(guild.id, channel_id)
            signups = {
                phase.index: await module.qs.member_signups(
                    guild.id, channel_id, phase.index
                )
                for phase in phases
            }
            members = {
                phase.index: tuple(signup.member_id for signup in signups[phase.index])
                for phase in phases
            }
            for phase in phases:
                signup_changed = full or phase.index in (signup_phases or set())
                bases_changed = full or phase.index in (base_phases or set())
                if not signup_changed and not bases_changed:
                    continue
                if not await publish_phase(
                    module,
                    channel,
                    phase,
                    timezone,
                    reports=reports,
                    signups=signups,
                    signup_changed=signup_changed,
                    bases_changed=bases_changed,
                ):
                    return False
            phases = await module.qs.phases(guild.id, channel_id)
            if full or ice_boost:
                await self._publish_auxiliary_threads(channel, configuration, full=full)
                refreshed_configuration = await module.qs.get(guild.id, channel_id)
                if refreshed_configuration is not None:
                    configuration = refreshed_configuration
            await self.message(
                channel,
                configuration.message_id,
                key=f"qs:{guild.id}:{channel_id}:overview",
                write_id=lambda message_id: module.qs.save_overview_message(
                    guild.id, channel_id, message_id
                ),
                embeds=[
                    overview_embed(guild, configuration, phases, members, len(reports))
                ],
                view=OverviewView(module, channel_id, phases),
            )
            if not full and not base_phases:
                return await self._delete_thread_creation_messages(
                    channel, phases, timezone
                )
            await self.message(
                channel,
                configuration.bases_message_id,
                key=f"qs:{guild.id}:{channel_id}:bases",
                write_id=lambda message_id: module.qs.save_bases_message(
                    guild.id, channel_id, message_id
                ),
                embeds=bases_embeds(guild, reports),
            )
            return await self._delete_thread_creation_messages(
                channel, phases, timezone
            )
        except (discord.HTTPException, DatabaseError, RuntimeError):
            _logger.exception(
                "%s Failed to restore Qs channel %s.", log_guild(guild), channel_id
            )
            return False

    async def _publish_auxiliary_threads(
        self,
        channel: discord.TextChannel,
        configuration: Configuration,
        *,
        full: bool,
    ) -> None:
        """Create, refresh or remove the event's optional managed threads."""
        mission_enabled = bool(getattr(configuration, "mission_enabled"))
        mission_thread_id = getattr(configuration, "mission_thread_id")
        boost_enabled = bool(getattr(configuration, "ice_planet_boost_enabled"))
        boost_thread_id = getattr(configuration, "ice_planet_boost_thread_id")
        if not mission_enabled:
            if not await self._delete_auxiliary_thread(
                channel,
                "mission",
                mission_thread_id,
                reason="Qs mission thread disabled",
            ):
                raise RuntimeError("Failed to disable the Qs mission thread.")
        elif full:
            mission_thread = await self._ensure_auxiliary_thread(
                channel,
                "mission",
                mission_thread_id,
                locked=False,
            )
            if mission_thread.id != mission_thread_id:
                await self.module.pings.ping_auxiliary_thread(
                    channel.id, mission_thread
                )
        if not boost_enabled:
            if not await self._delete_auxiliary_thread(
                channel,
                "ice_planet_boost",
                boost_thread_id,
                reason="Qs ice-planet boost thread disabled",
            ):
                raise RuntimeError("Failed to disable the Qs boost thread.")
            return
        boost_thread = await self._ensure_auxiliary_thread(
            channel,
            "ice_planet_boost",
            boost_thread_id,
            locked=True,
        )
        if boost_thread.id != boost_thread_id:
            await self.module.pings.ping_auxiliary_thread(channel.id, boost_thread)
        participants = await self.module.qs.boost_participants(
            self.module.guild.id, channel.id
        )
        await self.message(
            boost_thread,
            getattr(configuration, "ice_planet_boost_message_id"),
            key=(
                f"qs:{self.module.guild.id}:{channel.id}:"
                "ice-planet-boost:overview"
            ),
            write_id=lambda message_id: (
                self.module.qs.save_ice_planet_boost_message(
                    self.module.guild.id, channel.id, message_id
                )
            ),
            embeds=ice_planet_boost_embeds(self.module.guild, participants),
        )

    async def ping_auxiliary_threads(
        self, channel_id: int, *, exclude: set[int] | None = None
    ) -> bool:
        """Ping the role once in every enabled auxiliary thread after a reset."""
        configuration = await self.module.qs.get(self.module.guild.id, channel_id)
        if configuration is None:
            return False
        success = True
        for thread_id in (
            configuration.mission_thread_id
            if configuration.mission_enabled
            else None,
            configuration.ice_planet_boost_thread_id
            if configuration.ice_planet_boost_enabled
            else None,
        ):
            if thread_id is None or thread_id in (exclude or set()):
                continue
            thread = await self.module.resources.open_thread(
                self.module.guild, thread_id, parent_id=channel_id
            )
            if thread is not None and not await self.module.pings.ping_auxiliary_thread(
                channel_id, thread
            ):
                success = False
        return success

    async def _ensure_auxiliary_thread(
        self,
        channel: discord.TextChannel,
        kind: str,
        thread_id: int | None,
        *,
        locked: bool,
    ) -> discord.Thread:
        """Ensure one localized optional QS thread exists."""
        module = self.module
        title = t(
            module.guild,
            "qs.event.mission_thread"
            if kind == "mission"
            else "qs.event.ice_planet_boost_thread",
        )

        async def write_id(value: int) -> bool:
            return await module.qs.save_auxiliary_thread(
                module.guild.id, channel.id, kind, value
            )

        async def clear_id() -> bool:
            return await module.qs.save_auxiliary_thread(
                module.guild.id, channel.id, kind, None
            )

        async def restore_content(_thread: discord.Thread) -> None:
            async with module.publisher.lock(channel.id):
                if not await module.publisher.refresh(channel.id):
                    raise RuntimeError(
                        "Failed to republish restored Qs auxiliary thread content."
                    )

        return await module.resources.ensure_thread(
            key=f"qs:{module.guild.id}:{channel.id}:{kind}:thread",
            thread_id=thread_id,
            spec=ThreadSpec(name=title, parent=channel, locked=locked),
            write_id=write_id,
            clear_id=clear_id,
            after_restore=restore_content,
        )

    async def _delete_auxiliary_thread(
        self,
        channel: discord.TextChannel,
        kind: str,
        thread_id: int | None,
        *,
        reason: str,
    ) -> bool:
        """Delete one disabled optional thread and forget its identifiers."""
        return await self.module.resources.delete_managed_thread(
            key=f"qs:{self.module.guild.id}:{channel.id}:{kind}:thread",
            guild=self.module.guild,
            thread_id=thread_id,
            clear_id=lambda: self.module.qs.save_auxiliary_thread(
                self.module.guild.id, channel.id, kind, None
            ),
            reason=reason,
        )

    async def _delete_thread_creation_messages(
        self,
        channel: discord.TextChannel,
        phases: tuple[Phase, ...],
        timezone: str,
    ) -> bool:
        """Delete recent bot-generated notices for the configured Qs threads."""
        module = self.module
        bot_user = module.client.user
        if bot_user is None:
            _logger.warning(
                "%s Cannot identify Qs thread creation notices without the bot user.",
                log_guild(module.guild),
            )
            return False
        titles = {phase_title(module.guild, phase, timezone) for phase in phases}
        titles.update(
            {
                t(module.guild, "qs.event.mission_thread"),
                t(module.guild, "qs.event.ice_planet_boost_thread"),
            }
        )
        return await module.resources.delete_thread_creation_notices(
            channel,
            titles=titles,
            bot_id=bot_user.id,
        )
