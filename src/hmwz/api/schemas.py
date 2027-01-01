"""Shared request and response models for the HmWz API."""

from __future__ import annotations

from pydantic import BaseModel


class ErrorResponse(BaseModel):
    """Common FastAPI HTTP error response model."""

    detail: str
