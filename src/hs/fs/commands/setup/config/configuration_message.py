"""Render a structured embed for donation configuration."""

import discord

from hmwz.i18n import t
from hmwz.ui.embeds import create_embed

from .draft import DonationSetupDraft


def donation_setup_panel(
    draft: DonationSetupDraft, interaction: discord.Interaction
) -> discord.Embed:
    """Show channel, content, type-specific inputs, display settings, and export."""
    embed = create_embed(
        title=t(interaction, "fs.setup.title"),
        color=discord.Color.blurple(),
    )
    embed.add_field(
        name=t(interaction, "fs.setup.channel"),
        value=f"<#{draft.channel_id}>",
        inline=True,
    )
    embed.add_field(
        name=t(interaction, "fs.setup.kind"),
        value=t(interaction, "fs.credit.name"),
        inline=True,
    )
    embed.add_field(
        name=t(interaction, "fs.setup.overview_title"),
        value=draft.title or t(interaction, "fs.setup.default_title"),
        inline=False,
    )
    embed.add_field(
        name=t(interaction, "fs.setup.overview_text"),
        value=(
            draft.description[:1021] + "..."
            if len(draft.description) > 1024
            else draft.description or t(interaction, "fs.setup.not_configured")
        ),
        inline=False,
    )
    embed.add_field(
        name=t(interaction, "fs.setup.unit"),
        value=draft.unit or t(interaction, "fs.setup.not_configured"),
        inline=True,
    )
    embed.add_field(
        name=t(interaction, "fs.credit.choices"),
        value=(
            "\n".join(draft.choices)[:1024]
            if draft.choices
            else t(interaction, "fs.credit.free_entry")
        ),
        inline=False,
    )
    for key, enabled in (
        ("fs.overview.donations_status", draft.donations_enabled),
        ("fs.setup.history", draft.show_donations),
        ("fs.ranking.title", draft.show_ranking),
    ):
        embed.add_field(
            name=t(interaction, key),
            value=t(
                interaction,
                "fs.setup.enabled" if enabled else "fs.setup.disabled",
            ),
            inline=True,
        )
    embed.add_field(
        name=t(interaction, "fs.setup.ranking_channel"),
        value=_ranking_channel_status(draft, interaction),
        inline=False,
    )
    embed.add_field(
        name=t(interaction, "fs.setup.export_channel"),
        value=_export_channel_status(draft, interaction),
        inline=False,
    )
    return embed


def _ranking_channel_status(
    draft: DonationSetupDraft, interaction: discord.Interaction
) -> str:
    if draft.ranking_channel_id is None:
        return t(interaction, "fs.setup.ranking_channel_default")
    channel = draft.module.guild.get_channel(draft.ranking_channel_id)
    if isinstance(channel, discord.TextChannel):
        return channel.mention
    return t(
        interaction,
        "fs.setup.export_channel_unavailable",
        channel_id=draft.ranking_channel_id,
    )


def _export_channel_status(
    draft: DonationSetupDraft, interaction: discord.Interaction
) -> str:
    if draft.export_channel_id is None:
        return t(interaction, "fs.setup.disabled")
    channel = draft.module.guild.get_channel(draft.export_channel_id)
    if isinstance(channel, discord.TextChannel):
        return channel.mention
    return t(
        interaction,
        "fs.setup.export_channel_unavailable",
        channel_id=draft.export_channel_id,
    )
