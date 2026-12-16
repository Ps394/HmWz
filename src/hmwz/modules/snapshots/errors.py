"""Explicit failures produced by the shared snapshot infrastructure."""

from __future__ import annotations


class SnapshotError(Exception):
    """Base class for expected snapshot failures."""

    def __init__(self, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class SnapshotConfigurationError(SnapshotError):
    """A channel or route is missing, unavailable, or invalid."""


class SnapshotDownloadError(SnapshotError):
    """Downloading or decoding a snapshot failed."""


class SnapshotValidationError(SnapshotError):
    """Downloaded content is not an accepted JSON snapshot."""


class SnapshotPermissionError(SnapshotConfigurationError):
    """The bot cannot access the configured channel."""


class SnapshotProcessorError(SnapshotError):
    """No processor or a failing processor was available."""
