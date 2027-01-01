from __future__ import annotations

from decimal import Decimal

import discord

from hmwz.emojis import emojis
from hmwz.i18n import t
from hmwz.ui.embeds import create_embed

from .models import (
    DonationChannel,
    DonationRank,
    DonationRecord,
    DonationSummary,
    DonationType,
)


class DonationOverview:
    """Creates configurable donation overviews, history, and rankings."""

    @staticmethod
    def create_embed(
        guild: discord.Guild,
        channel: DonationChannel,
        *,
        donations_enabled: bool = True,
    ) -> discord.Embed:
        """Build the main embed using the channel's configurable title and text."""
        embed = create_embed(
            title=channel.title,
            description=channel.description or None,
            color=discord.Color.gold(),
        )
        embed.add_field(
            name=t(guild, "fs.overview.donations_status"),
            value=t(
                guild,
                "fs.setup.enabled" if donations_enabled else "fs.setup.disabled",
            ),
            inline=True,
        )
        return embed

    @staticmethod
    def create_ranking_embed(
        guild: discord.Guild,
        donation_type: DonationType,
        ranking: tuple[DonationRank, ...],
        *,
        donation_title: str | None = None,
    ) -> discord.Embed:
        """Build a donor ranking grouped by the channel's single donation unit."""
        unit = donation_type.unit
        icon = emojis.get("credit", guild)
        title = t(guild, "fs.ranking.title")
        if donation_title:
            title = f"{title} – {donation_title}"
        if len(title) > 256:
            title = f"{title[:255]}…"
        embed = create_embed(title=title, color=discord.Color.gold())
        embed.timestamp = None
        lines = []
        for position, donor in enumerate(ranking, start=1):
            line = (
                f"**{position}. {donor.member_name}** — "
                f"{icon} {DonationOverview._format_amount(donor.amount)} {unit}"
            )
            lines.append(line)
        embed.description = "\n".join(lines) or t(guild, "fs.ranking.no_donations")
        return embed

    @staticmethod
    def create_history_embed(
        guild: discord.Guild,
        donation_type: DonationType,
        donations: tuple[DonationRecord, ...],
        summary: DonationSummary,
    ) -> discord.Embed:
        """Build a separate embed containing every donation in the active cycle."""
        title = t(
            guild,
            "fs.credit.history_title",
            count=summary.donation_count,
        )
        embed = create_embed(title=title, color=discord.Color.gold())
        embed.timestamp = None
        unit = donation_type.unit
        icon = emojis.get("credit", guild)
        lines = [
            f"**{record.member_name}** — {icon} "
            f"{DonationOverview._format_amount(record.amount)} "
            f"{unit}"
            for record in reversed(donations)
        ]
        history = "\n".join(lines) or t(guild, "fs.overview.no_donations")
        if len(history) > 4096:
            raise ValueError("Donation history exceeds the Discord embed limit.")
        embed.description = history
        return embed

    @staticmethod
    def _format_amount(amount: Decimal) -> str:
        """Format amounts with period thousands separators and decimal commas."""
        value = format(amount, "f")
        if "." in value:
            value = value.rstrip("0").rstrip(".")
        integer, separator, fraction = value.partition(".")
        grouped_integer = f"{int(integer):,}".replace(",", ".")
        if separator:
            return f"{grouped_integer},{fraction}"
        return grouped_integer

    @staticmethod
    def _format_reduction(reduction: str) -> str:
        """Ensure legacy and current time values are shown in hours."""
        return reduction if reduction.lower().endswith("h") else f"{reduction}h"

    @staticmethod
    def _format_duration(hours: int) -> str:
        """Render an integer hour duration as days and an HH:MM timestamp."""
        days, remaining_hours = divmod(hours, 24)
        return f"{days}d {remaining_hours:02d}:00"
