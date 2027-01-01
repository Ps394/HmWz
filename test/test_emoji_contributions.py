"""Behavior tests for active module emoji contributions."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, call

import discord
import pytest

from hmwz.emojis import (
    EmojiConfigurationError,
    EmojiPack,
    EmojiRegistry,
    EmojiSymbol,
    EmojiUploader,
    UploadResult,
    emojis,
    prepare_emoji_contributions,
)
from hmwz.modules import (
    Contribution,
    ModuleConfigurationError,
    ModuleDescriptor,
    ModuleRegistry,
    bootstrap_modules,
)
from hmwz.modules.bundled import HMWZ_CORE_DESCRIPTOR
from bot import AVAILABLE_MODULE_DESCRIPTORS as BUNDLED_MODULE_DESCRIPTORS


def _write_image(path: Path) -> Path:
    path.write_bytes(b"\x89PNG\r\n\x1a\nimage")
    return path


def _descriptor(key: str, pack: EmojiPack) -> ModuleDescriptor:
    return ModuleDescriptor(
        key=key,
        display_name=f"Module {key}",
        version="1.0.0",
        emojis=(Contribution(key=pack.key, value=pack),),
    )


class _Emoji:
    def __init__(self, name: str) -> None:
        self.name = name
        self.available = True
        self.delete = AsyncMock()

    def __str__(self) -> str:
        return f"<:{self.name}:123>"


def test_core_registry_works_without_active_domain_packs() -> None:
    registry = prepare_emoji_contributions(())
    uploader = EmojiUploader(SimpleNamespace(), registry=registry)

    assert registry.get("success").fallback == "✅"
    assert registry.assets == ()
    assert uploader.resolve_mention("credit") is None
    assert emojis.get("success") == emojis.SUCCESS
    with pytest.raises(KeyError, match="credit"):
        emojis.get("credit")


def test_deactivated_pack_does_not_resolve_existing_application_emoji() -> None:
    client = discord.Client(intents=discord.Intents.none())
    uploader = EmojiUploader(
        client,
        registry=prepare_emoji_contributions(()),
    )
    uploader.mentions["credit"] = "<:credit:123>"
    client.emoji_uploader = uploader

    with pytest.raises(KeyError, match="credit"):
        emojis.get("credit", client)


def test_active_pack_resolves_alias_to_uploaded_asset(tmp_path: Path) -> None:
    asset = _write_image(tmp_path / "known-logo.png")
    pack = EmojiPack(
        key="currency",
        owner="currency",
        symbols=(
            EmojiSymbol(
                "currency",
                "🪙",
                asset_path=asset,
                aliases=("credit",),
            ),
        ),
    )
    registry = prepare_emoji_contributions((_descriptor("currency", pack),))
    client = discord.Client(intents=discord.Intents.none())
    uploader = EmojiUploader(client, registry=registry)
    uploader.mentions["known_logo"] = "<:known_logo:456>"
    client.emoji_uploader = uploader

    assert emojis.get("currency", client) == "<:known_logo:456>"
    assert emojis.get("credit", client) == "<:known_logo:456>"
    assert emojis.render("Cost: 🪙", client) == "Cost: <:known_logo:456>"


def test_symbol_and_alias_collisions_are_rejected() -> None:
    first = EmojiPack(
        key="first",
        owner="first",
        symbols=(EmojiSymbol("shared", "1️⃣", aliases=("legacy",)),),
    )
    second = EmojiPack(
        key="second",
        owner="second",
        symbols=(EmojiSymbol("other", "2️⃣", aliases=("shared",)),),
    )

    with pytest.raises(EmojiConfigurationError, match="symbol 'shared'"):
        prepare_emoji_contributions(
            (_descriptor("first", first), _descriptor("second", second))
        )

    second = EmojiPack(
        key="second",
        owner="second",
        symbols=(EmojiSymbol("legacy", "2️⃣"),),
    )
    with pytest.raises(EmojiConfigurationError, match="symbol 'legacy'"):
        prepare_emoji_contributions(
            (_descriptor("first", first), _descriptor("second", second))
        )


def test_discord_asset_name_collisions_are_rejected_before_upload(
    tmp_path: Path,
) -> None:
    first_path = _write_image(tmp_path / "shared-name.png")
    second_path = _write_image(tmp_path / "shared_name.png")
    packs = (
        _descriptor(
            "first",
            EmojiPack(
                key="first",
                owner="first",
                symbols=(EmojiSymbol("first_symbol", "1️⃣", asset_path=first_path),),
            ),
        ),
        _descriptor(
            "second",
            EmojiPack(
                key="second",
                owner="second",
                symbols=(EmojiSymbol("second_symbol", "2️⃣", asset_path=second_path),),
            ),
        ),
    )

    with pytest.raises(EmojiConfigurationError, match="asset name 'shared_name'"):
        prepare_emoji_contributions(packs)


def test_bootstrap_rejects_symbol_collision_with_active_registry_atomically() -> None:
    first = _descriptor(
        "first",
        EmojiPack(
            key="first",
            owner="first",
            symbols=(EmojiSymbol("shared", "1️⃣"),),
        ),
    )
    second = _descriptor(
        "second",
        EmojiPack(
            key="second",
            owner="second",
            symbols=(EmojiSymbol("shared", "2️⃣"),),
        ),
    )
    registry = bootstrap_modules((first,), ModuleRegistry())

    with pytest.raises(ModuleConfigurationError, match="symbol 'shared'"):
        bootstrap_modules((second,), registry)

    assert registry.descriptors == (first,)


def test_inactive_pack_assets_are_not_read(tmp_path: Path) -> None:
    missing = tmp_path / "missing.png"
    inactive = _descriptor(
        "inactive",
        EmojiPack(
            key="inactive",
            owner="inactive",
            symbols=(EmojiSymbol("missing", "❓", asset_path=missing),),
        ),
    )

    assert prepare_emoji_contributions(()).assets == ()
    with pytest.raises(EmojiConfigurationError, match="does not exist"):
        prepare_emoji_contributions((inactive,))


def test_bundled_hades_star_assets_are_only_prepared_when_hs_is_active() -> None:
    qs = next(
        descriptor
        for descriptor in BUNDLED_MODULE_DESCRIPTORS
        if descriptor.key == "hs"
    )
    registry = prepare_emoji_contributions((qs,))

    assert registry.get("qs-station").asset_name == "qs_station"
    assert registry.get("qs-station").asset_path is not None
    assert registry.get("credit").asset_path is not None


@pytest.mark.parametrize("hs_active", (False, True))
def test_bundled_modules_bootstrap_with_currency_emojis_owned_by_hs(
    monkeypatch: pytest.MonkeyPatch, hs_active: bool
) -> None:
    monkeypatch.setattr("hmwz.i18n.CommandLocalizations", {})
    monkeypatch.setattr("hmwz.i18n.RuntimeLocalizations", {})
    descriptors = (
        HMWZ_CORE_DESCRIPTOR,
        *(
            descriptor
            for descriptor in BUNDLED_MODULE_DESCRIPTORS
            if hs_active or descriptor.key != "hs"
        ),
    )

    modules = bootstrap_modules(descriptors, ModuleRegistry())
    registry = prepare_emoji_contributions(modules.descriptors)

    if hs_active:
        assert registry.get("credit").asset_path is not None
        assert registry.get("crystal").asset_path is not None
    else:
        with pytest.raises(KeyError, match="credit"):
            registry.get("credit")
        with pytest.raises(KeyError, match="crystal"):
            registry.get("crystal")


@pytest.mark.asyncio
async def test_uploader_processes_multiple_pack_assets(tmp_path: Path) -> None:
    first = _write_image(tmp_path / "first.png")
    second = _write_image(tmp_path / "second.png")
    registry = EmojiRegistry(
        (
            EmojiPack(
                key="first",
                owner="first",
                symbols=(EmojiSymbol("first_symbol", "1️⃣", asset_path=first),),
            ),
            EmojiPack(
                key="second",
                owner="second",
                symbols=(EmojiSymbol("second_symbol", "2️⃣", asset_path=second),),
            ),
        )
    )
    client = SimpleNamespace()
    client.fetch_application_emojis = AsyncMock(return_value=[])
    client.create_application_emoji = AsyncMock(
        side_effect=lambda *, name, image: _Emoji(name)
    )
    uploader = EmojiUploader(client, registry=registry)

    assert await uploader.sync() == UploadResult(created=("first", "second"))
    assert client.create_application_emoji.await_args_list == [
        call(name="first", image=first.read_bytes()),
        call(name="second", image=second.read_bytes()),
    ]


@pytest.mark.asyncio
async def test_upload_failure_remains_visible_and_does_not_stop_other_assets(
    tmp_path: Path,
) -> None:
    first = _write_image(tmp_path / "first.png")
    second = _write_image(tmp_path / "second.png")
    registry = EmojiRegistry(
        (
            EmojiPack(
                key="batch",
                owner="batch",
                symbols=(
                    EmojiSymbol("first_symbol", "1️⃣", asset_path=first),
                    EmojiSymbol("second_symbol", "2️⃣", asset_path=second),
                ),
            ),
        )
    )
    client = SimpleNamespace()
    client.fetch_application_emojis = AsyncMock(return_value=[])
    client.create_application_emoji = AsyncMock(
        side_effect=[OSError("broken"), _Emoji("second")]
    )
    uploader = EmojiUploader(client, registry=registry)

    assert await uploader.sync() == UploadResult(created=("second",), failed=("first",))
    assert uploader.resolve_mention("second_symbol") == ("<:second:123>", "2️⃣")


@pytest.mark.asyncio
async def test_refresh_behavior_comes_from_active_symbol(tmp_path: Path) -> None:
    asset = _write_image(tmp_path / "refreshable.png")
    registry = EmojiRegistry(
        (
            EmojiPack(
                key="refreshable",
                owner="refreshable",
                symbols=(
                    EmojiSymbol(
                        "refreshable_symbol",
                        "🔄",
                        asset_path=asset,
                        refresh=True,
                    ),
                ),
            ),
        )
    )
    existing = _Emoji("refreshable")
    client = SimpleNamespace()
    client.fetch_application_emojis = AsyncMock(return_value=[existing])
    client.create_application_emoji = AsyncMock(return_value=_Emoji("refreshable"))
    uploader = EmojiUploader(client, registry=registry)

    assert await uploader.sync() == UploadResult(updated=("refreshable",))
    existing.delete.assert_awaited_once()
