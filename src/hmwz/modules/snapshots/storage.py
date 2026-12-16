"""Bounded local temporary storage for downloaded snapshots."""

from __future__ import annotations

import tempfile
from pathlib import Path


class TemporarySnapshotStore:
    """Store short-lived snapshots in a process-owned temporary directory."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = root or Path(tempfile.gettempdir()) / "hmwz-snapshots"

    async def save(self, guild_id: int, *, filename: str, content: bytes) -> str:
        """Write a sanitized temporary file and return its path."""
        safe_filename = Path(filename).name
        if not safe_filename or safe_filename in {".", ".."}:
            raise ValueError("Snapshot filename is invalid.")
        guild_directory = self.root / str(guild_id)
        guild_directory.mkdir(parents=True, exist_ok=True)
        path = guild_directory / safe_filename
        path.write_bytes(content)
        return str(path)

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
