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
    member_id: int | None = Field(default=None, gt=0)
    game_account: str | None = Field(default=None, min_length=1, max_length=100)
    display_name: str | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def require_identity(self) -> BaseReportRequest:
        """Require an account or Discord member as the report identity."""
        if self.member_id is None and self.game_account is None:
            raise ValueError("member_id or game_account must be provided")
        if self.game_account is not None:
            self.game_account = self.game_account.strip()
            if not self.game_account:
                raise ValueError("game_account must not be blank")
        if self.display_name is not None:
            self.display_name = self.display_name.strip()
            if not self.display_name:
                raise ValueError("display_name must not be blank")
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
