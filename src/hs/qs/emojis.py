"""Emoji contribution owned by the Hades-Star QS module."""

from pathlib import Path

from hmwz.emojis.contracts import EmojiPack, EmojiSymbol

_ASSET_DIRECTORY = Path(__file__).parent / "assets"

EMOJI_PACK = EmojiPack(
    key="qs",
    owner="hs",
    symbols=(
        EmojiSymbol(
            "qs",
            "⭐",
            asset_path=_ASSET_DIRECTORY / "qs.png",
        ),
        EmojiSymbol(
            "qs_station",
            "🎯",
            asset_path=_ASSET_DIRECTORY / "qs-station.png",
            aliases=("qs-station",),
            refresh=True,
        ),
        EmojiSymbol(
            "qs_station_destroyed",
            "💥",
            asset_path=_ASSET_DIRECTORY / "qs-station-destroyed.png",
            aliases=("qs-station-destroyed",),
            refresh=True,
        ),
        EmojiSymbol(
            "crystal",
            "💎",
            asset_path=_ASSET_DIRECTORY.parent.parent / "assets" / "cristall.png",
            aliases=("cristall",),
        ),
    ),
)
