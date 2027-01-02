"""Explicit descriptor for the Hades Star extension."""

from __future__ import annotations

from pathlib import Path

from hmwz.api.contracts import ApiRouterContribution
from hmwz.client.snapshots import SnapshotProcessorContribution
from hmwz.configuration_contracts import ConfigurationContribution
from hmwz.database_contracts import DatabaseContribution
from hmwz.i18n import I18nCatalog
from hmwz.modules.protocols import Contribution, ModuleDescriptor

_EXTENSION_DIRECTORY = Path(__file__).parent

HADESSTAR_DESCRIPTOR = ModuleDescriptor(
    key="hs",
    display_name="Hades Star",
    version="0.1.0",
    module_factory="hs.module:HadesStarModule",
    commands=(Contribution(key="hs", value="hs.commands:HsCommandGroup"),),
    configuration=(
        Contribution(
            key="hs.qs",
            value=ConfigurationContribution(
                schema="hs.configuration:QS_CONFIGURATION",
                legacy_paths=("hs.qs",),
            ),
        ),
        Contribution(
            key="hs.wz",
            value=ConfigurationContribution(
                schema="hs.configuration:WZ_CONFIGURATION",
                legacy_paths=("hs.wz", "wz_registration"),
            ),
        ),
    ),
    i18n=(
        Contribution(
            key="hs",
            value=I18nCatalog(_EXTENSION_DIRECTORY / "i18n"),
        ),
        Contribution(
            key="registration",
            value=I18nCatalog(_EXTENSION_DIRECTORY / "registration" / "i18n"),
        ),
        Contribution(
            key="account",
            value=I18nCatalog(_EXTENSION_DIRECTORY / "account" / "i18n"),
        ),
        Contribution(
            key="fs",
            value=I18nCatalog(_EXTENSION_DIRECTORY / "fs" / "i18n"),
        ),
        Contribution(
            key="qs",
            value=I18nCatalog(_EXTENSION_DIRECTORY / "qs" / "i18n"),
        ),
        Contribution(
            key="wz",
            value=I18nCatalog(_EXTENSION_DIRECTORY / "wz" / "i18n"),
        ),
    ),
    api=(
        Contribution(
            key="qs",
            value=ApiRouterContribution(
                key="qs",
                router_factory="hs.qs.api:create_router",
                prefix="/v1/qs",
                tags=("qs",),
                permissions=("qs.read", "qs.report"),
            ),
        ),
    ),
    emojis=(
        Contribution(
            key="registration",
            value="hs.registration.emojis:EMOJI_PACK",
        ),
        Contribution(key="qs", value="hs.qs.emojis:EMOJI_PACK"),
        Contribution(key="fs", value="hs.fs.emojis:EMOJI_PACK"),
    ),
    database=(
        Contribution(
            key="registration.models",
            value=DatabaseContribution(
                models=(
                    "hs.registration.models.persistence:RegistrationSettings",
                    "hs.registration.models.persistence:RegistrationRole",
                    "hs.registration.models.persistence:RegistrationMember",
                    "hs.registration.models.persistence:RegistrationMessage",
                    "hs.registration.models.persistence:RegistrationEventChannel",
                    "hs.registration.models.persistence:RegistrationSnapshotMessage",
                ),
                metadata="hs.registration.models.persistence:metadata",
                migration_sources=("alembic/versions",),
                legacy_tables=("DiscordMembers", "DiscordChannels", "DiscordRoles"),
            ),
        ),
        Contribution(
            key="fs.models",
            value=DatabaseContribution(
                models=(
                    "hs.fs.models.persistence:DonationChannel",
                    "hs.fs.models.persistence:DonationType",
                    "hs.fs.models.persistence:Donation",
                ),
                metadata="hs.fs.models.persistence:metadata",
                migration_sources=("alembic/versions",),
            ),
        ),
        Contribution(
            key="hs.account.models",
            value=DatabaseContribution(
                models=("hs.account.models:MemberGameAccount",),
                metadata="hs.account.models.game_account:metadata",
                migration_sources=("alembic/versions",),
            ),
        ),
        Contribution(
            key="hs.qs.models",
            value=DatabaseContribution(
                models=(
                    "hs.qs.models.persistence:HsQsEvent",
                    "hs.qs.models.persistence:HsQsPhase",
                    "hs.qs.models.persistence:HsQsMember",
                    "hs.qs.models.persistence:HsQsBase",
                    "hs.qs.models.persistence:HsQsBoost",
                ),
                metadata="hs.qs.models.persistence:metadata",
                migration_sources=("alembic/versions",),
                legacy_tables=(
                    "QsList",
                    "QsRegistration",
                    "QsRegistrations",
                    "QsRoles",
                ),
            ),
        ),
        Contribution(
            key="hs.qs.donation.models",
            value=DatabaseContribution(
                models=(
                    "hs.qs.donation.models.persistence:DonationChannel",
                    "hs.qs.donation.models.persistence:DonationType",
                    "hs.qs.donation.models.persistence:Donation",
                ),
                metadata="hs.qs.donation.models.persistence:metadata",
                migration_sources=("alembic/versions",),
            ),
        ),
        Contribution(
            key="hs.wz.models",
            value=DatabaseContribution(
                models=(
                    "hs.wz.models.persistence:HsWzRole",
                    "hs.wz.models.persistence:HsWzChannel",
                ),
                metadata="hs.wz.models.persistence:metadata",
                migration_sources=("alembic/versions",),
                legacy_tables=("WzConfiguration", "Configuration", "WzConfig"),
            ),
        ),
    ),
    snapshot_processors=(
        Contribution(
            key="hs.account.observer",
            value=SnapshotProcessorContribution(
                snapshot_type="*",
                factory="hs.account.snapshot_processor:AccountSnapshotProcessor",
                module_key="hs",
            ),
        ),
        Contribution(
            key="qs.base-destroyed",
            value=SnapshotProcessorContribution(
                snapshot_type="QuantumStarBaseDestroyed",
                factory=("hs.qs.snapshot_processor:HsWebhookBaseDestroyedProcessor"),
                module_key="qs",
            ),
        ),
        Contribution(
            key="qs.artifact-boosted",
            value=SnapshotProcessorContribution(
                snapshot_type="QuantumStarArtifactBoosted",
                factory=("hs.qs.snapshot_processor:HsWebhookArtifactBoostedProcessor"),
                module_key="qs",
            ),
        ),
    ),
)
