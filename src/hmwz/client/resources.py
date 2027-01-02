"""Central lifecycle management for persistent Discord resources."""

from __future__ import annotations

import asyncio
import io
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
import logging
from typing import Any, Protocol, cast

import discord

from hmwz.ui.messages import delete_message, edit_message, send_message
from hmwz.ui.threads import (
    ArchiveDuration,
    create_thread,
    delete_thread,
    edit_thread,
    purge_messages,
)
from hmwz.utils.loaders import fetch_message, fetch_thread

_logger = logging.getLogger(__name__)

MessageIdWriter = Callable[[int | None], Awaitable[bool]]
ThreadIdWriter = Callable[[int], Awaitable[bool]]
MessageMatcher = Callable[[discord.Message, "MessageSpec"], bool]


@dataclass(frozen=True, slots=True)
class MessageSpec:
    """Discord message content supplied by a domain module."""

    content: str | None = None
    embed: discord.Embed | None = None
    embeds: Sequence[discord.Embed] | None = None
    view: discord.ui.View | None = None
    clear_view: bool = False
    allowed_mentions: discord.AllowedMentions | None = None
    attachment: tuple[str, bytes] | None = None

    def kwargs(self, *, editing: bool = False) -> dict[str, Any]:
        """Return Discord keyword arguments for this content."""
        kwargs: dict[str, Any] = {}
        if self.view is not None or self.clear_view:
            kwargs["view"] = self.view
        if self.allowed_mentions is not None:
            kwargs["allowed_mentions"] = self.allowed_mentions
        if self.content is not None:
            kwargs["content"] = self.content
        if self.embed is not None:
            kwargs["embed"] = self.embed
        if self.embeds is not None:
            kwargs["embeds"] = list(self.embeds)
        if self.attachment is not None:
            filename, data = self.attachment
            file = discord.File(io.BytesIO(data), filename=filename)
            if editing:
                kwargs["attachments"] = [file]
            else:
                kwargs["file"] = file
        return kwargs


@dataclass(frozen=True, slots=True)
class ThreadSpec:
    """Thread metadata supplied by a domain module."""

    name: str
    parent: discord.TextChannel
    type: discord.ChannelType = discord.ChannelType.public_thread
    auto_archive_duration: ArchiveDuration = 10080
    reason: str | None = None
    locked: bool = False


@dataclass(slots=True)
class _ManagedMessage:
    target: discord.TextChannel | discord.Thread
    message_id: int
    spec: MessageSpec
    write_id: MessageIdWriter


@dataclass(slots=True)
class _ManagedThread:
    thread_id: int
    spec: ThreadSpec
    write_id: ThreadIdWriter
    clear_id: Callable[[], Awaitable[bool]]
    after_restore: Callable[[discord.Thread], Awaitable[None]] | None


