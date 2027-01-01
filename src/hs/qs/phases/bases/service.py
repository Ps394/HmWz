"""Destroyed-base reports and withdrawals for a phase."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

import discord

from hmwz.db.errors import (
    DatabaseError,
    IntegrityError,
    is_unique_violation,
)
from hmwz.i18n import t
from hmwz.ui.messages import (
    defer_interaction,
    send_followup,
    send_interaction_message,
)
from hmwz.utils.interactions import log_guild

from ...repositories.bases import (
    BaseLimitReached,
    DuplicateBaseReport,
    InvalidGameAccount,
)

if TYPE_CHECKING:
    from ...module import QsModule

_logger = logging.getLogger(__name__)


class QsEventUnavailable(ValueError):
    """The target QS event is missing or is not active."""


class QsPhaseUnavailable(ValueError):
    """The target phase is not part of the configured event."""


class QsPhaseNotStarted(ValueError):
    """The target phase has not started yet."""


@dataclass(frozen=True, slots=True)
class BaseReportResult:
    """Outcome of a persisted external or Discord base report."""

    refreshed: bool
    notified: bool


class BaseService:
    """Record and retract destroyed bases, one per linked game account."""

    def __init__(self, module: QsModule) -> None:
        self.module = module

    async def record_external_base(
        self,
        channel_id: int,
        phase_index: int,
        *,
        player_key: str,
        player_name: str,
        created_at: int,
    ) -> BaseReportResult:
        """Persist an external base report without requiring a Discord mapping."""
        module = self.module
        async with module.publisher.lock(channel_id):
            configuration = await module.qs.get(module.guild.id, channel_id)
            if configuration is None or configuration.state != "active":
                raise QsEventUnavailable("The Qs event is missing or inactive.")
            phase = next(
                (
                    item
                    for item in await module.qs.phases(module.guild.id, channel_id)
                    if item.index == phase_index
                ),
                None,
            )
            if phase is None:
                raise QsPhaseUnavailable("The selected Qs phase is not configured.")
            if phase.starts_at > created_at:
                raise QsPhaseNotStarted("The selected Qs phase has not started.")
            await module.qs.report(
                module.guild.id,
                channel_id,
                phase_index,
                0,
                None,
                player_name,
                created_at,
                f"external:{player_key}",
            )
            notified = await module.notifications.goals(channel_id)
            update = module.publisher.queue_update(channel_id, phase_index, bases=True)
        refreshed = all(
            await asyncio.gather(*(asyncio.shield(task) for task in {update}))
        )
        return BaseReportResult(refreshed=refreshed, notified=notified)

    async def record_base(
        self,
        channel_id: int,
        phase_index: int,
        member_id: int,
        game_account: str | None,
        display_name: str,
        *,
        created_at: int | None = None,
    ) -> BaseReportResult:
        """Persist a base report and refresh all affected Discord messages."""
        module = self.module
        now = int(time.time()) if created_at is None else created_at
        if game_account is not None:
            display_name = game_account
        async with module.publisher.lock(channel_id):
            configuration = await module.qs.get(module.guild.id, channel_id)
            if configuration is None or configuration.state != "active":
                raise QsEventUnavailable("The Qs event is missing or inactive.")
            phase = next(
                (
                    item
                    for item in await module.qs.phases(module.guild.id, channel_id)
                    if item.index == phase_index
                ),
                None,
            )
            if phase is None:
                raise QsPhaseUnavailable("The selected Qs phase is not configured.")
            if phase.starts_at > now:
                raise QsPhaseNotStarted("The selected Qs phase has not started.")
            await module.qs.report(
                module.guild.id,
                channel_id,
                phase_index,
                member_id,
                game_account,
                display_name,
                now,
            )
            notified = await module.notifications.goals(channel_id)
            update = module.publisher.queue_update(channel_id, phase_index, bases=True)
            signup_updates = tuple(
                module.publisher.queue_update(channel_id, signup_phase)
                for signup_phase in await module.qs.signup_phases(
                    module.guild.id, channel_id, member_id, game_account
                )
            )
        refreshed = all(
            await asyncio.gather(
                *(asyncio.shield(task) for task in {update, *signup_updates})
            )
        )
        return BaseReportResult(refreshed=refreshed, notified=notified)

    async def report_base(
        self,
        interaction: discord.Interaction,
        channel_id: int,
        phase_index: int,
        *,
        game_account: str | None,
        member: discord.Member | None = None,
    ) -> None:
        """Record one destroyed base per linked game account across all phases."""
        module = self.module
        if not await defer_interaction(interaction, thinking=True):
            return
        if member is None:
            if await module.access.authorize(interaction, channel_id) is None:
                return
            reporter = interaction.user
        else:
            if not await module.access.authorize_moderation(interaction, channel_id):
                return
            if member.guild.id != module.guild.id:
                await send_interaction_message(
                    interaction, t(interaction, "qs.event.withdraw_denied")
                )
                return
            reporter = member
        phase = await module.access.phase(interaction, channel_id, phase_index)
        if phase is None:
            return
        if phase.starts_at > int(time.time()):
            await send_interaction_message(
                interaction, t(interaction, "qs.event.phase_not_started")
            )
            return
        try:
            if game_account is None:
                game_account = await module.access.main_account_for(reporter.id)
            if game_account is None:
                await send_followup(
                    interaction,
                    t(interaction, "wz.registration.account.not_linked"),
                )
                return
            result = await module.bases.record_base(
                channel_id,
                phase_index,
                reporter.id,
                game_account,
                game_account,
            )
        except BaseLimitReached:
            await send_followup(interaction, t(interaction, "qs.event.base_limit"))
            return
        except QsPhaseNotStarted:
            await send_interaction_message(
                interaction, t(interaction, "qs.event.phase_not_started")
            )
            return
        except (QsEventUnavailable, QsPhaseUnavailable):
            await send_interaction_message(
                interaction, t(interaction, "qs.event.not_configured")
            )
            return
        except InvalidGameAccount:
            await send_followup(
                interaction, t(interaction, "qs.event.report_account_invalid")
            )
            return
        except DuplicateBaseReport:
            _logger.info(
                "%s Duplicate Qs game-account report rejected.",
                log_guild(module.guild),
            )
            await send_followup(
                interaction, t(interaction, "qs.event.duplicate_report")
            )
            return
        except IntegrityError as error:
            if is_unique_violation(error):
                _logger.info(
                    "%s Duplicate Qs base report rejected.", log_guild(module.guild)
                )
                await send_followup(
                    interaction, t(interaction, "qs.event.duplicate_report")
                )
                return
            _logger.exception(
                "%s Failed to save Qs base report.", log_guild(module.guild)
            )
            await send_followup(interaction, t(interaction, "qs.event.database_failed"))
            return
        except DatabaseError:
            _logger.exception(
                "%s Failed to save Qs base report.", log_guild(module.guild)
            )
            await send_followup(interaction, t(interaction, "qs.event.database_failed"))
            return
        await send_followup(
            interaction,
            t(interaction, "qs.event.reported")
            + (
                ""
                if result.refreshed
                else "\n" + t(interaction, "qs.event.refresh_failed")
            )
            + (
                ""
                if result.notified
                else "\n" + t(interaction, "qs.admin.notification_failed")
            ),
        )

    async def withdraw_base(
        self,
        interaction: discord.Interaction,
        channel_id: int,
        phase_index: int,
        member_id: int,
        game_account: str | None,
    ) -> None:
        """Retract one account report and preserve once-per-phase ping markers."""
        module = self.module
        if not await defer_interaction(interaction, thinking=True):
            return
        async with module.publisher.lock(channel_id):
            if (
                await module.access.authorize_withdrawal(
                    interaction, channel_id, member_id
                )
                is None
            ):
                return
            try:
                removed = await module.qs.withdraw_report(
                    module.guild.id,
                    channel_id,
                    phase_index,
                    member_id,
                    game_account,
                )
            except DatabaseError:
                _logger.exception(
                    "%s Failed to withdraw Qs report.", log_guild(module.guild)
                )
                await send_followup(
                    interaction, t(interaction, "qs.event.database_failed")
                )
                return
            if not removed:
                await send_followup(
                    interaction, t(interaction, "qs.event.withdraw_missing")
                )
                return
            update = module.publisher.queue_update(channel_id, phase_index, bases=True)
            signup_updates = tuple(
                module.publisher.queue_update(channel_id, signup_phase)
                for signup_phase in await module.qs.signup_phases(
                    module.guild.id, channel_id, member_id, game_account
                )
            )
        refreshed = all(
            await asyncio.gather(
                *(asyncio.shield(task) for task in {update, *signup_updates})
            )
        )
        await send_followup(
            interaction,
            t(interaction, "qs.event.withdrawn")
            + ("" if refreshed else "\n" + t(interaction, "qs.event.refresh_failed")),
        )
