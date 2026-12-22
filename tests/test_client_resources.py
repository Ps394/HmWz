from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock, Mock

import discord
import pytest

from hmwz.client.resources import DiscordResources, MessageSpec


@pytest.mark.asyncio
async def test_persistent_message_is_recreated_and_saved_after_deletion() -> None:
    original = Mock(spec=discord.Message)
    original.id = 501
    replacement = Mock(spec=discord.Message)
    replacement.id = 502
    target = Mock(spec=discord.TextChannel)
    target.fetch_message = AsyncMock(return_value=original)
    target.send = AsyncMock(return_value=replacement)
    client = cast(discord.Client, SimpleNamespace(add_view=Mock()))
    resources = DiscordResources(client)
    save_id = AsyncMock(return_value=True)

    await resources.publish_message(
        key="test:123:overview",
        target=target,
        message_id=501,
        spec=MessageSpec(content="Current"),
        write_id=save_id,
    )
    target.fetch_message.side_effect = discord.NotFound(
        SimpleNamespace(status=404, reason="Not found"), "Missing"
    )

    assert await resources.restore_deleted_messages({501})

    save_id.assert_any_await(None)
    save_id.assert_awaited_with(502)
    target.send.assert_awaited_once_with(content="Current")


@pytest.mark.asyncio
async def test_persistent_view_is_registered_with_replacement_message() -> None:
    message = Mock(spec=discord.Message)
    message.id = 601
    replacement_view = Mock(spec=discord.ui.View)
    target = Mock(spec=discord.TextChannel)
    target.send = AsyncMock(return_value=message)
    client = cast(discord.Client, SimpleNamespace(add_view=Mock()))
    resources = DiscordResources(client)

    await resources.publish_message(
        key="test:123:view",
        target=target,
        message_id=None,
        spec=MessageSpec(content="Controls", view=replacement_view),
        write_id=AsyncMock(return_value=True),
    )

    client.add_view.assert_called_once_with(replacement_view, message_id=601)
