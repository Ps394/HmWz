"""Contracts for composing persistence contributions from active modules."""

from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING, Callable, TypeAlias

from sqlalchemy import MetaData, Table, inspect

from hmwz.db.base import Base
from hmwz.db.models import Server  # noqa: F401

if TYPE_CHECKING:
    from hmwz.modules.protocols import ModuleDescriptor

type LazyReference = str
type SchemaPrecheck = Callable[[MetaData], None]
ModelReference: TypeAlias = type[object] | LazyReference
MetadataReference: TypeAlias = MetaData | LazyReference
PrecheckReference: TypeAlias = SchemaPrecheck | LazyReference


class DatabaseContributionError(RuntimeError):
    """Raised when active database contributions cannot be composed safely."""


@dataclass(frozen=True, slots=True)
class DatabaseContribution:
    """Describe one module's database models and migration support.

    String references are resolved only when the module is active, so importing
    descriptors does not load domain models.
    """

    models: tuple[ModelReference, ...] = ()
    metadata: MetadataReference | None = None
    migration_sources: tuple[str | Path, ...] = ()
    required_modules: tuple[str, ...] = ()
    schema_prechecks: tuple[PrecheckReference, ...] = ()
    legacy_tables: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Validate the declarative contribution values."""
        if len(self.required_modules) != len(set(self.required_modules)):
            raise ValueError("Database required_modules must not contain duplicates.")
        if len(self.legacy_tables) != len(set(self.legacy_tables)):
            raise ValueError("Database legacy_tables must not contain duplicates.")


@dataclass(frozen=True, slots=True)
class DatabaseManifest:
    """Resolved database infrastructure for the active module set."""

    metadata: MetaData
    models: tuple[type[object], ...]
    migration_sources: tuple[Path, ...]
    legacy_tables: tuple[str, ...]


def _resolve_reference(reference: object, description: str) -> object:
    if not isinstance(reference, str):
        return reference
    module_name, separator, attribute_name = reference.partition(":")
    if not separator or not module_name or not attribute_name:
        raise DatabaseContributionError(
            f"{description} reference {reference!r} must use 'module:attribute'."
        )
    try:
        return getattr(import_module(module_name), attribute_name)
    except (ImportError, AttributeError) as error:
        raise DatabaseContributionError(
            f"Failed to resolve {description} {reference!r}."
        ) from error


def _prepare_contribution(
    module_key: str,
    contribution: DatabaseContribution,
) -> tuple[tuple[type[object], ...], MetaData, tuple[Path, ...], tuple[SchemaPrecheck, ...]]:
    models: list[type[object]] = []
    model_metadata: set[MetaData] = set()
    for model_reference in contribution.models:
        model = _resolve_reference(model_reference, "database model")
        if not isinstance(model, type):
            raise DatabaseContributionError(
                f"Database model from module {module_key!r} is not a class."
            )
        try:
            inspect(model, raiseerr=True)
        except Exception as error:
            raise DatabaseContributionError(
                f"Database model {model.__name__!r} from module "
                f"{module_key!r} is not an ORM model."
            ) from error
        model_table = getattr(model, "__table__", None)
        if not isinstance(model_table, Table):
            raise DatabaseContributionError(
                f"Database model {model.__name__!r} from module "
                f"{module_key!r} does not declare one ORM table."
            )
        models.append(model)
        model_metadata.add(model_table.metadata)

    metadata_value = _resolve_reference(
        contribution.metadata, "database metadata"
    ) if contribution.metadata is not None else None
    if metadata_value is not None and not isinstance(metadata_value, MetaData):
        raise DatabaseContributionError(
            f"Database metadata from module {module_key!r} must be MetaData."
        )

    if metadata_value is None:
        if len(model_metadata) != 1:
            raise DatabaseContributionError(
                f"Module {module_key!r} must declare metadata explicitly when it "
                "does not contribute exactly one model metadata collection."
            )
        metadata_value = model_metadata.pop()
    elif model_metadata and any(value is not metadata_value for value in model_metadata):
        raise DatabaseContributionError(
            f"Database models from module {module_key!r} do not use its "
            "contributed metadata."
        )

    prechecks: list[SchemaPrecheck] = []
    for precheck_reference in contribution.schema_prechecks:
        precheck = _resolve_reference(precheck_reference, "database schema precheck")
        if not callable(precheck):
            raise DatabaseContributionError(
                f"Schema precheck from module {module_key!r} is not callable."
            )
        prechecks.append(precheck)

    return (
        tuple(models),
        metadata_value,
        tuple(Path(source) for source in contribution.migration_sources),
        tuple(prechecks),
    )


def prepare_database_manifest(
    descriptors: tuple[ModuleDescriptor, ...] | list[ModuleDescriptor],
) -> DatabaseManifest:
    """Resolve and combine active database contributions.

    The HmWz core metadata is always included. Active module metadata is copied
    into a new collection so importing a feature can never mutate core metadata.
    """
    active_keys = {descriptor.key for descriptor in descriptors}
    metadata = MetaData()
    for table in Base.metadata.tables.values():
        table.to_metadata(metadata)

    models: list[type[object]] = []
    migration_sources: list[Path] = []
    legacy_tables: list[str] = []
    prechecks: list[SchemaPrecheck] = []
    seen_table_owners = {name: "hmwz" for name in Base.metadata.tables}

    for descriptor in descriptors:
        for named_contribution in descriptor.database:
            value = named_contribution.value
            if not isinstance(value, DatabaseContribution):
                raise DatabaseContributionError(
                    f"Database contribution {named_contribution.key!r} from "
                    f"{descriptor.key!r} must use DatabaseContribution."
                )
            missing = set(value.required_modules) - active_keys
            if missing:
                raise DatabaseContributionError(
                    f"Database contribution {named_contribution.key!r} requires "
                    f"active module(s): {', '.join(sorted(missing))}."
                )
            prepared_models, contributed_metadata, sources, checks = (
                _prepare_contribution(descriptor.key, value)
            )
            for table_name, table in contributed_metadata.tables.items():
                owner = seen_table_owners.get(table_name)
                if owner is not None:
                    raise DatabaseContributionError(
                        f"Table {table_name!r} is contributed by both "
                        f"{owner!r} and {descriptor.key!r}."
                    )
                table.to_metadata(metadata)
                seen_table_owners[table_name] = descriptor.key
            models.extend(prepared_models)
            migration_sources.extend(sources)
            legacy_tables.extend(value.legacy_tables)
            prechecks.extend(checks)

    for precheck in prechecks:
        precheck(metadata)

    duplicate_legacy_tables = {
        table for table in legacy_tables if legacy_tables.count(table) > 1
    }
    if duplicate_legacy_tables:
        raise DatabaseContributionError(
            "Legacy database tables are contributed more than once: "
            f"{', '.join(sorted(duplicate_legacy_tables))}."
        )
    return DatabaseManifest(
        metadata=metadata,
        models=tuple(models),
        migration_sources=tuple(dict.fromkeys(migration_sources)),
        legacy_tables=tuple(legacy_tables),
    )


def legacy_database_tables(
    descriptors: tuple[ModuleDescriptor, ...] | list[ModuleDescriptor],
) -> tuple[str, ...]:
    """Return legacy tables owned by the active database contributions."""
    return prepare_database_manifest(descriptors).legacy_tables
