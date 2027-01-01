"""Emoji contribution owned by the FS Credit donation module."""

from pathlib import Path

from hmwz.emojis.contracts import EmojiPack, EmojiSymbol

_ASSET_DIRECTORY = Path(__file__).parent.parent / "assets"

EMOJI_PACK = EmojiPack(
    key="fs",
    owner="hs",
    symbols=(
        EmojiSymbol(
            "credit",
            "🪙",
            asset_path=_ASSET_DIRECTORY / "credit.png",
        ),
    ),
)
