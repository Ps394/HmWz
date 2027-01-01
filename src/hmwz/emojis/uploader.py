"""Synchronize active module assets with Discord application emojis."""

from __future__ import annotations

import asyncio
import logging
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import discord

from .contracts import CORE_EMOJI_PACK, EmojiRegistry, EmojiSymbol

_logger = logging.getLogger(__name__)
ASSET_DIRECTORY: Final[Path] = Path(__file__).parent / "assets"
MAX_IMAGE_BYTES: Final[int] = 256 * 1024
_IMAGE_SUFFIXES: Final[frozenset[str]] = frozenset({".png", ".jpg", ".jpeg", ".gif"})


@dataclass(frozen=True, slots=True)
class UploadResult:
    """Report created, reused, and failed emoji names for one synchronization."""

    created: tuple[str, ...] = ()
    reused: tuple[str, ...] = ()
    updated: tuple[str, ...] = ()
    failed: tuple[str, ...] = ()


class EmojiUploader:
    """Upload active assets and retain application emoji mentions per client."""

    def __init__(
        self,
        client: discord.Client,
        asset_directory: Path | None = None,
        *,
        registry: EmojiRegistry | None = None,
    ) -> None:
        self.client = client
        self.asset_directory = asset_directory
        self.registry = registry or EmojiRegistry((), base_packs=(CORE_EMOJI_PACK,))
        self.mentions: dict[str, str] = {}
        self._legacy_names: set[str] = set()
        self._lock = asyncio.Lock()

    async def sync(self) -> UploadResult:
        """Synchronize configured assets while preserving existing uploads."""
        async with self._lock:
            return await self._sync()

    async def _sync(self) -> UploadResult:
        self.mentions.clear()
        try:
            existing = await self.client.fetch_application_emojis()
        except (
            discord.HTTPException,
            discord.RateLimited,
            discord.MissingApplicationID,
        ):
            _logger.exception("Failed to fetch application emojis; using Unicode.")
            return UploadResult(failed=("application",))
        self.mentions.update(
            (emoji.name.lower(), str(emoji)) for emoji in existing if emoji.available
        )

        assets: tuple[EmojiSymbol, ...] = self.registry.assets
        legacy_assets: tuple[Path, ...] = ()
        if self.asset_directory is not None:
            try:
                legacy_assets = tuple(
                    sorted(
                        asset
                        for asset in self.asset_directory.iterdir()
                        if asset.is_file() and asset.suffix.lower() in _IMAGE_SUFFIXES
                    )
                )
            except OSError:
                _logger.exception(
                    "Failed to read emoji assets: %s", self.asset_directory
                )
                return UploadResult(failed=("assets",))

        legacy_names = tuple(asset.stem for asset in legacy_assets)
        legacy_counts = Counter(name.lower() for name in legacy_names)
        self._legacy_names = {
            name.lower()
            for name in legacy_names
            if re.fullmatch(r"[A-Za-z0-9_]{2,32}", name) is not None
            and legacy_counts[name.lower()] == 1
        }
        configured_names = {symbol.asset_name for symbol in assets}
        collisions = self._legacy_names.intersection(configured_names)
        if collisions:
            names = ", ".join(sorted(collisions))
            raise ValueError(
                f"Legacy emoji assets conflict with active packs: {names}."
            )

        created: list[str] = []
        reused: list[str] = []
        updated: list[str] = []
        failed: list[str] = []

        for symbol in assets:
            outcome = await self._sync_asset(
                name=symbol.asset_name,
                asset=symbol.asset_path,
                refresh=symbol.refresh,
                existing=existing,
            )
            if outcome is not None:
                {
                    "created": created,
                    "reused": reused,
                    "updated": updated,
                    "failed": failed,
                }[outcome[0]].append(outcome[1])

        for asset in legacy_assets:
            name = asset.stem
            if (
                re.fullmatch(r"[A-Za-z0-9_]{2,32}", name) is None
                or legacy_counts[name.lower()] > 1
            ):
                _logger.error("Invalid or duplicate emoji asset name: %s", asset.name)
                failed.append(asset.name)
                continue
            outcome = await self._sync_asset(
                name=name,
                asset=asset,
                refresh=False,
                existing=existing,
            )
            if outcome is not None:
                {
                    "created": created,
                    "reused": reused,
                    "updated": updated,
                    "failed": failed,
                }[outcome[0]].append(outcome[1])

        result = UploadResult(
            tuple(created), tuple(reused), tuple(updated), tuple(failed)
        )
        _logger.info(
            "Application emojis: %s created, %s reused, %s updated, %s failed.",
            len(created),
            len(reused),
            len(updated),
            len(failed),
        )
        return result

    async def _sync_asset(
        self,
        *,
        name: str,
        asset: Path | None,
        refresh: bool,
        existing: list[discord.Emoji],
    ) -> tuple[str, str] | None:
        if asset is None:
            return "failed", name
        existing_emoji = next(
            (emoji for emoji in existing if emoji.name.lower() == name.lower()),
            None,
        )
        if existing_emoji is not None and refresh:
            try:
                await existing_emoji.delete()
                self.mentions.pop(name.lower(), None)
            except (discord.HTTPException, discord.MissingApplicationID):
                _logger.exception("Failed to refresh emoji %s.", name)
                return "failed", name
        elif name.lower() in self.mentions:
            return "reused", name
        elif existing_emoji is not None:
            _logger.error("Application emoji %s exists but is unavailable.", name)
            return "failed", name

        try:
            image = await asyncio.to_thread(self._read_image, asset)
            emoji = await self.client.create_application_emoji(name=name, image=image)
        except (
            OSError,
            ValueError,
            discord.HTTPException,
            discord.RateLimited,
            discord.MissingApplicationID,
        ):
            _logger.exception("Failed to upload emoji %s; using Unicode.", name)
            return "failed", name
        if not emoji.available:
            _logger.error("Uploaded application emoji %s is unavailable.", name)
            return "failed", name
        self.mentions[name.lower()] = str(emoji)
        if existing_emoji is None:
            return "created", name
        return "updated", name

    def resolve_mention(self, name: str) -> tuple[str, str] | None:
        """Resolve an active symbol or legacy asset name to mention and fallback."""
        normalized = name.lower()
        try:
            symbol = self.registry.get(normalized)
        except KeyError:
            if normalized in self._legacy_names:
                mention = self.mentions.get(normalized)
                if mention is not None:
                    return mention, normalized
            return None
        mention = self.mentions.get(symbol.asset_name.lower())
        return mention or symbol.fallback, symbol.fallback

    @staticmethod
    def _read_image(asset: Path) -> bytes:
        with asset.open("rb") as source:
            image = source.read(MAX_IMAGE_BYTES + 1)
        if not image or len(image) > MAX_IMAGE_BYTES:
            raise ValueError("Emoji images must be nonempty and at most 256 KiB.")
        if not (
            image.startswith(b"\x89PNG\r\n\x1a\n")
            or image.startswith(b"\xff\xd8\xff")
            or image.startswith((b"GIF87a", b"GIF89a"))
        ):
            raise ValueError("Emoji images must be PNG, JPEG, or GIF.")
        return image
