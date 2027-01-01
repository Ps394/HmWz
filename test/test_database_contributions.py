from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import cast

import discord
import pytest
from sqlalchemy import MetaData
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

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
        "hs_fs_donation_types",
        "hs_fs_channels",
        "hs_fs_donations",
        "hs_registration_members",
        "hs_registration_messages",
        "hs_registration_roles",
        "hs_registration_settings",
        "hs_registration_snapshot_channel",
        "hs_registration_snapshot_messages",
        "hs_qs_events",
        "hs_qs_donation_channels",
        "hs_qs_donation_types",
        "hs_qs_donations",
        "hs_wz_roles",
    } <= set(manifest.metadata.tables)
    assert len(manifest.models) == 20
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
    assert "hs_fs_donations" not in manifest.metadata.tables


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


@pytest.mark.asyncio
async def test_registration_settings_save_with_composed_metadata() -> None:
    from hmwz.db.models import Server
    from hmwz.db.runtime import DatabaseRuntime
    from hs.registration.repositories.registration_settings import (
        RegistrationSettingsRepository,
    )

    database = DatabaseRuntime(make_url("sqlite+aiosqlite:///:memory:"))
    try:
        manifest = prepare_database_manifest(BUNDLED_MODULE_DESCRIPTORS)
        async with database.async_engine.begin() as connection:
            await connection.run_sync(manifest.metadata.create_all)
        async with database.session_factory.begin() as session:
            session.add(Server(guild=1))
        guild = cast(discord.Guild, SimpleNamespace(id=1, name="Test"))
        repository = RegistrationSettingsRepository(database)

        assert await repository.upsert(guild=guild, channel_id=2, title="Test")
        settings = await repository.get(guild=guild, channel_id=2)
        assert settings is not None
        assert settings.title == "Test"
    finally:
        await database.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("model_name", "key"),
    [
        ("RegistrationSettings", "channel"),
        ("RegistrationMessage", "message"),
        ("HsWzRole", "role"),
        ("HsWzChannel", "channel"),
    ],
)
async def test_extension_models_resolve_and_enforce_core_foreign_keys(
    model_name: str, key: str
) -> None:
    from hmwz.db.models import Server
    from hmwz.db.runtime import DatabaseRuntime
    from hs.registration.models.persistence import (
        RegistrationMessage,
        RegistrationSettings,
    )
    from hs.wz.models.persistence import HsWzChannel, HsWzRole

    models = {
        "RegistrationSettings": RegistrationSettings,
        "RegistrationMessage": RegistrationMessage,
        "HsWzRole": HsWzRole,
        "HsWzChannel": HsWzChannel,
    }
    database = DatabaseRuntime(make_url("sqlite+aiosqlite:///:memory:"))
    try:
        manifest = prepare_database_manifest(BUNDLED_MODULE_DESCRIPTORS)
        model = models[model_name]
        copied_table = manifest.metadata.tables[model.__tablename__]
        referenced_table = next(iter(copied_table.foreign_keys)).column.table
        assert referenced_table is manifest.metadata.tables["servers"]
        async with database.async_engine.begin() as connection:
            await connection.run_sync(manifest.metadata.create_all)
        async with database.session_factory.begin() as session:
            session.add(Server(guild=1))
        async with database.session_factory.begin() as session:
            session.add(model(guild=1, **{key: 2}))
        with pytest.raises(IntegrityError):
            async with database.session_factory.begin() as session:
                session.add(model(guild=999, **{key: 3}))
    finally:
        await database.close()
