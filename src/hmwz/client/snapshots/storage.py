"""Client-owned bounded temporary storage for downloaded snapshots."""

from __future__ import annotations

import tempfile
from pathlib import Path
from datetime import UTC, datetime, timedelta


class TemporarySnapshotStore:
    """Store short-lived snapshots in a process-owned temporary directory."""

    def __init__(self, root: Path | None = None, *, retention_days: int = 14) -> None:
        self.root = root or Path(tempfile.gettempdir()) / "hmwz-snapshots"
        self.retention_days = retention_days

    def ensure_root(self, guild_id: int | None = None) -> Path:
        """Create the temporary root and optionally one guild directory."""
        self.root.mkdir(parents=True, exist_ok=True)
        if guild_id is not None:
            (self.root / str(guild_id)).mkdir(parents=True, exist_ok=True)
        return self.root

    async def save(
        self,
        guild_id: int,
        *,
        filename: str,
        content: bytes,
        message_id: int | None = None,
        attachment_id: int | None = None,
    ) -> str:
        """Write a sanitized temporary file and return its path."""
        safe_filename = Path(filename).name
        if not safe_filename or safe_filename in {".", ".."}:
            raise ValueError("Snapshot filename is invalid.")
        guild_directory = self.ensure_root(guild_id) / str(guild_id)
        path = guild_directory / safe_filename
        path.write_bytes(content)
        return str(path)

    def find_by_source(
        self,
        guild_id: int,
        *,
        message_id: int,
        attachment_id: int,
    ) -> Path | None:
        """Find a temporary file downloaded for one Discord source."""
        guild_directory = self.root / str(guild_id)
        if not guild_directory.is_dir():
            return None
        prefix = f"m{message_id}-a{attachment_id}-"
        matches = sorted(
            guild_directory.glob(f"{prefix}*"), key=lambda item: item.stat().st_mtime
        )
        return matches[-1] if matches else None

    async def purge_expired(self, *, now: datetime | None = None) -> int:
        """Delete temporary snapshots older than the retention window."""
        cutoff = (now or datetime.now(UTC)) - timedelta(days=self.retention_days)
        if not self.root.is_dir():
            return 0
        removed = 0
        cutoff_timestamp = cutoff.timestamp()
        for guild_directory in sorted(self.root.iterdir()):
            if not guild_directory.is_dir():
                continue
            for path in sorted(guild_directory.iterdir()):
                if path.is_file() and path.stat().st_mtime < cutoff_timestamp:
                    path.unlink()
                    removed += 1
        return removed

    async def remove(self, storage_path: str) -> bool:
        """Remove a file without allowing paths outside the configured root."""
        root = self.root.resolve()
        path = Path(storage_path).resolve()
        if root not in path.parents:
            raise ValueError("Snapshot temporary path is outside the storage root.")
        try:
            path.unlink()
        except FileNotFoundError:
            return False
        return True
