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
from bot import AVAILABLE_MODULE_DESCRIPTORS as BUNDLED_MODULE_DESCRIPTORS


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
        "hs_accounts",
        "hs_donation_channel_types",
        "hs_donation_channels",
        "hs_donations",
        "hs_registration_members",
        "hs_registration_messages",
        "hs_registration_roles",
        "hs_registration_settings",
        "hs_registration_snapshot_channel",
        "hs_registration_snapshot_messages",
        "hs_qs_events",
        "hs_wz_roles",
    } <= set(manifest.metadata.tables)
    assert len(manifest.models) == 17
    assert manifest.migration_sources == (Path("alembic/versions"),)
    assert "QsList" in manifest.legacy_tables
    assert not {
        "game_accounts",
        "donation_channels",
        "donation_channel_types",
        "donations",
        "registration_settings",
        "registration_roles",
        "registration_members",
        "registration_messages",
        "registration_snapshot_channel",
        "registration_snapshot_messages",
    } & set(manifest.metadata.tables)


def test_manifest_excludes_inactive_feature_models() -> None:
    manifest = prepare_database_manifest(())

    assert "hs_registration_settings" not in manifest.metadata.tables
    assert "hs_qs_events" not in manifest.metadata.tables
    assert "hs_donations" not in manifest.metadata.tables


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
