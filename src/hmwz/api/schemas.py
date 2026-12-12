"""Request and response models for the bot API."""

from __future__ import annotations

from pydantic import BaseModel, Field, model_validator


class QsPhaseResponse(BaseModel):
    """Public schedule information for one QS phase."""

    index: int
    starts_at: int
    ends_at: int


class QsEventResponse(BaseModel):
    """Public configuration and report state for one QS event."""

    guild_id: int
    channel_id: int
    date: str
    state: str
    eruption_start: int
    eruption_end: int
    report_count: int
    phases: list[QsPhaseResponse]


class BaseReportRequest(BaseModel):
    """Identity and phase for one externally submitted base report."""

    phase_index: int = Field(ge=1, le=5)
    discord_user: int = Field(gt=0)
    game_account: str = Field(max_length=100)

    @model_validator(mode="after")
    def normalize_account(self) -> BaseReportRequest:
        """Normalize an optional account while retaining it as a required field."""
        self.game_account = self.game_account.strip()
        return self


class BaseReportResponse(BaseModel):
    """Result returned after a report has been persisted."""

    guild_id: int
    channel_id: int
    phase_index: int
    member_id: int
    game_account: str | None
    refreshed: bool
    notified: bool
