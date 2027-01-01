"""Compose snapshot readers, writers, and processors from active modules."""

from __future__ import annotations

import inspect
from importlib import import_module
from typing import Any, cast

import discord

from hmwz.modules import ApplicationContext, ModuleProtocol, ModuleRegistry

from .contracts import (
    SnapshotProcessorContribution,
    SnapshotProviderContribution,
    SnapshotReader,
)
from .registries import ReaderRegistry, SnapshotProcessorRegistry, WriterRegistry


class SnapshotCompositionError(RuntimeError):
    """Raised when active snapshot contributions cannot be composed."""


def _resolve_reference(reference: object, description: str) -> object:
    if not isinstance(reference, str):
        return reference
    module_name, separator, attribute_name = reference.partition(":")
    if not separator or not module_name or not attribute_name:
        raise SnapshotCompositionError(
            f"{description} reference {reference!r} must use 'module:attribute'."
        )
    try:
        return getattr(import_module(module_name), attribute_name)
    except (ImportError, AttributeError) as error:
        raise SnapshotCompositionError(
            f"Failed to resolve {description} {reference!r}."
        ) from error


def _instantiate(
    reference: object,
    *,
    module: ModuleProtocol | None,
    context: ApplicationContext,
    guild: discord.Guild,
    description: str,
) -> object:
    value: Any = _resolve_reference(reference, description)
    if isinstance(value, type) or (
        callable(value) and not hasattr(value, "process") and not hasattr(value, "read_by_message")
    ):
        try:
            signature = inspect.signature(value)
        except (TypeError, ValueError) as error:
            raise SnapshotCompositionError(
                f"{description} factory cannot be inspected."
            ) from error
        arguments: list[object] = []
        keyword_arguments: dict[str, object] = {}
        values = {
            "module": module,
            "client": context,
            "context": context,
            "guild": guild,
        }
        for parameter in signature.parameters.values():
            if parameter.kind in (
                inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD,
            ):
                continue
            if parameter.name in values and values[parameter.name] is not None:
                if parameter.kind is inspect.Parameter.KEYWORD_ONLY:
                    keyword_arguments[parameter.name] = values[parameter.name]
                else:
                    arguments.append(values[parameter.name])
                continue
            if (
                parameter.default is inspect.Parameter.empty
                and parameter.kind
                in (
                    inspect.Parameter.POSITIONAL_ONLY,
                    inspect.Parameter.POSITIONAL_OR_KEYWORD,
                    inspect.Parameter.KEYWORD_ONLY,
                )
            ):
                raise SnapshotCompositionError(
                    f"{description} factory requires unsupported argument "
                    f"{parameter.name!r}."
                )
        value = value(*arguments, **keyword_arguments)
    return value


def compose_snapshot_contributions(
    registry: ModuleRegistry,
    *,
    module_instances: dict[str, ModuleProtocol],
    context: ApplicationContext,
    guild: discord.Guild,
) -> tuple[SnapshotProcessorRegistry, ReaderRegistry, WriterRegistry]:
    """Resolve snapshot contributions for one guild and active module set."""
    processors = SnapshotProcessorRegistry()
    readers = ReaderRegistry()
    writers = WriterRegistry()
    for descriptor in registry:
        module = module_instances.get(descriptor.key)
        for contribution in descriptor.snapshot_processors:
            value = contribution.value
            processor_contribution = (
                value
                if isinstance(value, SnapshotProcessorContribution)
                else SnapshotProcessorContribution(
                    snapshot_type=contribution.key,
                    processor=value,
                )
            )
            processor = _instantiate(
                processor_contribution.factory_reference,
                module=module,
                context=context,
                guild=guild,
                description=(
                    f"Snapshot processor {processor_contribution.snapshot_type!r}"
                ),
            )
            if not hasattr(processor, "process") or not callable(processor.process):
                raise SnapshotCompositionError(
                    f"Snapshot processor {contribution.key!r} from module "
                    f"{descriptor.key!r} does not implement process()."
                )
            processor_module = processor_contribution.module_key or descriptor.key
            if (
                processors.get(
                    processor_module,
                    processor_contribution.snapshot_type,
                )
                is not None
            ):
                raise SnapshotCompositionError(
                    f"Snapshot processor for module {processor_module!r} and "
                    f"type {processor_contribution.snapshot_type!r} is contributed "
                    "more than once."
                )
            processors.register(
                processor_module,
                processor_contribution.snapshot_type,
                processor,
            )
        for contribution in descriptor.snapshot_providers:
            value = contribution.value
            if not isinstance(value, SnapshotProviderContribution):
                raise SnapshotCompositionError(
                    f"Snapshot provider {contribution.key!r} from module "
                    f"{descriptor.key!r} must use SnapshotProviderContribution."
                )
            provider = _instantiate(
                value.factory_reference,
                module=module,
                context=context,
                guild=guild,
                description=f"Snapshot provider {contribution.key!r}",
            )
            if value.kind == "reader":
                if not hasattr(provider, "read_by_message"):
                    raise SnapshotCompositionError(
                        f"Snapshot reader {contribution.key!r} does not implement "
                        "the reader contract."
                    )
                readers.register(contribution.key, cast(SnapshotReader, provider))
            else:
                writers.register(contribution.key, provider)
    return processors, readers, writers
