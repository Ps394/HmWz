"""Bounded phase labels and the embeds shown inside a phase thread."""

from collections.abc import Mapping
from datetime import datetime

import discord

from hmwz.emojis import emojis
from hmwz.i18n import t
from hmwz.ui.components.timestamp_input import resolve_timezone
from hmwz.ui.embeds import create_embed
from hmwz.utils.text import escape_discord_text

from ..models import BaseReport, MemberSignup, Phase
from ..models.constants import PHASE_GOAL

MAX_VISIBLE_PARTICIPANTS: int | None = 32
MAX_VISIBLE_NAME_LENGTH: int | None = 30
PARTICIPANT_LIST_LIMIT = 850


def phase_label(context: discord.Guild | discord.Interaction, phase: Phase) -> str:
    """Return the localized phase label."""
    return t(context, "qs.event.phase", index=phase.index)


def phase_period(phase: Phase, timezone: str) -> str:
    """Format the phase's start and end hours in the configured timezone."""
    zone = resolve_timezone(timezone)
    start = datetime.fromtimestamp(phase.starts_at, zone).strftime("%H:%M")
    end = datetime.fromtimestamp(phase.ends_at, zone).strftime("%H:%M")
    return f"{start} – {end}"


def phase_title(context: discord.Guild, phase: Phase, timezone: str) -> str:
    """Combine the phase number and its configured local time range."""
    return f"{phase_label(context, phase)} - {phase_period(phase, timezone)}"


def report_name(guild: discord.Guild, report: BaseReport) -> str:
    """Show the linked game account stored with a report."""
    if report.game_account is not None:
        return escape_discord_text(report.game_account[:32])
    name = report.display_name
    if not name:
        name = t(guild, "qs.event.unknown_player")
    return escape_discord_text(name[:32])


def display_name(name: str) -> str:
    """Bound a user-facing name and visibly mark truncation."""
    if MAX_VISIBLE_NAME_LENGTH is None or len(name) <= MAX_VISIBLE_NAME_LENGTH:
        return escape_discord_text(name)
    if MAX_VISIBLE_NAME_LENGTH == 0:
        return ""
    if MAX_VISIBLE_NAME_LENGTH == 1:
        return "…"
    return escape_discord_text(name[: MAX_VISIBLE_NAME_LENGTH - 1]) + "…"


def _remaining_label(context: discord.Guild, count: int) -> str:
    return t(context, "qs.event.more", count=count) if count else ""


def _append_line(
    lines: list[str],
    line: str,
    *,
    character_limit: int | None,
) -> bool:
    candidate = "\n".join((*lines, line))
    if character_limit is not None and len(candidate) > character_limit:
        return False
    lines.append(line)
    return True


def member_list(
    context: discord.Guild,
    members: tuple[int | MemberSignup, ...],
    accounts: Mapping[int, str] | None = None,
    pool_members: tuple[int | MemberSignup, ...] | None = None,
    *,
    visible_limit: int | None = MAX_VISIBLE_PARTICIPANTS,
) -> str:
    """Show signups in repository ranking order and replace their base marker."""

    def signup_key(signup: int | MemberSignup) -> str:
        if isinstance(signup, MemberSignup):
            if signup.game_account:
                return f"account:{signup.game_account}"
            return f"member:{signup.member_id}"
        return f"member:{signup}"

    position_members = pool_members if pool_members is not None else members
    original_positions = {
        signup_key(signup): index
        for index, signup in enumerate(position_members[:32], 1)
    }
    lines: list[str] = []
    candidate_limit = len(members)
    if visible_limit is not None:
        candidate_limit = min(candidate_limit, visible_limit)
    for index, signup in enumerate(members[:candidate_limit], 1):
        if isinstance(signup, MemberSignup):
            member = signup.member_id
            account = signup.game_account
            base_destroyed = signup.base_destroyed
        else:
            member = signup
            account = accounts.get(member) if accounts is not None else None
            base_destroyed = False

        key = (f"account:{account}" if account else f"member:{member}").casefold()
        pool_index = original_positions.get(key, index)
        if base_destroyed:
            marker = emojis.get("qs-station-destroyed", context)
        else:
            marker = (
                emojis.get("qs-station", context) if pool_index <= PHASE_GOAL else "➖"
            )
        if account:
            raw_name = account
            template = "qs.event.member_signup_account"
        else:
            raw_name = (accounts.get(member) if accounts is not None else None) or t(
                context, "qs.event.unknown_player"
            )
            template = "qs.event.member_signup_main"
        line = t(
            context,
            template,
            marker=marker,
            index=index,
            account=display_name(raw_name),
        )
        if not _append_line(lines, line, character_limit=PARTICIPANT_LIST_LIMIT):
            break
    result = "\n".join(lines)
    remaining = len(members) - len(lines)
    if remaining:
        more = _remaining_label(context, remaining)
        if len(result) + len(more) + 1 > PARTICIPANT_LIST_LIMIT and lines:
            lines.pop()
            remaining += 1
            result = "\n".join(lines)
            more = _remaining_label(context, remaining)
        result += ("\n" if result else "") + more
    return result or t(context, "qs.event.no_members")


