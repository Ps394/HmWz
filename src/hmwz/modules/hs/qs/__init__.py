"""Independent Qs phase planning and base reporting."""

from pathlib import Path

from hmwz.i18n import register_translations

from .module import QsModule

__all__ = ["QsModule"]

register_translations(Path(__file__).parent / "i18n")
