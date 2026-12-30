"""Guild-wide game-account management shared by registration modules."""

from pathlib import Path

from hmwz.i18n import register_translations

from . import repositories

__all__ = ["repositories"]

register_translations(Path(__file__).parent / "i18n")
