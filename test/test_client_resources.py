from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock

import discord
import pytest

from hmwz.client.resources import DiscordResources, MessageSpec


class ResourceClient:
    def __init__(self) -> None:
        self.views: list[discord.ui.View] = []

    def add_view(self, view: discord.ui.View, *, message_id: int) -> None:
        if view.is_finished():
            raise ValueError("View is already finished.")
        self.views.append(view)


@pytest.mark.asyncio
async def test_publish_message_reuses_registered_view_without_stopping_it() -> None:
    client = ResourceClient()
    resources = DiscordResources(cast(object, client))
    view = discord.ui.View(timeout=None)
    message = cast(
        discord.Message,
        SimpleNamespace(id=123, edit=AsyncMock(return_value=None)),
    )
    target = cast(
        discord.TextChannel,
        SimpleNamespace(id=456, send=AsyncMock(return_value=message)),
    )
    write_id = AsyncMock(return_value=True)

    await resources.publish_message(
        key="test:overview",
        target=target,
        message_id=None,
        spec=MessageSpec(view=view),
        write_id=write_id,
    )
    await resources.publish_message(
        key="test:overview",
        target=target,
        message_id=message.id,
        spec=MessageSpec(view=view),
        write_id=write_id,
        matches=lambda *_: True,
        known_message=message,
    )

    assert client.views == [view]
    assert not view.is_finished()
