"""Composition helpers for application commands supplied by active modules."""

from __future__ import annotations

import inspect
from importlib import import_module
from typing import Any

import discord

from hmwz.modules import ModuleRegistry

type ApplicationCommand = (
    discord.app_commands.Command
    | discord.app_commands.Group
    | discord.app_commands.ContextMenu
)


class CommandCompositionError(RuntimeError):
    """Raised when active command contributions cannot be loaded safely."""


def _resolve_reference(reference: object) -> object:
    if not isinstance(reference, str):
        return reference
    module_name, separator, attribute_name = reference.partition(":")
    if not separator:
        module_name, separator, attribute_name = reference.rpartition(".")
    if not separator or not module_name or not attribute_name:
        raise CommandCompositionError(
            f"Command contribution {reference!r} must use "
            "'module:attribute' or a dotted attribute path."
        )
    try:
        return getattr(import_module(module_name), attribute_name)
    except (ImportError, AttributeError) as error:
        raise CommandCompositionError(
            f"Failed to resolve command contribution {reference!r}."
        ) from error


def _is_command(value: object) -> bool:
    return isinstance(
        value,
        (
            discord.app_commands.Command,
            discord.app_commands.Group,
            discord.app_commands.ContextMenu,
        ),
    )


def resolve_command(
    reference: object,
    *,
    module_key: str,
    contribution_key: str,
) -> ApplicationCommand:
    """Resolve and instantiate one command contribution."""
    value: Any = _resolve_reference(reference)
    if not _is_command(value) and isinstance(value, type):
        try:
            signature = inspect.signature(value)
        except (TypeError, ValueError) as error:
            raise CommandCompositionError(
                f"Command contribution {contribution_key!r} from module "
                f"{module_key!r} cannot be inspected."
            ) from error
        required = [
            parameter
            for parameter in signature.parameters.values()
            if parameter.default is inspect.Parameter.empty
            and parameter.kind
            in (
                inspect.Parameter.POSITIONAL_ONLY,
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
                inspect.Parameter.KEYWORD_ONLY,
            )
        ]
        if required:
            raise CommandCompositionError(
                f"Command class {contribution_key!r} from module {module_key!r} "
                "requires constructor arguments."
            )
        value = value()
    if not _is_command(value):
        raise CommandCompositionError(
            f"Command contribution {contribution_key!r} from module "
            f"{module_key!r} is not an application command."
        )
    return value


def compose_commands(registry: ModuleRegistry) -> tuple[ApplicationCommand, ...]:
    """Resolve active command contributions without loading inactive modules."""
    commands: list[ApplicationCommand] = []
    seen_names: dict[str, str] = {}
    for descriptor in registry:
        for contribution in descriptor.commands:
            command = resolve_command(
                contribution.value,
                module_key=descriptor.key,
                contribution_key=contribution.key,
            )
            owner = seen_names.get(command.name)
            if owner is not None:
                raise CommandCompositionError(
                    f"Command name {command.name!r} from module "
                    f"{descriptor.key!r} conflicts with {owner!r}."
                )
            seen_names[command.name] = descriptor.key
            commands.append(command)
    return tuple(commands)
