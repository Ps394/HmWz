"""Destructive Qs operations, restricted to the configured event resources."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import discord

from hmwz.db.errors import DatabaseError
from hmwz.utils.interactions import log_guild
from hmwz.utils.loaders import fetch_message

from .models import Configuration, Phase

if TYPE_CHECKING:
    from .module import QsModule

_logger = logging.getLogger(__name__)


def stop_views(
    module: QsModule, configuration: Configuration, phases: tuple[Phase, ...]
) -> None:
    """Disable all controls for an event before deleting its Discord resources."""
    module.notifications.pending = {
        key
        for key in module.notifications.pending
        if key[0] != configuration.channel_id
    }
    ids = {
        configuration.message_id,
        configuration.ice_planet_boost_message_id,
    }
    ids.update(phase.message_id for phase in phases)
    for message_id in ids:
        module.resources.stop_view(message_id)


async def remove_event(module: QsModule, channel_id: int) -> bool:
    """Delete managed threads, overview messages and data, preserving the main channel."""
    async with module.publisher.lock(channel_id):
        configuration = await module.qs.get(module.guild.id, channel_id)
        if configuration is None:
            return True
        phases = await module.qs.phases(module.guild.id, channel_id)
        if not await module.qs.set_state(module.guild.id, channel_id, "removing"):
            return False
        stop_views(module, configuration, phases)
        module.resources.forget_prefix(f"qs:{module.guild.id}:{channel_id}:")
        try:
            for phase in phases:

                async def clear_thread_id(
                    phase_index: int = phase.index,
                ) -> bool:
                    return await module.qs.clear_thread(
                        module.guild.id, channel_id, phase_index
                    )

                if not await module.resources.delete_managed_thread(
                    key=f"qs:{module.guild.id}:{channel_id}:phase-{phase.index}:thread",
                    guild=module.guild,
                    thread_id=phase.thread_id,
                    clear_id=clear_thread_id,
                    reason="Qs tool removal",
                ):
                    return False
            for kind, thread_id in (
                ("mission", configuration.mission_thread_id),
                ("ice_planet_boost", configuration.ice_planet_boost_thread_id),
            ):
                async def clear_auxiliary_thread_id(
                    auxiliary_kind: str = kind,
                ) -> bool:
                    return await module.qs.save_auxiliary_thread(
                        module.guild.id, channel_id, auxiliary_kind, None
                    )

                if not await module.resources.delete_managed_thread(
                    key=f"qs:{module.guild.id}:{channel_id}:{kind}:thread",
                    guild=module.guild,
                    thread_id=thread_id,
                    clear_id=clear_auxiliary_thread_id,
                    reason="Qs tool removal",
                ):
                    return False
            channel = module.guild.get_channel(channel_id)
            if isinstance(channel, discord.TextChannel):
                for message_id in (
                    configuration.message_id,
                    configuration.bases_message_id,
                ):
                    if message_id is None:
                        continue
                    if message_id == configuration.message_id:
                        key = f"qs:{module.guild.id}:{channel_id}:overview"

                        async def clear_message_id(
                            persisted_id: int | None,
                        ) -> bool:
                            return await module.qs.save_overview_message(
                                module.guild.id, channel_id, persisted_id
                            )
                    else:
                        key = f"qs:{module.guild.id}:{channel_id}:bases"

                        async def clear_message_id(
                            persisted_id: int | None,
                        ) -> bool:
                            return await module.qs.save_bases_message(
                                module.guild.id, channel_id, persisted_id
                            )

                    if not await module.resources.delete_managed_message(
                        key=key,
                        target=channel,
                        message_id=message_id,
                        write_id=clear_message_id,
                        load=fetch_message,
                    ):
                        return False
            elif channel is not None:
                raise RuntimeError("Qs main channel is not a text channel.")
            return await module.qs.remove(module.guild.id, channel_id)
        except (discord.HTTPException, DatabaseError, RuntimeError):
            _logger.exception(
                "%s Qs removal failed; retry removal to finish.",
                log_guild(module.guild),
            )
            return False


async def reset_event(
    module: QsModule,
    channel_id: int,
    *,
    date: str,
    timezone: str,
    starts: tuple[int, ...],
    eruption_start: int,
    durations: tuple[int, ...],
) -> bool:
    """Purge all event-channel messages and atomically start a fresh cycle."""
    async with module.publisher.lock(channel_id):
        configuration = await module.qs.get(module.guild.id, channel_id)
        channel = module.guild.get_channel(channel_id)
        if (
            configuration is None
            or configuration.state == "removing"
            or not isinstance(channel, discord.TextChannel)
        ):
            _logger.warning(
                "%s Qs reset requires a configured text channel.",
                log_guild(module.guild),
            )
            return False
        phases = await module.qs.phases(module.guild.id, channel_id)
        if not await module.qs.set_state(module.guild.id, channel_id, "resetting"):
            return False
        stop_views(module, configuration, phases)
        module.resources.forget_prefix(f"qs:{module.guild.id}:{channel_id}:")
        try:
            for phase in phases:
                await module.resources.purge_managed_thread(
                    module.guild,
                    phase.thread_id,
                    parent_id=channel_id,
                    reason="Qs cycle reset",
                )
            for thread_id in (
                configuration.mission_thread_id,
                configuration.ice_planet_boost_thread_id,
            ):
                await module.resources.purge_managed_thread(
                    module.guild,
                    thread_id,
                    parent_id=channel_id,
                    reason="Qs cycle reset",
                )
            await module.resources.purge_channel(channel, reason="Qs cycle reset")
            await module.qs.configure(
                module.guild.id,
                channel_id,
                configuration.role_id,
                date,
                timezone,
                starts,
                eruption_start=eruption_start,
                durations=durations,
                reset=True,
            )
            if not await module.publisher.refresh(channel_id):
                return False
            return await module.publisher.ping_auxiliary_threads(channel_id)
        except (discord.HTTPException, DatabaseError, RuntimeError):
            _logger.exception(
                "%s Qs reset failed; retry reset to finish.", log_guild(module.guild)
            )
            return False