class DiscordResources:
    """Own persistent Discord message and thread lifecycles for the client."""

    def __init__(self, client: _ResourceClient) -> None:
        self.client = client
        self._messages: dict[str, _ManagedMessage] = {}
        self._threads: dict[str, _ManagedThread] = {}
        self._views: dict[int, discord.ui.View] = {}
        self._view_keys: dict[int, str] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    def lock(self, key: str) -> asyncio.Lock:
        """Return the shared lock for one logical Discord resource scope."""
        lock = self._locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[key] = lock
            _logger.debug("Registered Discord resource lock %s.", key)
        return lock

    async def publish_message(
        self,
        *,
        key: str,
        target: discord.TextChannel | discord.Thread,
        message_id: int | None,
        spec: MessageSpec,
        write_id: MessageIdWriter,
        matches: MessageMatcher | None = None,
        load: Callable[..., Awaitable[discord.Message]] = fetch_message,
        known_message: discord.Message | None = None,
    ) -> discord.Message:
        """Create or update a persistent message and register its current state."""
        if spec.view is not None and spec.view.is_finished():
            raise RuntimeError(f"Cannot publish managed message {key} with finished view.")

        message: discord.Message | None = None
        if known_message is not None and known_message.id == message_id:
            message = known_message
        elif message_id is not None:
            try:
                message = await load(target, message_id, raise_on_error=True)
            except discord.NotFound:
                self.stop_view(message_id)
                self._messages.pop(key, None)
                if not await write_id(None):
                    raise RuntimeError(f"Failed to forget managed message {key}.")

        action = "reused"
        result: discord.Message | None
        if message is not None and matches is not None and matches(message, spec):
            result = message
        elif message is None:
            action = "created"
            result = await send_message(target, **spec.kwargs())
        else:
            action = "updated"
            edited = await edit_message(message, **spec.kwargs(editing=True))
            result = message if edited is not None else None
        if result is None:
            raise RuntimeError(f"Failed to publish managed message {key}.")

        if not await write_id(result.id):
            if message is None:
                await delete_message(result)
            raise RuntimeError(f"Failed to save managed message {key}.")

        if spec.view is not None:
            registered_view = self._views.get(result.id)
            if registered_view is not spec.view:
                self.stop_view(result.id)
                self.client.add_view(spec.view, message_id=result.id)
                self._views[result.id] = spec.view
                self._view_keys[result.id] = key
        else:
            self.stop_view(result.id)
        self._messages[key] = _ManagedMessage(
            target=target,
            message_id=result.id,
            spec=spec,
            write_id=write_id,
        )
        _logger.debug(
            "Managed message %s %s in channel %s (message=%s, view=%s).",
            key,
            action,
            target.id,
            result.id,
            spec.view is not None,
        )
        return result

    async def delete_managed_message(
        self,
        *,
        key: str,
        target: discord.TextChannel | discord.Thread,
        message_id: int | None,
        write_id: MessageIdWriter,
        load: Callable[..., Awaitable[discord.Message]] = fetch_message,
    ) -> bool:
        """Delete a persistent message and clear its stored identifier."""
        if message_id is not None:
            try:
                message = await load(target, message_id, raise_on_error=True)
            except discord.NotFound:
                message = None
            if message is not None and not await delete_message(message):
                _logger.warning(
                    "Managed message deletion failed for %s (message=%s).",
                    key,
                    message_id,
                )
                return False
            self.stop_view(message_id)
        self._messages.pop(key, None)
        cleared = await write_id(None)
        if not cleared:
            _logger.error("Failed to clear managed message state for %s.", key)
        else:
            _logger.info(
                "Deleted managed message %s in channel %s (message=%s).",
                key,
                target.id,
                message_id,
            )
        return cleared

    async def delete_message(
        self,
        *,
        key: str,
        target: discord.TextChannel | discord.Thread,
        message_id: int | None,
        load: Callable[..., Awaitable[discord.Message]] = fetch_message,
    ) -> bool:
        """Delete a Discord message when its persistence is removed elsewhere."""
        if message_id is None:
            self._messages.pop(key, None)
            return True
        try:
            message = await load(target, message_id, raise_on_error=True)
        except discord.NotFound:
            message = None
        if message is not None and not await delete_message(message):
            return False
        self.stop_view(message_id)
        self._messages.pop(key, None)
        return True

    async def restore_deleted_messages(self, message_ids: set[int]) -> bool:
        """Recreate tracked messages reported missing by Discord."""
        success = True
        for key, managed in tuple(self._messages.items()):
            if managed.message_id not in message_ids:
                continue
            self._messages.pop(key, None)
            self.stop_view(managed.message_id)
            try:
                if not await managed.write_id(None):
                    raise RuntimeError(f"Failed to forget managed message {key}.")
                await self.publish_message(
                    key=key,
                    target=managed.target,
                    message_id=None,
                    spec=managed.spec,
                    write_id=managed.write_id,
                    known_message=None,
                )
                _logger.info(
                    "Restored managed message %s in channel %s after deletion of %s.",
                    key,
                    managed.target.id,
                    managed.message_id,
                )
            except (discord.HTTPException, RuntimeError):
                _logger.exception("Failed to restore managed message %s.", key)
                success = False
        return success

    async def ensure_thread(
        self,
        *,
        key: str,
        thread_id: int | None,
        spec: ThreadSpec,
        write_id: ThreadIdWriter,
        clear_id: Callable[[], Awaitable[bool]],
        after_restore: Callable[[discord.Thread], Awaitable[None]] | None = None,
    ) -> discord.Thread:
        """Reuse, update, or create a persistent thread."""
        thread: discord.Thread | None = None
        if thread_id is not None:
            thread = await fetch_thread(spec.parent.guild, thread_id)
            if thread is not None and thread.parent_id != spec.parent.id:
                raise RuntimeError(
                    f"Managed thread {key} belongs to a different parent channel."
                )
            if thread is not None:
                changes: dict[str, Any] = {}
                if thread.name != spec.name or thread.archived:
                    changes["name"] = spec.name
                    changes["archived"] = False
                if thread.locked != spec.locked:
                    changes["locked"] = spec.locked
                if changes:
                    _logger.debug(
                        "Updating managed thread %s metadata: %s.",
                        key,
                        sorted(changes),
                    )
                    thread = await edit_thread(thread, **changes)
        if thread is None:
            self._threads.pop(key, None)
            thread = await create_thread(
                spec.parent,
                name=spec.name,
                type=spec.type,
                auto_archive_duration=spec.auto_archive_duration,
                reason=spec.reason,
            )
            if not await write_id(thread.id):
                await delete_thread(
                    thread, reason="Managed resource persistence failed"
                )
                raise RuntimeError(f"Failed to save managed thread {key}.")
            if spec.locked:
                thread = await edit_thread(thread, locked=True)

        self._threads[key] = _ManagedThread(
            thread_id=thread.id,
            spec=spec,
            write_id=write_id,
            clear_id=clear_id,
            after_restore=after_restore,
        )
        _logger.debug(
            "Ensured managed thread %s in channel %s (thread=%s).",
            key,
            spec.parent.id,
            thread.id,
        )
        return thread

    async def delete_managed_thread(
        self,
        *,
        key: str,
        guild: discord.Guild,
        thread_id: int | None,
        clear_id: Callable[[], Awaitable[bool]],
        reason: str | None = None,
    ) -> bool:
        """Delete a persistent thread and clear its saved identifier."""
        if thread_id is not None:
            thread = await fetch_thread(guild, thread_id)
            if thread is not None:
                await delete_thread(thread, reason=reason)
        self._threads.pop(key, None)
        cleared = await clear_id()
        if cleared:
            _logger.info(
                "Deleted managed thread %s (thread=%s).", key, thread_id
            )
        else:
            _logger.error("Failed to clear managed thread state for %s.", key)
        return cleared

    async def restore_deleted_threads(self, thread_ids: set[int]) -> bool:
        """Recreate tracked threads reported missing by Discord."""
        success = True
        for key, managed in tuple(self._threads.items()):
            if managed.thread_id not in thread_ids:
                continue
            self._threads.pop(key, None)
            try:
                if not await managed.clear_id():
                    raise RuntimeError(f"Failed to forget managed thread {key}.")
                thread = await self.ensure_thread(
                    key=key,
                    thread_id=None,
                    spec=managed.spec,
                    write_id=managed.write_id,
                    clear_id=managed.clear_id,
                    after_restore=managed.after_restore,
                )
                if managed.after_restore is not None:
                    await managed.after_restore(thread)
                _logger.info(
                    "Restored managed thread %s after deletion of %s; replacement=%s.",
                    key,
                    managed.thread_id,
                    thread.id,
                )
            except (discord.HTTPException, RuntimeError):
                _logger.exception("Failed to restore managed thread %s.", key)
                success = False
        return success

    async def get_thread(
        self,
        guild: discord.Guild,
        thread_id: int | None,
        *,
        parent_id: int,
    ) -> discord.Thread | None:
        """Resolve a saved thread and validate its parent."""
        if thread_id is None:
            return None
        thread = await fetch_thread(guild, thread_id)
        if thread is not None and thread.parent_id != parent_id:
            raise RuntimeError("Managed thread belongs to a different parent channel.")
        return thread

    async def purge_managed_thread(
        self,
        guild: discord.Guild,
        thread_id: int | None,
        *,
        parent_id: int,
        reason: str,
    ) -> None:
        """Reopen a managed thread when necessary and remove its messages."""
        thread = await self.get_thread(guild, thread_id, parent_id=parent_id)
        if thread is None:
            return
        if thread.archived or thread.locked:
            thread = await edit_thread(thread, archived=False, locked=False)
        await purge_messages(thread, limit=None, reason=reason)

    async def purge_channel(
        self,
        channel: discord.TextChannel,
        *,
        reason: str,
    ) -> None:
        """Purge a managed text channel using the shared Discord operation."""
        await purge_messages(channel, limit=None, reason=reason)

    async def remove_channel_messages(
        self,
        channel: discord.TextChannel | discord.Thread,
        *,
        message_ids: set[int],
        author_id: int | None,
    ) -> bool:
        """Remove known resources and remaining messages authored by the bot."""
        handled: set[int] = set(message_ids)
        failed = author_id is None
        for message_id in message_ids:
            try:
                message = await fetch_message(channel, message_id, raise_on_error=True)
            except discord.NotFound:
                continue
            except discord.HTTPException:
                failed = True
                _logger.exception(
                    "Failed to load managed message %s in channel %s.",
                    message_id,
                    channel.id,
                )
                continue
            if not await delete_message(message):
                failed = True
        if author_id is None:
            return False
        try:
            async for message in channel.history(limit=None):
                if message.id in handled or message.author.id != author_id:
                    continue
                if not await delete_message(message):
                    failed = True
        except (discord.HTTPException, discord.RateLimited):
            _logger.exception(
                "Failed to scan managed messages in channel %s.", channel.id
            )
            return False
        return not failed

    async def open_thread(
        self,
        guild: discord.Guild,
        thread_id: int | None,
        *,
        parent_id: int,
    ) -> discord.Thread | None:
        """Resolve and unarchive a managed thread."""
        thread = await self.get_thread(guild, thread_id, parent_id=parent_id)
        if thread is not None and thread.archived:
            return await edit_thread(thread, archived=False)
        return thread

    async def delete_thread_creation_notices(
        self,
        channel: discord.TextChannel,
        *,
        titles: set[str],
        bot_id: int,
    ) -> bool:
        """Delete bot-generated system notices for managed thread creation."""
        try:
            async for message in channel.history(limit=100):
                if (
                    message.type == discord.MessageType.thread_created
                    and message.author.id == bot_id
                    and message.content in titles
                    and not await delete_message(message)
                ):
                    return False
        except (discord.HTTPException, discord.RateLimited):
            _logger.exception(
                "Failed to inspect managed thread creation notices in %s.",
                channel.id,
            )
            return False
        return True

    def stop_view(self, message_id: int | None) -> None:
        """Stop and forget the persistent view registered for a message."""
        if message_id is None:
            return
        view = self._views.pop(message_id, None)
        self._view_keys.pop(message_id, None)
        if view is not None:
            view.stop()

    def stop_all_views(self) -> None:
        """Stop every persistent view owned by this service."""
        for view in self._views.values():
            view.stop()
        self._views.clear()
        self._view_keys.clear()

    def close(self) -> None:
        """Forget all tracked resources while shutting down the client."""
        self.stop_all_views()
        self._messages.clear()
        self._threads.clear()
        self._locks.clear()

    def forget(self, *, key: str) -> None:
        """Stop tracking one resource without changing Discord or persistence."""
        managed = self._messages.pop(key, None)
        if managed is not None:
            self.stop_view(managed.message_id)
        self._threads.pop(key, None)

    @property
    def views(self) -> dict[int, discord.ui.View]:
        """Return the centrally managed persistent view registry."""
        return self._views

    def stop_views(self, prefix: str) -> None:
        """Stop persistent views belonging to one resource scope."""
        for message_id, key in tuple(self._view_keys.items()):
            if key.startswith(prefix):
                self.stop_view(message_id)

    def forget_prefix(self, prefix: str) -> None:
        """Stop tracking all resources owned by a channel or module scope."""
        for key in tuple(self._messages):
            if key.startswith(prefix):
                self.forget(key=key)
        for key in tuple(self._threads):
            if key.startswith(prefix):
                self.forget(key=key)
        for key in tuple(self._locks):
            if key.startswith(prefix):
                self._locks.pop(key, None)

    def forget_guild(self, guild_id: int) -> None:
        """Stop tracking resources belonging to one guild."""
        marker = f":{guild_id}:"
        for key in tuple(self._messages):
            if marker in key:
                self.forget(key=key)
        for key in tuple(self._threads):
            if marker in key:
                self.forget(key=key)
        for key in tuple(self._locks):
            if marker in key:
                self._locks.pop(key, None)


def resources_for(owner: object) -> DiscordResources:
    """Return a client-owned resource service or an isolated compatibility service."""
    resources = getattr(owner, "resources", None)
    if isinstance(resources, DiscordResources):
        return resources
    client = getattr(owner, "client", owner)
    resources = DiscordResources(cast(_ResourceClient, client))
    try:
        setattr(owner, "resources", resources)
    except (AttributeError, TypeError):
        pass
    return resources


class _ResourceClient(Protocol):
    def add_view(self, view: discord.ui.View, *, message_id: int) -> None:
        """Register a persistent view with Discord."""
        ...
