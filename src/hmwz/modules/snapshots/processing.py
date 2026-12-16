"""Central dispatch from neutral documents to registered domain processors."""

from __future__ import annotations

from .contracts import SnapshotDocument
from .errors import SnapshotProcessorError
from .registries import SnapshotProcessorRegistry


class SnapshotProcessing:
    """Select a processor from document metadata and dispatch it."""

    def __init__(self, registry: SnapshotProcessorRegistry) -> None:
        self.registry = registry

    async def process(
        self, document: SnapshotDocument, *, module_key: str
    ) -> bool:
        """Dispatch a document using its required string ``type`` field."""
        snapshot_type = document.payload.get("type")
        if not isinstance(snapshot_type, str) or not snapshot_type:
            raise SnapshotProcessorError("Snapshot payload has no valid type.")
        processor = self.registry.get(module_key, snapshot_type)
        if processor is None:
            raise SnapshotProcessorError(
                f"No processor is registered for {module_key}/{snapshot_type}."
            )
        return await processor.process(document)
