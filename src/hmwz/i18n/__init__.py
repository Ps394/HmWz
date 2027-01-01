"""Translation catalogs and helpers for commands and runtime messages."""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar

import discord

from . import command, runtime
from .loader import load_translations
from .type import Translations

CommandLocalizations: Translations = command.translations
RuntimeLocalizations: Translations = runtime.translations
_logger = logging.getLogger(__name__)
_reported_missing_translations: set[tuple[str, str]] = set()

__all__ = [
    "CommandLocalizations",
    "CommandTranslator",
    "I18nCatalog",
    "RuntimeLocalizations",
    "TranslationConfigurationError",
    "apply_translation_contributions",
    "prepare_translation_contributions",
    "register_translations",
    "t",
]

_DEFAULT_LANGUAGES = ("de", "en")


class TranslationConfigurationError(ValueError):
    """Raised when a translation contribution cannot be composed safely."""


@dataclass(frozen=True, slots=True)
class I18nCatalog:
    """Describe one descriptor-owned translation catalog directory."""

    directory: Path
    required_languages: tuple[str, ...] = _DEFAULT_LANGUAGES

    def __post_init__(self) -> None:
        """Validate the required language list."""
        if not self.required_languages:
            raise ValueError("I18n catalogs require at least one language.")
        if len(self.required_languages) != len(set(self.required_languages)):
            raise ValueError("I18n catalog languages must be unique.")


@dataclass(frozen=True, slots=True)
class PreparedTranslationContributions:
    """Validated contribution data that can be committed atomically."""

    command: Translations
    runtime: Translations


def _catalog_directory(value: object) -> I18nCatalog | None:
    if isinstance(value, I18nCatalog):
        return value
    if isinstance(value, (str, os.PathLike)):
        return I18nCatalog(Path(value))
    return None


def _validate_languages(
    category: str,
    namespace: str,
    catalogs: Translations,
    required_languages: tuple[str, ...],
) -> None:
    missing_languages = set(required_languages) - catalogs.keys()
    if missing_languages:
        languages = ", ".join(sorted(missing_languages))
        raise TranslationConfigurationError(
            f"I18n contribution {namespace!r} lacks {category} language(s): "
            f"{languages}."
        )

    key_sets = {language: set(catalog) for language, catalog in catalogs.items()}
    reference_language = required_languages[0]
    reference_keys = key_sets[reference_language]
    for language, keys in key_sets.items():
        if keys != reference_keys:
            missing = sorted(reference_keys - keys)
            extra = sorted(keys - reference_keys)
            details: list[str] = []
            if missing:
                details.append(f"missing {', '.join(missing)}")
            if extra:
                details.append(f"extra {', '.join(extra)}")
            raise TranslationConfigurationError(
                f"I18n contribution {namespace!r} has incomplete {category} "
                f"coverage for {language!r} ({'; '.join(details)})."
            )


def _validate_namespace(
    category: str,
    namespace: str,
    catalogs: Translations,
) -> None:
    for language, catalog in catalogs.items():
        invalid: list[str] = []
        for key in catalog:
            if category == "runtime":
                belongs_to_namespace = key.startswith(f"{namespace}.")
            else:
                belongs_to_namespace = namespace in key.split(".")
            if not belongs_to_namespace:
                invalid.append(key)
        if invalid:
            keys = ", ".join(sorted(invalid))
            raise TranslationConfigurationError(
                f"I18n contribution {namespace!r} contains invalid {category} "
                f"key(s) for {language}: {keys}."
            )


def prepare_translation_contributions(
    contributions: Iterable[tuple[str, object]],
) -> PreparedTranslationContributions:
    """Validate descriptor-owned catalogs without mutating active catalogs.

    Args:
        contributions: Namespace and catalog directory pairs from descriptors.

    Returns:
        A staged catalog update ready for atomic application.

    Raises:
        TranslationConfigurationError: If languages, namespaces, or keys conflict.
    """
    staged: dict[str, Translations] = {"command": {}, "runtime": {}}
    active_namespaces: list[str] = []
    recognized: list[tuple[str, I18nCatalog]] = []

    for namespace, value in contributions:
        catalog = _catalog_directory(value)
        if catalog is None:
            continue
        for registered_namespace in active_namespaces:
            if (
                namespace == registered_namespace
                or namespace.startswith(f"{registered_namespace}.")
                or registered_namespace.startswith(f"{namespace}.")
            ):
                raise TranslationConfigurationError(
                    f"I18n namespaces {registered_namespace!r} and "
                    f"{namespace!r} overlap."
                )
        active_namespaces.append(namespace)
        recognized.append((namespace, catalog))

    for namespace, contribution in recognized:
        directory = contribution.directory
        if not directory.is_dir():
            raise TranslationConfigurationError(
                f"I18n contribution {namespace!r} directory does not exist: "
                f"{directory}."
            )

        for category, target in (
            ("command", staged["command"]),
            ("runtime", staged["runtime"]),
        ):
            catalogs = load_translations(directory / category)
            _validate_languages(
                category,
                namespace,
                catalogs,
                contribution.required_languages,
            )
            _validate_namespace(category, namespace, catalogs)

            existing = (
                CommandLocalizations if category == "command" else RuntimeLocalizations
            )
            for language, translations in catalogs.items():
                destination = target.setdefault(language, {})
                duplicate_keys = (
                    destination.keys() & translations.keys()
                    | existing.get(language, {}).keys() & translations.keys()
                )
                if duplicate_keys:
                    duplicates = ", ".join(sorted(duplicate_keys))
                    raise TranslationConfigurationError(
                        f"Duplicate {category} translation key(s) for "
                        f"{namespace!r} in {language}: {duplicates}."
                    )
                destination.update(translations)

    return PreparedTranslationContributions(
        command=staged["command"],
        runtime=staged["runtime"],
    )


