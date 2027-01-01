"""Command contributions for the QS eruption domain."""

from discord import app_commands

from .remove import remove
from .report import report
from .reset import reset
from .setup import setup
from .withdraw import withdraw

__all__ = ["ERUPTION_COMMANDS"]


ERUPTION_COMMANDS: tuple[app_commands.Command, ...] = (
    report,
    withdraw,
    setup,
    remove,
    reset,
)
