from pathlib import Path

from hmwz.i18n import register_translations

from .module import WzModule  # noqa: E402
from . import commands  # noqa: E402

__all__ = ["WzModule", "commands"]

register_translations(Path(__file__).parent / "i18n")
