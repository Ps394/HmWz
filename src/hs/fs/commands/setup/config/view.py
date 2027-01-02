from __future__ import annotations

from typing import TYPE_CHECKING, Literal

import discord

from hmwz.i18n import t
from hmwz.ui.components.ephemeral_view import EphemeralView
from hmwz.ui.messages import (
    defer_interaction,
    edit_interaction_response,
    send_modal,
    send_temporary_followup,
    send_temporary_response as _send_temporary_response,
)

from ....models import (
    DEFAULT_DONATION_CHOICES,
    DonationChannel,
    DonationType,
)
from ....type.credit.setup import DonationValuesModal, configured_type as credit_type
from .configuration_message import donation_setup_panel
from .draft import DonationSetupDraft

if TYPE_CHECKING:
    from ....module import FsModule

DonationSetupAction = Literal[
    "content",
    "values",
    "ranking",
    "ranking_channel",
    "visibility",
    "donations",
    "export",
    "save",
    "cancel",
]


def create_setup_draft(
    module: FsModule,
    channel_id: int,
    owner_id: int,
    configuration: DonationChannel | None,
    donation_type: DonationType | None,
    timezone_name: str,
    interaction: discord.Interaction,
) -> DonationSetupDraft:
    """Create the mutable Credit-only setup draft."""
    return DonationSetupDraft(
        module=module,
        channel_id=channel_id,
        owner_id=owner_id,
        title=configuration.title
        if configuration is not None
        else t(interaction, "fs.setup.default_title"),
        description=configuration.description if configuration is not None else "",
        unit=donation_type.unit
        if donation_type is not None
        else t(interaction, "fs.credit.unit"),
        choices=donation_type.choices
        if donation_type is not None
        else DEFAULT_DONATION_CHOICES,
        recent_limit=configuration.recent_limit if configuration is not None else 20,
        show_ranking=configuration.show_ranking if configuration is not None else False,
        timezone_name=timezone_name,
        show_donations=configuration.show_donations
        if configuration is not None
        else True,
        donations_enabled=configuration.donations_enabled
        if configuration is not None
        else True,
        export_channel_id=configuration.export_channel_id
        if configuration is not None
        else None,
        ranking_channel_id=configuration.ranking_channel_id
        if configuration is not None
        else None,
    )


class DonationSetupOwnerView(EphemeralView):
    """Restrict an ephemeral setup step to its initiating administrator."""

    def __init__(self, owner_id: int, *, timeout: float = 300) -> None:
        super().__init__(timeout=timeout)
        self.owner_id = owner_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await _send_temporary_response(
            interaction, t(interaction, "fs.setup.owner_only")
        )
        return False


class DonationSetupButton(discord.ui.Button):
    """Open one section of the setup menu or save the configuration."""

    LABELS: dict[DonationSetupAction, str] = {
        "content": "fs.setup.edit_content",
        "values": "fs.credit.edit_values",
        "ranking": "fs.setup.toggle_ranking",
        "ranking_channel": "fs.setup.ranking_channel",
        "visibility": "fs.setup.toggle_visibility",
        "donations": "fs.setup.toggle_donations",
        "export": "fs.setup.export_channel",
        "save": "fs.setup.save",
        "cancel": "fs.setup.cancel",
    }

    def __init__(
        self, setup_view: DonationSetupView, action: DonationSetupAction, row: int
    ) -> None:
        super().__init__(
            label=t(
                setup_view.draft.module.guild,
                (
                    "fs.setup.stop_donations"
                    if action == "donations" and setup_view.draft.donations_enabled
                    else "fs.setup.start_donations"
                    if action == "donations"
                    else "fs.setup.hide_donations"
                    if action == "visibility" and setup_view.draft.show_donations
                    else "fs.setup.show_donations"
                    if action == "visibility"
                    else "fs.setup.hide_ranking"
                    if action == "ranking" and setup_view.draft.show_ranking
                    else "fs.setup.show_ranking"
                    if action == "ranking"
                    else self.LABELS[action]
                ),
            ),
            style=(
                discord.ButtonStyle.success
                if action == "save"
                else discord.ButtonStyle.secondary
                if action == "cancel"
                else discord.ButtonStyle.primary
            ),
            emoji={
                "content": "📝",
                "values": "💰",
                "ranking": "🏆",
                "ranking_channel": "📊",
                "visibility": "👁️",
                "donations": "💸",
                "export": "📤",
                "save": "✅",
                "cancel": "❌",
            }[action],
            custom_id=f"fs:setup:{action}",
            row=row,
        )
        self.setup_view = setup_view
        self.action = action

    async def callback(self, interaction: discord.Interaction) -> None:
        await self.setup_view.handle_action(interaction, self.action)