def support_list(
    context: discord.Guild,
    reports: tuple[BaseReport, ...],
    *,
    visible_limit: int | None,
) -> str:
    """Show support accounts without planning markers."""
    candidate_limit = len(reports)
    if visible_limit is not None:
        candidate_limit = min(candidate_limit, visible_limit)
    lines: list[str] = []
    for report in reports[:candidate_limit]:
        line = t(
            context,
            "qs.event.support_member",
            account=display_name(report.game_account or report.display_name),
        )
        if not _append_line(lines, line, character_limit=PARTICIPANT_LIST_LIMIT):
            break
    result = "\n".join(lines)
    remaining = len(reports) - len(lines)
    if remaining:
        more = _remaining_label(context, remaining)
        if len(result) + len(more) + 1 > PARTICIPANT_LIST_LIMIT and lines:
            lines.pop()
            remaining += 1
            result = "\n".join(lines)
            more = _remaining_label(context, remaining)
        result += ("\n" if result else "") + more
    return result or t(context, "qs.event.none")


def phase_embed(
    guild: discord.Guild,
    phase: Phase,
    reports: tuple[BaseReport, ...],
) -> discord.Embed:
    """Show phase progress and destroyed-base reports."""
    phase_reports = tuple(
        report for report in reports if report.phase_index == phase.index
    )
    embed = create_embed(
        title=phase_label(guild, phase),
        description=(
            t(
                guild,
                "qs.event.phase_summary",
                start=f"<t:{phase.starts_at}:F>",
                end=f"<t:{phase.ends_at}:F>",
            )
            + "\n\n"
            + t(
                guild,
                "qs.event.phase_progress",
                destroyed=len(phase_reports),
                total=PHASE_GOAL,
            )
        ),
    )
    names = "\n".join(
        f"{index}. {report_name(guild, report)}"
        for index, report in enumerate(phase_reports[:12], 1)
    )
    if len(phase_reports) > 12:
        names += "\n" + t(guild, "qs.event.more", count=len(phase_reports) - 12)
    embed.add_field(
        name=t(guild, "qs.event.phase_bases"),
        value=names or t(guild, "qs.event.none"),
        inline=False,
    )
    return embed


def participants_embed(
    guild: discord.Guild,
    phase: Phase,
    members: tuple[int | MemberSignup, ...],
    accounts: Mapping[int, str] | None = None,
    reports: tuple[BaseReport, ...] = (),
) -> discord.Embed:
    """Show a phase's participant list as a standalone embed."""

    def signup_key(signup: int | MemberSignup) -> str:
        if isinstance(signup, MemberSignup):
            if signup.game_account:
                return f"account:{signup.game_account}"
            return f"member:{signup.member_id}"
        return f"member:{signup}"

    def report_key(report: BaseReport) -> str:
        if report.report_key:
            return report.report_key
        if report.game_account:
            return f"account:{report.game_account}"
        return f"member:{report.member_id}"

    previous_report_keys = {
        report_key(report).casefold()
        for report in reports
        if report.phase_index < phase.index
    }
    active_members = tuple(
        signup
        for signup in members
        if signup_key(signup).casefold() not in previous_report_keys
    )

    signup_report_keys = {signup_key(signup).casefold() for signup in members}
    support_report_keys = {
        key for key in previous_report_keys if key in signup_report_keys
    }
    support_reports = tuple(
        report
        for report in reports
        if report_key(report).casefold() in support_report_keys
    )
    unique_support_reports: dict[str, BaseReport] = {}
    for report in support_reports:
        unique_support_reports.setdefault(report_key(report).casefold(), report)
    support_reports = tuple(unique_support_reports.values())

    regular_visible = (
        None
        if MAX_VISIBLE_PARTICIPANTS is None
        else min(len(active_members), MAX_VISIBLE_PARTICIPANTS)
    )
    support_visible = (
        None
        if MAX_VISIBLE_PARTICIPANTS is None
        else max(
            0,
            MAX_VISIBLE_PARTICIPANTS - len(active_members[:regular_visible]),
        )
    )
    description = (
        t(
            guild,
            "qs.event.phase_signups_heading",
            count=len(active_members),
        )
        + "\n"
        + member_list(
            guild,
            active_members,
            accounts,
            pool_members=members,
            visible_limit=regular_visible,
        )
        + "\n\n"
        + t(
            guild,
            "qs.event.phase_support_heading",
            count=len(support_reports),
        )
        + "\n"
        + support_list(
            guild,
            support_reports,
            visible_limit=support_visible,
        )
    )
    return create_embed(
        title=t(guild, "qs.event.phase_signup_title", phase=phase_label(guild, phase)),
        description=description,
    )
