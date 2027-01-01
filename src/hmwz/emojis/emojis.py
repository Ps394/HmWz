"""Resolve application emojis and Unicode fallbacks for active modules."""

from __future__ import annotations

import re
from typing import Final

import discord

from .contracts import CORE_EMOJI_PACK, EmojiRegistry
from .uploader import EmojiUploader

SUCCESS: Final[str] = "✅"
ERROR: Final[str] = "❌"
WARNING: Final[str] = "⚠️"
INFO: Final[str] = "ℹ️"
SETUP: Final[str] = "⚙️"
RESET: Final[str] = "♻️"
SAVE: Final[str] = "💾"
DELETE: Final[str] = "🗑️"

NEXT: Final[str] = "➡️"
PREVIOUS: Final[str] = "⬅️"
UP: Final[str] = "⬆️"
DOWN: Final[str] = "⬇️"
HOME: Final[str] = "🏠"
BACK: Final[str] = "↩️"
FORWARD: Final[str] = "↪️"
MENU: Final[str] = "📋"

_CORE_REGISTRY = EmojiRegistry((), base_packs=(CORE_EMOJI_PACK,))


def _uploader(
    context: discord.Client | discord.Interaction | discord.Guild | None,
) -> EmojiUploader | None:
    client: discord.Client | None
    if isinstance(context, discord.Interaction):
        client = context.client
    elif isinstance(context, discord.Guild):
        client = context._state._get_client()
    else:
        client = context
    uploader = getattr(client, "emoji_uploader", None)
    return uploader if isinstance(uploader, EmojiUploader) else None


def get(
    name: str,
    context: discord.Client | discord.Interaction | discord.Guild | None = None,
) -> str:
    """Resolve an active symbol, preferring an uploaded application emoji."""
    uploader = _uploader(context)
    if uploader is not None:
        resolved = uploader.resolve_mention(name)
        if resolved is not None:
            return resolved[0]
        raise KeyError(f"Unknown emoji symbol {name!r}.")
    return _CORE_REGISTRY.get(name).fallback


def render(
    text: str,
    context: discord.Client | discord.Interaction | discord.Guild | None = None,
) -> str:
    """Replace active Unicode fallbacks with available custom emoji mentions."""
    uploader = _uploader(context)
    registry = uploader.registry if uploader is not None else _CORE_REGISTRY
    if not registry.fallbacks:
        return text
    pattern = re.compile("|".join(re.escape(value) for value in registry.fallbacks))

    def replace(match: re.Match[str]) -> str:
        symbol_name = registry.symbol_name_for_fallback(match.group())
        if symbol_name is None:
            return match.group()
        return get(symbol_name, context)

    return pattern.sub(replace, text)