class DonationExportChannelSelect(discord.ui.ChannelSelect):
    """Select a text channel where completed donation cycles are exported."""

    def __init__(self, setup_view: DonationSetupView) -> None:
        super().__init__(
            channel_types=[discord.ChannelType.text],
            placeholder=t(
                setup_view.draft.module.guild,
                "fs.setup.export_channel_select",
            ),
            min_values=1,
            max_values=1,
        )
        self.setup_view = setup_view

    async def callback(self, interaction: discord.Interaction) -> None:
        selected = self.values[0]
        guild = self.setup_view.draft.module.guild
        channel = guild.get_channel(selected.id)
        if not isinstance(channel, discord.TextChannel):
            await _send_temporary_response(
                interaction, t(interaction, "fs.error.export_channel_invalid")
            )
            return
        bot_member = guild.me
        if bot_member is None:
            await _send_temporary_response(
                interaction, t(interaction, "fs.error.export_channel_save")
            )
            return
        permissions = channel.permissions_for(bot_member)
        if not permissions.send_messages or not permissions.attach_files:
            await _send_temporary_response(
                interaction,
                t(interaction, "fs.error.export_channel_permissions"),
            )
            return
        self.setup_view.draft.export_channel_id = channel.id
        await edit_interaction_response(
            interaction,
            content=None,
            embed=donation_setup_panel(self.setup_view.draft, interaction),
            view=self.setup_view,
        )


