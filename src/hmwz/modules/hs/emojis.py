"""Emoji contribution owned by the Hades Star donation integration."""

from pathlib import Path

from hmwz.emojis.contracts import EmojiPack, EmojiSymbol

_ASSET_DIRECTORY = Path(__file__).parent / "assets"

EMOJI_PACK = EmojiPack(
    key="hs.donation",
    owner="hs",
    symbols=(
        EmojiSymbol(
            "credit",
            "🪙",
            asset_path=_ASSET_DIRECTORY / "credit.png",
        ),
        EmojiSymbol(
            "crystal",
            "💎",
            asset_path=_ASSET_DIRECTORY / "cristall.png",
            aliases=("cristall",),
        ),
    ),
)
