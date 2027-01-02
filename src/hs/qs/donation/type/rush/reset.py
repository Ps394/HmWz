"""Rush cycle reset with separate local date and time inputs."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

import discord

from hmwz.i18n import t
from hmwz.ui.messages import defer_interaction, send_temporary_followup
from .setup import start_datetime_input
from hmwz.ui.messages import send_temporary_response as _send_temporary_response
from .. import reset_result_key


if TYPE_CHECKING:
    from ...module import QsRushDonationModule


class DonationRushResetModal(discord.ui.Modal):
    """Set the next Rush start using separate local date and time inputs."""

    def __init__(
        self,
        module: QsRushDonationModule,
        channel_id: int,
        owner_id: int,
        timezone_name: str = "UTC",
    ) -> None:
        super().__init__(
            title=t(module.guild, "qs.donation.rush.reset.start_modal_title")[:45]
        )
        self.module = module
        self.channel_id = channel_id
        self.owner_id = owner_id
        self.start_input = start_datetime_input(
            module.guild,
            datetime.now(UTC).replace(second=0, microsecond=0),
            timezone_name,
        )
        self.add_item(self.start_input.date_input)
        self.add_item(self.start_input.time_input)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.owner_id:
            await _send_temporary_response(
                interaction, t(interaction, "qs.donation.setup.owner_only")
            )
            return
        try:
            rush_start_at = self.start_input.parse()
            if rush_start_at is None:
                raise ValueError("A start is required.")
        except ValueError:
            await _send_temporary_response(
                interaction, t(interaction, "hmwz.ui.datetime.invalid")
            )
            return
        target_at = await self.module.eruption_target(self.channel_id)
        if target_at is None:
            await _send_temporary_response(
                interaction, t(interaction, "qs.donation.error.not_configured")
            )
            return
        if not await defer_interaction(interaction):
            return
        reset_done, messages_updated, export_failed = await self.module.reset_cycle(
            self.channel_id, rush_start_at=rush_start_at, target_at=target_at
        )
        await send_temporary_followup(
            interaction,
            t(
                interaction,
                reset_result_key(
                    reset_done, messages_updated, export_failed=export_failed
                ),
            ),
            ephemeral=True,
            delay=5,
        )
