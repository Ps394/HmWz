"""Event-wide Qs overview message, base listing and persistent signup view."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord

from hmwz.i18n import t
from hmwz.ui.embeds import create_embed
from hmwz.utils.text import escape_discord_text

from .models import (
    BASE_TOTAL,
    BOOST_TOTAL,
    BaseReport,
    BoostParticipant,
    Configuration,
    Phase,
)
from .phases.embeds import phase_label, report_name
from .phases.signups.views import PhaseButton, PhaseUnregisterButton

if TYPE_CHECKING:
    from .module import QsModule


def overview_embed(
    guild: discord.Guild,
    configuration: Configuration,
    phases: tuple[Phase, ...],
    members: dict[int, tuple[int, ...]],
    destroyed: int,
) -> discord.Embed:
    """Show signup counts, schedule, thread links and event-wide base progress."""
    embed = create_embed(
        title=t(guild, "qs.event.title"),
        description=t(
            guild,
            "qs.event.summary",
            start=f"<t:{configuration.eruption_start}:F>",
            end=f"<t:{configuration.eruption_end}:F>",
            destroyed=destroyed,
            total=BASE_TOTAL,
        ),
    )
    for phase in phases:
        embed.add_field(
            name=phase_label(guild, phase),
            value=(
                "👥 **"
                + t(guild, "qs.event.signup_count", count=len(members[phase.index]))
                + "**\n"
                + f"<t:{phase.starts_at}:F> – <t:{phase.ends_at}:t>\n"
                + (f"<#{phase.thread_id}>\n" if phase.thread_id is not None else "")
            ),
            inline=False,
        )
    optional_threads = []
    if configuration.mission_enabled and configuration.mission_thread_id is not None:
        optional_threads.append(
            f"{t(guild, 'qs.event.mission_thread')}: "
            f"<#{configuration.mission_thread_id}>"
        )
    if (
        configuration.ice_planet_boost_enabled
        and configuration.ice_planet_boost_thread_id is not None
    ):
        optional_threads.append(
            f"{t(guild, 'qs.event.ice_planet_boost_thread')}: "
            f"<#{configuration.ice_planet_boost_thread_id}>"
        )
    if optional_threads:
        embed.add_field(
            name=t(guild, "qs.admin.optional_threads"),
            value="\n".join(optional_threads),
            inline=False,
        )
    return embed


def bases_embeds(
    guild: discord.Guild, reports: tuple[BaseReport, ...]
) -> list[discord.Embed]:
    """List every reported base in bounded embeds without truncating entries."""
    ordered_reports = sorted(
        reports, key=lambda report: (report.phase_index, report.created_at)
    )
    pages: list[str] = [""]
    current_phase: int | None = None
    for index, report in enumerate(ordered_reports, 1):
        phase_heading = f"**{t(guild, 'qs.event.phase', index=report.phase_index)}**"
        entry = f"{index}. " + t(
            guild,
            "qs.event.base_entry",
            member=report_name(guild, report),
        )
        starts_phase = report.phase_index != current_phase
        block = f"{phase_heading}\n{entry}" if starts_phase else entry
        if pages[-1] and len(pages[-1]) + len(block) + 1 > 3000:
            pages.append(f"{phase_heading}\n{entry}")
        elif pages[-1]:
            pages[-1] += f"\n{block}"
        else:
            pages[-1] = block
        current_phase = report.phase_index
    return [
        create_embed(
            title=t(
                guild, "qs.event.bases_title", destroyed=len(reports), total=BASE_TOTAL
            ),
            description=page or t(guild, "qs.event.no_bases"),
        )
        for page in pages
    ]


class OverviewView(discord.ui.View):
    """Persistent signup and unregister buttons on the main overview."""

    def __init__(
        self,
        module: QsModule,
        channel_id: int,
        phases: tuple[Phase, ...],
    ) -> None:
        super().__init__(timeout=None)
        for phase in phases:
            self.add_item(PhaseButton(module, channel_id, phase))
        for phase in phases:
            self.add_item(PhaseUnregisterButton(module, channel_id, phase))


def ice_planet_boost_embeds(
    guild: discord.Guild,
    participants: tuple[BoostParticipant, ...],
) -> list[discord.Embed]:
    """Summarize ice-planet boost events in a read-only overview."""
    total = sum(participant.boosts for participant in participants)
    lines = [
        t(
            guild,
            "qs.event.ice_planet_boost_entry",
            index=index,
            player=escape_discord_text(participant.player_name[:48]),
            boosts=participant.boosts,
        )
        for index, participant in enumerate(participants, 1)
    ]
    pages: list[str] = [""]
    for line in lines:
        if len(pages[-1]) + len(line) + 1 > 3000:
            pages.append("")
        pages[-1] += line + "\n"
    return [
        create_embed(
            title=t(
                guild,
                "qs.event.ice_planet_boost_title",
                boosts=total,
                total=BOOST_TOTAL,
            ),
            description=page.rstrip()
            or t(guild, "qs.event.ice_planet_boost_empty"),
        )
        for page in pages
    ]
