"""FastAPI routes contributed by the Hades-Star QS module."""

from __future__ import annotations

import logging
from typing import Annotated

import discord
from fastapi import APIRouter, HTTPException, Path, status
from sqlalchemy.exc import SQLAlchemyError

from hmwz.modules.hs.qs.module import QsModule
from hmwz.modules.hs.qs.phases.bases.service import (
    QsEventUnavailable,
    QsPhaseNotStarted,
    QsPhaseUnavailable,
)
from hmwz.modules.hs.qs.repositories.bases import (
    BaseLimitReached,
    DuplicateBaseReport,
    InvalidGameAccount,
)
from hmwz.modules.protocols import ApplicationContext

from .schemas import (
    BaseReportRequest,
    BaseReportResponse,
    QsEventResponse,
    QsPhaseResponse,
)

_logger = logging.getLogger(__name__)


def create_router(client: ApplicationContext) -> APIRouter:
    """Create the QS router bound to the running Discord client."""
    router = APIRouter()

    async def get_qs_module(
        guild_id: int,
    ) -> tuple[discord.Guild, QsModule]:
        guild = client.get_guild(guild_id)
        if guild is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="The bot is not connected to this guild.",
            )
        try:
            module = await client.module_manager.get_module(guild, QsModule)
        except LookupError as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="The QS module is not available for this guild.",
            ) from error
        return guild, module

    @router.get(
        "/guilds/{guild_id}/events",
        response_model=list[QsEventResponse],
    )
    async def qs_events(
        guild_id: Annotated[int, Path(gt=0)],
    ) -> list[QsEventResponse]:
        """List active and maintenance QS events available in one guild."""
        guild, module = await get_qs_module(guild_id)
        events: list[QsEventResponse] = []
        for configuration in await module.qs.all(guild.id):
            phases = await module.qs.phases(guild.id, configuration.channel_id)
            reports = await module.qs.reports(guild.id, configuration.channel_id)
            events.append(
                QsEventResponse(
                    guild_id=guild.id,
                    channel_id=configuration.channel_id,
                    date=configuration.date,
                    state=configuration.state,
                    eruption_start=configuration.eruption_start,
                    eruption_end=configuration.eruption_end,
                    report_count=len(reports),
                    phases=[
                        QsPhaseResponse(
                            index=phase.index,
                            starts_at=phase.starts_at,
                            ends_at=phase.ends_at,
                        )
                        for phase in phases
                    ],
                )
            )
        return events

    @router.post(
        "/guilds/{guild_id}/channels/{channel_id}/base-reports",
        response_model=BaseReportResponse,
        status_code=status.HTTP_201_CREATED,
    )
    async def report_base(
        guild_id: Annotated[int, Path(gt=0)],
        channel_id: Annotated[int, Path(gt=0)],
        payload: BaseReportRequest,
    ) -> BaseReportResponse:
        """Persist one QS base report submitted by a trusted external bot."""
        guild, module = await get_qs_module(guild_id)
        member = guild.get_member(payload.discord_user)
        if member is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="The Discord user was not found in this guild.",
            )
        game_account = payload.game_account or None
        try:
            result = await module.bases.record_base(
                channel_id,
                payload.phase_index,
                member.id,
                game_account,
                member.display_name,
            )
        except QsEventUnavailable as error:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
            ) from error
        except QsPhaseUnavailable as error:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail=str(error)
            ) from error
        except QsPhaseNotStarted as error:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail=str(error)
            ) from error
        except InvalidGameAccount as error:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(error)
            ) from error
        except (DuplicateBaseReport, BaseLimitReached) as error:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail=str(error)
            ) from error
        except SQLAlchemyError:
            _logger.exception(
                "Failed to save API QS report for guild %s, channel %s.",
                guild.id,
                channel_id,
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="The report could not be saved.",
            ) from None
        return BaseReportResponse(
            guild_id=guild.id,
            channel_id=channel_id,
            phase_index=payload.phase_index,
            member_id=member.id,
            game_account=game_account,
            refreshed=result.refreshed,
            notified=result.notified,
        )

    return router
