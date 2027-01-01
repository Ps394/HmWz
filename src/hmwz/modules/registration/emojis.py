"""Emoji contribution owned by the registration module."""

from hmwz.emojis.contracts import EmojiPack, EmojiSymbol

EMOJI_PACK = EmojiPack(
    key="registration",
    owner="registration",
    symbols=(
        EmojiSymbol("register", "➕"),
        EmojiSymbol("reregister", "🔄"),
        EmojiSymbol("unregister", "➖"),
        EmojiSymbol("perma_registration", "🔒"),
        EmojiSymbol("normal_registration", "🔓"),
        EmojiSymbol("gamepad", "🎮"),
    ),
)
