"""Phase threads and the messages published inside them."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING

import discord

from hmwz.client.resources import ThreadSpec

from ..models import BaseReport, MemberSignup, Phase
from .embeds import participants_embed, phase_embed, phase_title
from .views import PhaseView

if TYPE_CHECKING:
    from ..module import QsModule


async def ensure_thread(
    module: QsModule, channel: discord.TextChannel, phase: Phase, timezone: str
) -> discord.Thread:
    """Reuse the saved phase thread, renaming or unarchiving it, or create one."""
    title = phase_title(module.guild, phase, timezone)

    async def write_thread_id(thread_id: int) -> bool:
        return await module.qs.save_thread(
            module.guild.id, channel.id, phase.index, thread_id, None
        )

    async def clear_thread_id() -> bool:
        return await module.qs.clear_thread(module.guild.id, channel.id, phase.index)

    async def restore_content(_thread: discord.Thread) -> None:
        async with module.publisher.lock(channel.id):
            if not await module.publisher.refresh(channel.id):
                raise RuntimeError("Failed to republish restored Qs phase content.")

    return await module.resources.ensure_thread(
        key=f"qs:{module.guild.id}:{channel.id}:phase-{phase.index}:thread",
        thread_id=phase.thread_id,
        spec=ThreadSpec(name=title, parent=channel),
        write_id=write_thread_id,
        clear_id=clear_thread_id,
        after_restore=restore_content,
    )


async def publish_phase(
    module: QsModule,
    channel: discord.TextChannel,
    phase: Phase,
    timezone: str,
    *,
    reports: tuple[BaseReport, ...],
    signups: Mapping[int, tuple[MemberSignup, ...]],
    signup_changed: bool,
    bases_changed: bool,
) -> bool:
    """Patch the phase thread's report and participant messages as needed."""
    guild_id = module.guild.id
    thread = await ensure_thread(module, channel, phase, timezone)
    recreated = phase.thread_id != thread.id
    if bases_changed or recreated:
        await module.publisher.message(
            thread,
            phase.message_id,
            key=f"qs:{module.guild.id}:{channel.id}:phase-{phase.index}:overview",
            write_id=lambda message_id: module.qs.save_thread(
                guild_id, channel.id, phase.index, thread.id, message_id
            ),
            embeds=[phase_embed(module.guild, phase, reports)],
            view=PhaseView(module, channel.id, phase),
        )
    if signup_changed or bases_changed or recreated:
        await module.publisher.message(
            thread,
            phase.members_message_id if phase.thread_id == thread.id else None,
            key=f"qs:{module.guild.id}:{channel.id}:phase-{phase.index}:participants",
            write_id=lambda message_id: module.qs.save_members_message(
                guild_id, channel.id, phase.index, message_id
            ),
            embeds=[
                participants_embed(
                    module.guild,
                    phase,
                    signups[phase.index],
                    reports=reports,
                )
            ],
        )
    return True
