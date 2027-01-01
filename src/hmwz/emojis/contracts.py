"""Contracts and aggregation for module-provided emoji contributions."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
import re
from typing import Any

_SYMBOL_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_-]*$")
_DISCORD_NAME_PATTERN = re.compile(r"^[A-Za-z0-9_]{2,32}$")


class EmojiConfigurationError(RuntimeError):
    """Raised when active emoji contributions cannot be composed safely."""


@dataclass(frozen=True, slots=True)
class EmojiSymbol:
    """Define one resolvable symbol and its optional uploaded asset."""

    name: str
    fallback: str
    asset_path: Path | None = None
    aliases: tuple[str, ...] = ()
    refresh: bool = False

    def __post_init__(self) -> None:
        """Validate the stable symbol and its Discord upload settings."""
        if not _SYMBOL_NAME_PATTERN.fullmatch(self.name):
            raise ValueError(
                f"Emoji symbol {self.name!r} must be lowercase snake/kebab case."
            )
        if not self.fallback:
            raise ValueError(f"Emoji symbol {self.name!r} requires a fallback.")
        invalid_aliases = [
            alias for alias in self.aliases if not _SYMBOL_NAME_PATTERN.fullmatch(alias)
        ]
        if invalid_aliases:
            raise ValueError(
                f"Emoji symbol {self.name!r} contains invalid aliases: "
                f"{', '.join(invalid_aliases)}."
            )
        if len(self.aliases) != len(set(self.aliases)):
            raise ValueError(f"Emoji symbol {self.name!r} contains duplicate aliases.")
        if self.name in self.aliases:
            raise ValueError(
                f"Emoji symbol {self.name!r} cannot include itself as an alias."
            )
        if self.asset_path is not None:
            object.__setattr__(self, "asset_path", Path(self.asset_path))
            if _DISCORD_NAME_PATTERN.fullmatch(self.asset_name) is None:
                raise ValueError(
                    f"Emoji asset {self.asset_path.name!r} is not a valid "
                    "Discord asset name."
                )
        elif self.refresh:
            raise ValueError(
                f"Emoji symbol {self.name!r} cannot refresh without an asset."
            )

    @property
    def asset_name(self) -> str:
        """Return the Discord-compatible name used for uploads and mentions."""
        if self.asset_path is None:
            return self.name
        return self.asset_path.stem.replace("-", "_")


@dataclass(frozen=True, slots=True)
class EmojiPack:
    """Group emoji symbols owned by one module contribution."""

    key: str
    owner: str
    symbols: tuple[EmojiSymbol, ...]

    def __post_init__(self) -> None:
        """Validate pack identity and ensure it is not empty."""
        if not self.key:
            raise ValueError("Emoji pack key must not be empty.")
        if not self.owner:
            raise ValueError("Emoji pack owner must not be empty.")
        if not self.symbols:
            raise ValueError("Emoji pack must contain at least one symbol.")


class EmojiRegistry:
    """Resolve active emoji symbols and expose their upload assets."""

    def __init__(
        self, packs: Iterable[EmojiPack], *, base_packs: Iterable[EmojiPack] = ()
    ) -> None:
        all_packs = (*tuple(base_packs), *tuple(packs))
        pack_owners: dict[str, str] = {}
        names: dict[str, EmojiSymbol] = {}
        owners: dict[str, str] = {}
        asset_owners: dict[str, EmojiSymbol] = {}
        fallback_owners: dict[str, str] = {}
        fallback_names: dict[str, str] = {}

        for pack in all_packs:
            pack_owner = pack_owners.get(pack.key)
            if pack_owner is not None:
                raise EmojiConfigurationError(
                    f"Emoji pack {pack.key!r} from {pack.owner!r} conflicts with "
                    f"{pack_owner!r}."
                )
            pack_owners[pack.key] = pack.owner

            for symbol in pack.symbols:
                for name in (symbol.name, *symbol.aliases):
                    owner = owners.get(name)
                    if owner is not None:
                        raise EmojiConfigurationError(
                            f"Emoji symbol {name!r} from {pack.owner!r} conflicts "
                            f"with {owner!r}."
                        )
                    names[name] = symbol
                    owners[name] = pack.owner

                fallback_owner = fallback_owners.get(symbol.fallback)
                if fallback_owner is not None:
                    raise EmojiConfigurationError(
                        f"Emoji fallback {symbol.fallback!r} from {pack.owner!r} "
                        f"conflicts with {fallback_owner!r}."
                    )
                fallback_names[symbol.fallback] = symbol.name
                fallback_owners[symbol.fallback] = pack.owner

                if symbol.asset_path is not None:
                    asset_owner = asset_owners.get(symbol.asset_name)
                    if asset_owner is not None:
                        raise EmojiConfigurationError(
                            f"Emoji asset name {symbol.asset_name!r} from "
                            f"{pack.owner!r} conflicts with an existing asset."
                        )
                    asset_owners[symbol.asset_name] = symbol
                    if not symbol.asset_path.is_file():
                        raise EmojiConfigurationError(
                            f"Emoji asset for {symbol.name!r} does not exist: "
                            f"{symbol.asset_path}."
                        )

        for asset_name, asset_symbol in asset_owners.items():
            owner_symbol = names.get(asset_name)
            if owner_symbol is not None and owner_symbol is not asset_symbol:
                raise EmojiConfigurationError(
                    f"Emoji asset name {asset_name!r} conflicts with a symbol."
                )

        self._symbols = names
        self._fallback_names = fallback_names
        self._assets = tuple(
            symbol
            for pack in all_packs
            for symbol in pack.symbols
            if symbol.asset_path is not None
        )

    def get(self, name: str) -> EmojiSymbol:
        """Resolve a canonical symbol name or active alias."""
        normalized = name.lower()
        try:
            return self._symbols[normalized]
        except KeyError as error:
            raise KeyError(f"Unknown emoji symbol {name!r}.") from error

    def symbol_name_for_fallback(self, fallback: str) -> str | None:
        """Return the symbol represented by one active fallback."""
        return self._fallback_names.get(fallback)

    @property
    def fallbacks(self) -> tuple[str, ...]:
        """Return active fallbacks, longest first for safe text replacement."""
        return tuple(sorted(self._fallback_names, key=len, reverse=True))

    @property
    def assets(self) -> tuple[EmojiSymbol, ...]:
        """Return asset-bearing symbols in deterministic declaration order."""
        return tuple(sorted(self._assets, key=lambda symbol: symbol.asset_name))


CORE_EMOJI_PACK = EmojiPack(
    key="hmwz.core",
    owner="hmwz",
    symbols=(
        EmojiSymbol("success", "✅"),
        EmojiSymbol("error", "❌"),
        EmojiSymbol("warning", "⚠️"),
        EmojiSymbol("info", "ℹ️"),
        EmojiSymbol("setup", "⚙️"),
        EmojiSymbol("reset", "♻️"),
        EmojiSymbol("save", "💾"),
        EmojiSymbol("delete", "🗑️"),
        EmojiSymbol("next", "➡️"),
        EmojiSymbol("previous", "⬅️"),
        EmojiSymbol("up", "⬆️"),
        EmojiSymbol("down", "⬇️"),
        EmojiSymbol("home", "🏠"),
        EmojiSymbol("back", "↩️"),
        EmojiSymbol("forward", "↪️"),
        EmojiSymbol("menu", "📋"),
    ),
)


def resolve_emoji_pack(reference: EmojiPack | str) -> EmojiPack:
    """Resolve an emoji pack object or a lazy ``module:attribute`` reference."""
    value: Any = reference
    if isinstance(reference, str):
        module_name, separator, attribute_name = reference.partition(":")
        if not separator or not module_name or not attribute_name:
            raise EmojiConfigurationError(
                f"Emoji pack reference {reference!r} must use 'module:attribute'."
            )
        try:
            value = getattr(import_module(module_name), attribute_name)
        except (ImportError, AttributeError, ValueError) as error:
            raise EmojiConfigurationError(
                f"Failed to resolve emoji pack {reference!r}."
            ) from error
    if not isinstance(value, EmojiPack):
        raise EmojiConfigurationError(
            f"Emoji contribution {reference!r} is not an EmojiPack."
        )
    return value


def prepare_emoji_contributions(
    descriptors: Iterable[object],
) -> EmojiRegistry:
    """Validate and aggregate emoji packs from active module descriptors."""
    packs: list[EmojiPack] = []
    for descriptor in descriptors:
        descriptor_key = getattr(descriptor, "key")
        for contribution in getattr(descriptor, "emojis"):
            pack = resolve_emoji_pack(contribution.value)
            if pack.key != contribution.key:
                raise EmojiConfigurationError(
                    f"Emoji pack key {pack.key!r} does not match contribution "
                    f"{contribution.key!r}."
                )
            if pack.owner != descriptor_key:
                raise EmojiConfigurationError(
                    f"Emoji pack {pack.key!r} belongs to {pack.owner!r}, "
                    f"not module {descriptor_key!r}."
                )
            packs.append(pack)
    return EmojiRegistry(packs, base_packs=(CORE_EMOJI_PACK,))
