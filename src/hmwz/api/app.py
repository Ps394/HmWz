"""FastAPI application exposing selected bot capabilities to trusted clients."""

from __future__ import annotations

import logging
import secrets
from typing import TYPE_CHECKING, Annotated

import discord
from fastapi import Depends, FastAPI, HTTPException, Path, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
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

from .schemas import (
    BaseReportRequest,
    BaseReportResponse,
    QsEventResponse,
    QsPhaseResponse,
)

if TYPE_CHECKING:
    from hmwz.client import Client

_logger = logging.getLogger(__name__)
_bearer = HTTPBearer(auto_error=False)


def _authorize(
    token: str,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> None:
    """Validate the configured bearer token with constant-time comparison."""
    supplied = credentials.credentials if credentials is not None else ""
    if credentials is None or not secrets.compare_digest(supplied, token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )


def create_app(client: Client, *, token: str) -> FastAPI:
    """Create the authenticated API bound to a running Discord client."""
    if not token:
        raise ValueError("The API bearer token must not be empty.")

    app = FastAPI(
        title="HmWz Bot API",
        version="1.0.0",
        docs_url="/docs",
        redoc_url=None,
    )

    def authorize(
        credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
    ) -> None:
        _authorize(token, credentials)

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

    @app.get("/health", tags=["system"])
    async def health() -> dict[str, object]:
        """Return API and Discord readiness for operational checks."""
        return {
            "status": "ok",
            "discord_ready": client.is_ready(),
        }

    @app.get(
        "/api/v1/qs/guilds/{guild_id}/events",
        response_model=list[QsEventResponse],
        tags=["qs"],
    )
    async def qs_events(
        guild_id: Annotated[int, Path(gt=0)],
        _: None = Depends(authorize),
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

    @app.post(
        "/api/v1/qs/guilds/{guild_id}/channels/{channel_id}/base-reports",
        response_model=BaseReportResponse,
        status_code=status.HTTP_201_CREATED,
        tags=["qs"],
    )
    async def report_base(
        guild_id: Annotated[int, Path(gt=0)],
        channel_id: Annotated[int, Path(gt=0)],
        payload: BaseReportRequest,
        _: None = Depends(authorize),
    ) -> BaseReportResponse:
        """Persist one QS base report submitted by a trusted external bot."""
        guild, module = await get_qs_module(guild_id)
        member_id = payload.member_id
        if payload.game_account is not None and member_id is None:
            member_id = await module.game_accounts.member_for_account(
                guild_id=guild.id, account=payload.game_account
            )
            if member_id is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail="The game account is not linked in this guild.",
                )
        if member_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="member_id or game_account must identify a reporter.",
            )
        member = guild.get_member(member_id)
        display_name = payload.display_name or (
            member.display_name
            if member is not None
            else payload.game_account or f"Discord {member_id}"
        )
        try:
            result = await module.bases.record_base(
                channel_id,
                payload.phase_index,
                member_id,
                payload.game_account,
                display_name,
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
            member_id=member_id,
            game_account=payload.game_account,
            refreshed=result.refreshed,
            notified=result.notified,
        )

    return app


__all__ = ["create_app"]
