"""Interactive central snapshot channel configuration."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

import discord
from discord.app_commands import checks, command


from hmwz.configuration import MODERATOR_ROLES
from hmwz.client.snapshots.service import SnapshotService
from hmwz.ui.components.entity_selection import EntitySelectionView
from hmwz.ui.components.ephemeral_view import EphemeralView
from hmwz.ui.messages import (
    defer_interaction,
    edit_interaction_response,
    edit_original_response,
    send_initial_response,
    send_temporary_followup,
)

Direction = Literal["read", "write"]
Action = Literal["add", "remove"]


class SnapshotChannelSettingsView(EntitySelectionView):
    """Select channels before saving one centralized configuration change."""

    def __init__(
        self,
        *,
        panel: SnapshotConfigView,
        direction: Direction,
        action: Action,
        allowed_ids: Sequence[int],
        options: Sequence[discord.SelectOption] | None,
    ) -> None:
        action_label = "hinzufügen" if action == "add" else "entfernen"
        super().__init__(
            owner_id=panel.owner_id,
            kind="channel",
            allowed_ids=allowed_ids,
            max_selected=min(25, len(allowed_ids)),
            placeholder=f"Kanäle zum {action_label} auswählen",
            owner_message="Dieses Setup-Panel gehört einem anderen Moderator.",
            invalid_message="Die Kanalauswahl ist nicht mehr gültig.",
            options=options,
            timeout=300,
        )
        self.panel = panel
        self.direction = direction
        self.action = action
        self.save_button.disabled = True

    async def on_selection_changed(self, interaction: discord.Interaction) -> None:
        """Refresh the preview and expose save for non-empty selections."""
        self.save_button.disabled = not self.selected_ids
        await edit_interaction_response(
            interaction,
            content=None,
            embed=self.selection_embed(),
            view=self,
        )

    def selection_embed(self) -> discord.Embed:
        """Render the pending channel selection."""
        direction_label = "Lesekanäle" if self.direction == "read" else "Schreibkanäle"
        action_label = "hinzufügen" if self.action == "add" else "entfernen"
        embed = discord.Embed(
            title=f"{direction_label} {action_label}",
            description="Auswahl speichern oder abbrechen, um zum Setup-Panel zurückzukehren.",
            color=discord.Color.blurple(),
        )
        preview = "\n".join(
            f"<#{channel_id}>" for channel_id in sorted(self.selected_ids)
        )
        embed.add_field(
            name="Ausgewählte Kanäle",
            value=preview or "Keine",
            inline=False,
        )
        return embed

    @discord.ui.button(
        label="Speichern",
        style=discord.ButtonStyle.success,
        custom_id="snapshot_channel_settings_save",
        row=1,
    )
    async def save_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        """Commit the complete selection atomically and return to the panel."""
        if not await self.interaction_check(interaction):
            return
        if not await defer_interaction(interaction):
            return
        selected_ids = sorted(self.selected_ids)
        if self.action == "add":
            channels = [
                (channel_id, self._channel_name(channel_id))
                for channel_id in selected_ids
            ]
            success = await self.panel.service.repository.add_channels(
                guild=self.panel.service.guild,
                channels=channels,
                direction=self.direction,
            )
        else:
            success = await self.panel.service.repository.remove_channels(
                guild=self.panel.service.guild,
                channel_ids=selected_ids,
                direction=self.direction,
            )
        if not success:
            await send_temporary_followup(
                interaction, "Die Snapshot-Kanäle konnten nicht gespeichert werden."
            )
        await self.panel.return_from_settings(interaction)

    @discord.ui.button(
        label="Abbrechen",
        style=discord.ButtonStyle.secondary,
        custom_id="snapshot_channel_settings_cancel",
        row=1,
    )
    async def cancel_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        """Discard the pending selection and return to the main panel."""
        if not await self.interaction_check(interaction):
            return
        await self.panel.return_from_settings(interaction)

    def _channel_name(self, channel_id: int) -> str | None:
        channel = self.panel.service.guild.get_channel_or_thread(channel_id)
        return channel.name if channel is not None else None


class SnapshotConfigView(EphemeralView):
    """Owner-locked main panel containing navigation actions only."""

    def __init__(self, service: SnapshotService, owner_id: int) -> None:
        super().__init__(timeout=300)
        self.service = service
        self.owner_id = owner_id
        self.notice: str | None = None

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        """Only allow the moderator who opened the panel."""
        if interaction.user.id == self.owner_id:
            return True
        await self.send_temporary_response(
            interaction, "Dieses Setup-Panel gehört einem anderen Moderator."
        )
        return False

    async def build_embed(self) -> discord.Embed:
        """Render channel availability and bot permission status."""
        embed = discord.Embed(
            title="Snapshot-Konfiguration",
            description=self.notice or "Lese- und Schreibkanäle zentral verwalten.",
            color=discord.Color.blurple(),
        )
        for direction in ("read", "write"):
            channels = await self.service.repository.list_channels(
                guild=self.service.guild, direction=direction
            )
            lines = [
                self._channel_status(channel.channel, direction) for channel in channels
            ]
            embed.add_field(
                name="Lesekanäle" if direction == "read" else "Schreibkanäle",
                value="\n".join(lines) if lines else "Keine",
                inline=False,
            )
        return embed

    async def open_settings(
        self,
        interaction: discord.Interaction,
        direction: Direction,
        action: Action,
    ) -> None:
        """Replace the panel with one owner-protected channel settings view."""
        if not await self.interaction_check(interaction):
            return
        configured = await self.service.repository.list_channels(
            guild=self.service.guild, direction=direction
        )
        configured_ids = {record.channel for record in configured}
        if action == "remove":
            allowed_ids = sorted(configured_ids)
            options = [
                discord.SelectOption(
                    label=self._channel_label(channel_id), value=str(channel_id)
                )
                for channel_id in allowed_ids
            ]
        else:
            allowed_ids = sorted(
                channel.id
                for channel in self.service.guild.text_channels
                if channel.id not in configured_ids
            )
            options = None
        if not allowed_ids:
            message = (
                "Es sind keine weiteren Textkanäle verfügbar."
                if action == "add"
                else "Für diese Richtung sind keine Kanäle konfiguriert."
            )
            await self.send_temporary_response(interaction, message)
            return
        settings = SnapshotChannelSettingsView(
            panel=self,
            direction=direction,
            action=action,
            allowed_ids=allowed_ids,
            options=options,
        )
        settings.message = interaction.message
        await edit_interaction_response(
            interaction,
            content=None,
            embed=settings.selection_embed(),
            view=settings,
        )

    async def return_from_settings(self, interaction: discord.Interaction) -> None:
        """Restore the navigation panel after saving or cancelling."""
        embed = await self.build_embed()
        if interaction.response.is_done():
            await edit_original_response(
                interaction, content=None, embed=embed, view=self
            )
        else:
            await edit_interaction_response(
                interaction, content=None, embed=embed, view=self
            )

    @discord.ui.button(
        label="Lesekanäle hinzufügen",
        style=discord.ButtonStyle.primary,
        custom_id="snapshot_add_read_channels",
        row=0,
    )
    async def add_read(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.open_settings(interaction, "read", "add")

    @discord.ui.button(
        label="Lesekanäle entfernen",
        style=discord.ButtonStyle.secondary,
        custom_id="snapshot_remove_read_channels",
        row=0,
    )
    async def remove_read(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.open_settings(interaction, "read", "remove")

    @discord.ui.button(
        label="Schreibkanäle hinzufügen",
        style=discord.ButtonStyle.primary,
        custom_id="snapshot_add_write_channels",
        row=1,
    )
    async def add_write(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.open_settings(interaction, "write", "add")

    @discord.ui.button(
        label="Schreibkanäle entfernen",
        style=discord.ButtonStyle.secondary,
        custom_id="snapshot_remove_write_channels",
        row=1,
    )
    async def remove_write(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        await self.open_settings(interaction, "write", "remove")

    @discord.ui.button(
        label="Schließen",
        style=discord.ButtonStyle.danger,
        custom_id="snapshot_config_close",
        row=2,
    )
    async def close(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if not await self.interaction_check(interaction):
            return
        await self.dismiss(interaction)

    def _channel_label(self, channel_id: int) -> str:
        channel = self.service.guild.get_channel_or_thread(channel_id)
        return (
            channel.name if channel is not None else f"Nicht verfügbar ({channel_id})"
        )

    def _channel_status(self, channel_id: int, direction: Direction) -> str:
        channel = self.service.guild.get_channel_or_thread(channel_id)
        if channel is None:
            return f"- <#{channel_id}> — nicht verfügbar"
        bot_member = self.service.guild.me
        if bot_member is None:
            return f"- {channel.mention} — Bot nicht verfügbar"
        permissions = channel.permissions_for(bot_member)
        required = (
            permissions.view_channel and permissions.read_message_history
            if direction == "read"
            else permissions.view_channel
            and permissions.send_messages
            and permissions.attach_files
        )
        status = "bereit" if required else "fehlende Berechtigungen"
        return f"- {channel.mention} — {status}"


@checks.has_any_role(*MODERATOR_ROLES)
@command(name="config", description="Snapshot-Lese- und Schreibkanäle konfigurieren")
async def config(interaction: discord.Interaction) -> None:
    """Open the central snapshot channel panel."""
    guild = interaction.guild
    get_snapshot_service = getattr(interaction.client, "get_snapshot_service", None)
    if guild is None or get_snapshot_service is None:
        await interaction.response.send_message(
            "Die Snapshot-Konfiguration ist nur auf Servern verfügbar.",
            ephemeral=True,
        )
        return
    service: SnapshotService = get_snapshot_service(guild)
    view = SnapshotConfigView(service, interaction.user.id)
    await send_initial_response(
        interaction,
        embed=await view.build_embed(),
        view=view,
        ephemeral=True,
    )
    view.message = await interaction.original_response()