def apply_translation_contributions(
    prepared: PreparedTranslationContributions,
) -> None:
    """Commit previously validated contributions to active catalogs."""
    for source, target in (
        (prepared.command, CommandLocalizations),
        (prepared.runtime, RuntimeLocalizations),
    ):
        for language, translations in source.items():
            target.setdefault(language, {}).update(translations)


def register_translations(directory: Path, namespace: str | None = None) -> None:
    """Merge an extension's command and runtime catalogs into the bot catalogs.

    Args:
        directory: Extension directory containing ``command`` and ``runtime``
            catalog subdirectories.
        namespace: Optional namespace to validate for descriptor contributions.

    Raises:
        ValueError: If a catalog defines a key already registered for its language.
    """
    if namespace is None:
        namespace = directory.parent.name
    prepared = prepare_translation_contributions(
        ((namespace, I18nCatalog(directory=directory)),)
    )
    apply_translation_contributions(prepared)


def get_user_language(
    context: discord.Interaction | discord.Guild, default: str = "de"
) -> str:
    """Resolve a supported language from an interaction or guild context.

    Args:
        context: Interaction or guild whose locale should be used.
        default: Fallback language when the locale is unsupported.

    Returns:
        A supported language code.
    """
    locale = getattr(context, "locale", None)
    if not locale:
        locale = getattr(context, "guild_locale", None)
    if not locale:
        locale = getattr(context, "preferred_locale", None)

    language = str(locale).split("-")[0].lower() if locale else default
    return language if language in RuntimeLocalizations else default


def t(context: discord.Interaction | discord.Guild, key: str, **kwargs: object) -> str:
    """Translate a runtime key using the supplied interaction or guild context.

    Args:
        context: Interaction or guild used to select a language.
        key: Runtime translation key.
        **kwargs: Values interpolated into the translated template.

    Returns:
        The translated and formatted text, or the key if no translation exists.
    """
    language = get_user_language(context)
    catalog = RuntimeLocalizations.get(language, {})
    language_template = catalog.get(key)
    template = language_template or RuntimeLocalizations.get("de", {}).get(key)
    if template is None:
        missing = (language, key)
        if missing not in _reported_missing_translations:
            _reported_missing_translations.add(missing)
            _logger.warning(
                "Missing runtime translation for language '%s': %s",
                language,
                key,
            )
        template = key
    return template.format(**kwargs)


class CommandTranslator(discord.app_commands.Translator):
    """Translate slash-command metadata from the merged JSON catalogs."""

    _context_prefixes: ClassVar[
        dict[discord.app_commands.TranslationContextLocation, tuple[str, str]]
    ] = {
        discord.app_commands.TranslationContextLocation.command_name: (
            "command.name",
            ".name",
        ),
        discord.app_commands.TranslationContextLocation.command_description: (
            "command.description",
            ".description",
        ),
        discord.app_commands.TranslationContextLocation.group_name: (
            "group.name",
            ".name",
        ),
        discord.app_commands.TranslationContextLocation.group_description: (
            "group.description",
            ".description",
        ),
        discord.app_commands.TranslationContextLocation.parameter_name: (
            "parameter.name",
            ".name",
        ),
        discord.app_commands.TranslationContextLocation.parameter_description: (
            "parameter.description",
            ".description",
        ),
        discord.app_commands.TranslationContextLocation.choice_name: (
            "choice.name",
            ".name",
        ),
    }

    async def translate(
        self,
        string: discord.app_commands.locale_str,
        locale: discord.Locale,
        context: discord.app_commands.TranslationContext[Any, Any],
    ) -> str | None:
        """Resolve command metadata in the requested locale.

        Args:
            string: Localized source string containing the translation key.
            locale: Locale requested by Discord.
            context: Command metadata location used to construct the catalog key.

        Returns:
            The translated string, or ``None`` if no matching entry exists.
        """
        key = string.extras.get("key")
        key_context = self._context_prefixes.get(context.location)
        if not key or key_context is None:
            return None

        prefix, suffix = key_context
        normalized_key = key.removesuffix(suffix)
        contextual_key = f"{prefix}.{normalized_key}"

        language = str(locale).lower()
        languages = (language, language.split("-")[0], "de")

        for candidate in dict.fromkeys(languages):
            translated = CommandLocalizations.get(candidate, {}).get(contextual_key)
            if translated is not None:
                return translated
        return None
