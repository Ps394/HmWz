"""Slash command group for client-owned snapshot configuration."""

from __future__ import annotations

from discord.app_commands import Group, checks, locale_str

from .config import config

__all__ = ["SnapshotGroup"]


@checks.has_permissions(manage_guild=True)
class SnapshotGroup(Group):
    """Group shared snapshot commands."""

    def __init__(self) -> None:
        super().__init__(
            name="snapshot",
            description=locale_str(
                "Snapshot configuration", key="snapshot.description"
            ),
        )
        self.add_command(config)
