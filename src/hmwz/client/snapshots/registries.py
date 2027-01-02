"""Client in-memory registries for snapshot backends and processors."""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar, Generic

from .contracts import SnapshotProcessor, SnapshotReader

_Item = TypeVar("_Item")


class Registry(Generic[_Item]):
    """Store backend instances by stable string key."""

    def __init__(self) -> None:
        self._items: dict[str, _Item] = {}

    def register(self, key: str, item: _Item) -> _Item:
        """Register or replace one item."""
        self._items[key] = item
        return item

    def get(self, key: str) -> _Item | None:
        """Return one registered item."""
        return self._items.get(key)

    def require(self, key: str) -> _Item:
        """Return one item or raise a clear lookup failure."""
        try:
            return self._items[key]
        except KeyError as error:
            raise LookupError(
                f"Snapshot component {key!r} is not registered."
            ) from error


class ReaderRegistry(Registry[SnapshotReader]):
    """Registered inbound snapshot adapters."""


class WriterRegistry(Registry[object]):
    """Registered outbound snapshot adapters."""


class SnapshotProcessorRegistry:
    """Map module and payload type pairs to domain processors."""

    def __init__(self) -> None:
        self._items: dict[tuple[str, str], SnapshotProcessor] = {}

    def register(
        self, module_key: str, snapshot_type: str, processor: SnapshotProcessor
    ) -> SnapshotProcessor:
        """Register a processor for a module and snapshot type."""
        self._items[(module_key, snapshot_type)] = processor
        return processor

    def get(self, module_key: str, snapshot_type: str) -> SnapshotProcessor | None:
        """Return a matching processor."""
        return self._items.get((module_key, snapshot_type))

    def module_keys(self) -> tuple[str, ...]:
        """Return module keys that have at least one processor."""
        return tuple(sorted({module_key for module_key, _ in self._items}))

    def processors(
        self, snapshot_type: str
    ) -> tuple[tuple[str, SnapshotProcessor], ...]:
        """Return exact processors followed by all-document observers."""
        return tuple(
            (module_key, processor)
            for (module_key, registered_type), processor in self._items.items()
            if registered_type in (snapshot_type, "*")
        )


ProcessorFactory = Callable[[], SnapshotProcessor]