class DonationExportChannelView(DonationSetupOwnerView):
    """Choose or disable the channel used for all-time JSON exports."""

    def __init__(self, setup_view: DonationSetupView) -> None:
        super().__init__(setup_view.draft.owner_id, timeout=180)
        self.setup_view = setup_view
        self.add_item(DonationExportChannelSelect(setup_view))
        labels = {
            "fs:setup:export-disable": "fs.setup.export_disable",
            "fs:setup:export-back": "fs.setup.export_back",
        }
        for item in self.children:
            if isinstance(item, discord.ui.Button) and item.custom_id in labels:
                item.label = t(setup_view.draft.module.guild, labels[item.custom_id])

    @discord.ui.button(
        label="Disable export",
        style=discord.ButtonStyle.danger,
        custom_id="fs:setup:export-disable",
        row=1,
    )
    async def disable_export(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        self.setup_view.draft.export_channel_id = None
        await edit_interaction_response(
            interaction,
            content=None,
            embed=donation_setup_panel(self.setup_view.draft, interaction),
            view=self.setup_view,
        )

    @discord.ui.button(
        label="Back",
        style=discord.ButtonStyle.secondary,
        custom_id="fs:setup:export-back",
        row=1,
    )
    async def back(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await edit_interaction_response(
            interaction,
            content=None,
            embed=donation_setup_panel(self.setup_view.draft, interaction),
            view=self.setup_view,
        )


class DonationRankingChannelSelect(discord.ui.ChannelSelect):
    """Select a text channel where the all-time donation charts are published."""

    def __init__(self, setup_view: DonationSetupView) -> None:
        super().__init__(
            channel_types=[discord.ChannelType.text],
            placeholder=t(
                setup_view.draft.module.guild,
                "fs.setup.ranking_channel_select",
            ),
            min_values=1,
            max_values=1,
        )
        self.setup_view = setup_view

    async def callback(self, interaction: discord.Interaction) -> None:
        selected = self.values[0]
        guild = self.setup_view.draft.module.guild
        channel = guild.get_channel(selected.id)
        if not isinstance(channel, discord.TextChannel):
            await _send_temporary_response(
                interaction, t(interaction, "fs.error.ranking_channel_invalid")
            )
            return
        bot_member = guild.me
        if bot_member is None:
            await _send_temporary_response(
                interaction, t(interaction, "fs.error.ranking_channel_invalid")
            )
            return
        permissions = channel.permissions_for(bot_member)
        if (
            not permissions.view_channel
            or not permissions.send_messages
            or not permissions.read_message_history
            or not permissions.embed_links
        ):
            await _send_temporary_response(
                interaction,
                t(interaction, "fs.error.ranking_channel_permissions"),
            )
            return
        self.setup_view.draft.ranking_channel_id = channel.id
        await edit_interaction_response(
            interaction,
            content=None,
            embed=donation_setup_panel(self.setup_view.draft, interaction),
            view=self.setup_view,
        )


class DonationRankingChannelView(DonationSetupOwnerView):
    """Choose the channel used for the all-time donation charts."""

    def __init__(self, setup_view: DonationSetupView) -> None:
        super().__init__(setup_view.draft.owner_id, timeout=180)
        self.setup_view = setup_view
        self.add_item(DonationRankingChannelSelect(setup_view))
        labels = {
            "fs:setup:ranking-reset": "fs.setup.ranking_channel_reset",
            "fs:setup:ranking-back": "fs.setup.export_back",
        }
        for item in self.children:
            if isinstance(item, discord.ui.Button) and item.custom_id in labels:
                item.label = t(setup_view.draft.module.guild, labels[item.custom_id])

    @discord.ui.button(
        label="Use donation channel",
        style=discord.ButtonStyle.danger,
        custom_id="fs:setup:ranking-reset",
        row=1,
    )
    async def use_donation_channel(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        self.setup_view.draft.ranking_channel_id = None
        await edit_interaction_response(
            interaction,
            content=None,
            embed=donation_setup_panel(self.setup_view.draft, interaction),
            view=self.setup_view,
        )

    @discord.ui.button(
        label="Back",
        style=discord.ButtonStyle.secondary,
        custom_id="fs:setup:ranking-back",
        row=1,
    )
    async def back(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await edit_interaction_response(
            interaction,
            content=None,
            embed=donation_setup_panel(self.setup_view.draft, interaction),
            view=self.setup_view,
        )


class DonationSetupView(DonationSetupOwnerView):
    """Menu for editing each section of a donation setup."""

    def __init__(self, draft: DonationSetupDraft) -> None:
        super().__init__(draft.owner_id)
        self.draft = draft
        self._build_controls()

    def _build_controls(self) -> None:
        self.clear_items()
        row = 0
        self.add_item(DonationSetupButton(self, "content", row=row))
        self.add_item(DonationSetupButton(self, "values", row=0))
        self.add_item(DonationSetupButton(self, "ranking", row=row + 1))
        self.add_item(DonationSetupButton(self, "ranking_channel", row=row + 1))
        self.add_item(DonationSetupButton(self, "visibility", row=row + 1))
        self.add_item(DonationSetupButton(self, "donations", row=row + 1))
        self.add_item(DonationSetupButton(self, "export", row=row + 2))
        self.add_item(DonationSetupButton(self, "save", row=row + 2))
        self.add_item(DonationSetupButton(self, "cancel", row=row + 2))

    async def handle_action(
        self, interaction: discord.Interaction, action: DonationSetupAction
    ) -> None:
        match action:
            case "content":
                await send_modal(interaction, DonationContentModal(self.draft))
            case "values":
                await send_modal(interaction, DonationValuesModal(self))
            case "ranking":
                self.draft.show_ranking = not self.draft.show_ranking
                await self.refresh(interaction)
            case "ranking_channel":
                await edit_interaction_response(
                    interaction,
                    content=t(interaction, "fs.setup.ranking_channel_prompt"),
                    embed=None,
                    view=DonationRankingChannelView(self),
                )
            case "visibility":
                self.draft.show_donations = not self.draft.show_donations
                await self.refresh(interaction)
            case "donations":
                self.draft.donations_enabled = not self.draft.donations_enabled
                await self.refresh(interaction)
            case "export":
                await edit_interaction_response(
                    interaction,
                    content=t(interaction, "fs.setup.export_channel_prompt"),
                    embed=None,
                    view=DonationExportChannelView(self),
                )
            case "save":
                await self.save(interaction)
            case "cancel":
                await self.dismiss(interaction)

    async def refresh(self, interaction: discord.Interaction) -> None:
        self._build_controls()
        await edit_interaction_response(
            interaction,
            content=None,
            embed=donation_setup_panel(self.draft, interaction),
            view=self,
        )

    async def save(self, interaction: discord.Interaction) -> None:
        if not self.draft.unit:
            await _send_temporary_response(
                interaction, t(interaction, "fs.error.unit_required")
            )
            return
        if not 1 <= self.draft.recent_limit <= 20:
            await _send_temporary_response(
                interaction, t(interaction, "fs.error.invalid_recent_limit")
            )
            return
        if not await defer_interaction(interaction):
            return
        if not await _save_setup(self.draft, interaction):
            return
        await self.finish(
            interaction,
            t(interaction, "fs.setup.complete"),
            delay=5,
        )


async def _save_setup(
    draft: DonationSetupDraft, interaction: discord.Interaction
) -> bool:
    donation_type = credit_type(draft)
    history_units = await draft.module.donations.get_history_units(
        guild=draft.module.guild, channel_id=draft.channel_id
    )
    if history_units is None:
        await _send_setup_followup_error(interaction, "fs.error.setup_save")
        return False
    if history_units and set(history_units) != {donation_type.unit}:
        await _send_setup_followup_error(interaction, "fs.error.unit_locked")
        return False
    saved = await draft.module.configure_donation(
        draft.channel_id,
        title=draft.title or t(interaction, "fs.setup.default_title"),
        description=draft.description,
        donation_type=donation_type,
        recent_limit=draft.recent_limit,
        show_ranking=draft.show_ranking,
        show_donations=draft.show_donations,
        donations_enabled=draft.donations_enabled,
        export_channel_id=draft.export_channel_id,
        ranking_channel_id=draft.ranking_channel_id,
    )
    if not saved:
        await _send_setup_followup_error(interaction, "fs.error.setup_save")
        return False
    return True


async def _send_setup_followup_error(
    interaction: discord.Interaction, translation_key: str
) -> None:
    await send_temporary_followup(
        interaction,
        t(interaction, translation_key),
        ephemeral=True,
        delay=5,
    )


class DonationContentModal(discord.ui.Modal):
    """Edit the optional overview title and description."""

    def __init__(self, draft: DonationSetupDraft) -> None:
        super().__init__(title=t(draft.module.guild, "fs.setup.content_title")[:45])
        self.draft = draft
        self.setup_view = DonationSetupView(draft)
        self.title_input: discord.ui.TextInput = discord.ui.TextInput(
            label=t(draft.module.guild, "fs.setup.overview_title")[:45],
            default=draft.title,
            required=False,
            max_length=256,
        )
        self.description_input: discord.ui.TextInput = discord.ui.TextInput(
            label=t(draft.module.guild, "fs.setup.overview_text")[:45],
            default=draft.description,
            style=discord.TextStyle.paragraph,
            required=False,
            max_length=4000,
        )
        self.add_item(self.title_input)
        self.add_item(self.description_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        self.draft.title = self.title_input.value.strip()
        self.draft.description = self.description_input.value.strip()
        await self.setup_view.refresh(interaction)
