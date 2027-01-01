from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import MetaData

from hmwz.database_contracts import (
    DatabaseContribution,
    DatabaseContributionError,
    prepare_database_manifest,
)
from hmwz.db.base import Base
from hmwz.modules import Contribution, ModuleDescriptor
from hmwz.modules.bundled import BUNDLED_MODULE_DESCRIPTORS


def descriptor(
    key: str,
    contribution: DatabaseContribution,
) -> ModuleDescriptor:
    return ModuleDescriptor(
        key=key,
        display_name=f"Module {key}",
        version="1.0.0",
        database=(Contribution(key="models", value=contribution),),
    )


def test_hmwz_metadata_contains_only_core_tables() -> None:
    assert set(Base.metadata.tables) == {
        "servers",
        "module_overviews",
        "snapshot_channels",
        "snapshot_routes",
    }


def test_empty_database_manifest_contains_only_core_models() -> None:
    manifest = prepare_database_manifest([])

    assert set(manifest.metadata.tables) == set(Base.metadata.tables)
    assert manifest.models == ()


def test_bundled_database_manifest_contains_all_active_tables() -> None:
    manifest = prepare_database_manifest(BUNDLED_MODULE_DESCRIPTORS)

    assert {
        "registration_settings",
        "donations",
        "game_accounts",
        "hs_qs_events",
        "hs_wz_roles",
    } <= set(manifest.metadata.tables)
    assert len(manifest.models) == 17
    assert manifest.migration_sources == (Path("alembic/versions"),)
    assert "QsList" in manifest.legacy_tables


def test_manifest_excludes_inactive_feature_models() -> None:
    registration = next(
        item for item in BUNDLED_MODULE_DESCRIPTORS if item.key == "registration"
    )

    manifest = prepare_database_manifest([registration])

    assert "registration_settings" in manifest.metadata.tables
    assert "hs_qs_events" not in manifest.metadata.tables
    assert "donations" not in manifest.metadata.tables


def test_manifest_rejects_missing_required_module() -> None:
    module = descriptor(
        "dependent",
        DatabaseContribution(
            metadata=MetaData(),
            required_modules=("missing",),
        ),
    )

    with pytest.raises(DatabaseContributionError, match="requires active module"):
        prepare_database_manifest([module])


def test_manifest_runs_schema_prechecks_on_combined_metadata() -> None:
    seen_tables: list[set[str]] = []

    def precheck(metadata: MetaData) -> None:
        seen_tables.append(set(metadata.tables))

    module = descriptor(
        "checked",
        DatabaseContribution(metadata=MetaData(), schema_prechecks=(precheck,)),
    )

    prepare_database_manifest([module])

    assert seen_tables == [set(Base.metadata.tables)]


def test_core_model_package_does_not_export_feature_models() -> None:
    from hmwz.db import models

    assert not {
        "Donation",
        "HsQsEvent",
        "HsWzRole",
        "MemberGameAccount",
        "RegistrationSettings",
    } & set(models.__all__)
