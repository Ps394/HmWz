"""Credit donation cycle reset confirmation."""

from __future__ import annotations

from typing import TYPE_CHECKING

import discord

from hmwz.i18n import t
from hmwz.ui.components.ephemeral_view import EphemeralView
from hmwz.ui.messages import send_temporary_response

from .. import reset_result_key

if TYPE_CHECKING:
    from ...module import FsModule


class DonationCycleResetView(EphemeralView):
    """Confirm a simple-donation cycle reset without deleting its history."""

    def __init__(self, module: FsModule, channel_id: int, owner_id: int) -> None:
        super().__init__(timeout=120)
        self.module = module
        self.channel_id = channel_id
        self.owner_id = owner_id
        for item in self.children:
            if isinstance(item, discord.ui.Button):
                item.label = t(
                    module.guild,
                    "fs.credit.reset.confirm"
                    if item.custom_id == "fs_reset_confirm"
                    else "fs.delete.cancel",
                )

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await send_temporary_response(
            interaction, t(interaction, "fs.setup.owner_only")
        )
        return False

    @discord.ui.button(
        label="Start new cycle",
        style=discord.ButtonStyle.danger,
        custom_id="fs_reset_confirm",
    )
    async def confirm(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if not await self.interaction_check(interaction):
            return
        reset_done, messages_updated, export_failed = await self.module.reset_cycle(
            self.channel_id
        )
        result_key = reset_result_key(
            reset_done, messages_updated, export_failed=export_failed
        )
        await self.finish(
            interaction,
            t(interaction, result_key),
            delay=5,
        )

    @discord.ui.button(
        label="Cancel",
        style=discord.ButtonStyle.secondary,
        custom_id="fs_reset_cancel",
    )
    async def cancel(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if not await self.interaction_check(interaction):
            return
        await self.dismiss(interaction)
