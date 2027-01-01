"""Moderator command for configuring a Qs eruption."""

from __future__ import annotations

import discord
from discord import app_commands

from hmwz.configuration import MODERATOR_ROLES
from hmwz.i18n import t
from hmwz.ui.components.ephemeral_view import EphemeralView
from hmwz.ui.messages import edit_interaction_response, send_interaction_response

from ...donation.setup import DonationSetupView, rush_setup_draft
from ...donation.setup.configuration_message import donation_setup_panel
from ...module import QsModule
from ...setup import setup_view
from .common import get_module


class QsConfigurationChoiceView(EphemeralView):
    """Choose the QS area to configure without changing the Discord tree."""

    def __init__(self, module: QsModule, channel_id: int, owner_id: int) -> None:
        super().__init__(timeout=180)
        self.module = module
        self.channel_id = channel_id
        self.owner_id = owner_id
        labels = {
            "qs:setup:eruption": "qs.admin.setup_area_eruption",
            "qs:setup:donation": "qs.admin.setup_area_donation",
        }
        for item in self.children:
            if isinstance(item, discord.ui.Button) and item.custom_id in labels:
                item.label = t(module.guild, labels[item.custom_id])

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await self.send_temporary_response(
            interaction, t(interaction, "qs.event.owner")
        )
        return False

    @discord.ui.button(
        label="Eruption",
        style=discord.ButtonStyle.primary,
        emoji="🌋",
        custom_id="qs:setup:eruption",
    )
    async def eruption(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if not await self.interaction_check(interaction):
            return
        view = await setup_view(self.module, self.channel_id, self.owner_id)
        await edit_interaction_response(
            interaction, content=None, embed=view.embed(), view=view
        )
        self.stop()

    @discord.ui.button(
        label="Rush donation",
        style=discord.ButtonStyle.primary,
        emoji="💎",
        custom_id="qs:setup:donation",
    )
    async def donation(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if not await self.interaction_check(interaction):
            return
        eruption = await self.module.qs.get(self.module.guild.id, self.channel_id)
        if eruption is None:
            await self.send_temporary_response(
                interaction, t(interaction, "qs.donation.error.eruption_required")
            )
            return
        draft = await rush_setup_draft(
            self.module.donation,
            self.channel_id,
            self.owner_id,
            interaction,
            eruption_start=eruption.eruption_start,
        )
        view = DonationSetupView(draft)
        await edit_interaction_response(
            interaction,
            content=None,
            embed=donation_setup_panel(draft, interaction),
            view=view,
        )
        self.stop()


@app_commands.command(
    name="setup",
    description=app_commands.locale_str(
        "Configure the Qs eruption and Rush donation",
        key="qs.donation.command.setup",
    ),
)
@app_commands.checks.has_any_role(*MODERATOR_ROLES)
async def setup(interaction: discord.Interaction) -> None:
    """Choose between the eruption and Rush donation configuration."""
    module = await get_module(interaction)
    if module is None or interaction.channel_id is None:
        return
    if not await module.sync():
        await send_interaction_response(
            interaction, t(interaction, "qs.event.setup_failed")
        )
        return
    view = QsConfigurationChoiceView(
        module, interaction.channel_id, interaction.user.id
    )
    view.message = await send_interaction_response(
        interaction,
        t(interaction, "qs.admin.setup_area_prompt"),
        view=view,
    )
