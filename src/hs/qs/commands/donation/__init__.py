"""Command contributions for QS-owned Rush donations."""

from discord import app_commands

from .remove import remove
from .reset import reset
from .snapshot import snapshot

__all__ = ["DONATION_COMMANDS"]


DONATION_COMMANDS: tuple[app_commands.Command, ...] = (reset, remove, snapshot)
