"""Central dispatch from neutral documents to registered domain processors."""

from __future__ import annotations

import logging

from .contracts import SnapshotDocument
from .errors import SnapshotProcessorError
from .registries import SnapshotProcessorRegistry

_logger = logging.getLogger(__name__)


class SnapshotProcessing:
    """Select a processor from document metadata and dispatch it."""

    def __init__(self, registry: SnapshotProcessorRegistry) -> None:
        self.registry = registry

    async def process(self, document: SnapshotDocument) -> bool:
        """Dispatch a document to every matching registered Fachprocessor."""
        snapshot_type = document.payload.get("type")
        if not isinstance(snapshot_type, str) or not snapshot_type.strip():
            snapshot_type = document.payload.get("EventType")
        if not isinstance(snapshot_type, str) or not snapshot_type.strip():
            _logger.error(
                "Snapshot processing failed for source=%s/%s: "
                "attachment=%s, filename=%s; payload has no valid type.",
                document.source_type,
                document.source_id,
                document.attachment_id,
                document.filename,
            )
            raise SnapshotProcessorError("Snapshot payload has no valid type.")
        snapshot_type = snapshot_type.strip()
        processors = self.registry.processors(snapshot_type)
        if not processors:
            _logger.info(
                "Snapshot ignored for type=%s, source=%s/%s, "
                "attachment=%s, filename=%s: no Fachprocessor is registered.",
                snapshot_type,
                document.source_type,
                document.source_id,
                document.attachment_id,
                document.filename,
            )
            return True

        success = True
        for module_key, processor in processors:
            try:
                processed = await processor.process(document)
            except Exception:
                success = False
                _logger.exception(
                    "Snapshot processing failed with an exception for module=%s, "
                    "type=%s, source=%s/%s, attachment=%s, filename=%s.",
                    module_key,
                    snapshot_type,
                    document.source_type,
                    document.source_id,
                    document.attachment_id,
                    document.filename,
                )
                continue
            if processed:
                _logger.info(
                    "Snapshot processing succeeded for module=%s, type=%s, "
                    "source=%s/%s, attachment=%s, filename=%s.",
                    module_key,
                    snapshot_type,
                    document.source_type,
                    document.source_id,
                    document.attachment_id,
                    document.filename,
                )
            else:
                success = False
                _logger.warning(
                    "Snapshot processing failed for module=%s, type=%s, "
                    "source=%s/%s: attachment=%s, filename=%s; "
                    "the processor did not apply the payload.",
                    module_key,
                    snapshot_type,
                    document.source_type,
                    document.source_id,
                    document.attachment_id,
                    document.filename,
                )
        return success
