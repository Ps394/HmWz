"""Explicit descriptors for the modules bundled with this distribution.

Factories are lazy import references so importing this module does not load any
feature package or register translated catalogs.
"""

from __future__ import annotations

from pathlib import Path

from hmwz.configuration_contracts import ConfigurationContribution
from hmwz.database_contracts import DatabaseContribution
from hmwz.api.contracts import ApiRouterContribution
from hmwz.client.snapshots import SnapshotProcessorContribution
from hmwz.i18n import I18nCatalog

from .protocols import Contribution, ModuleDescriptor

_MODULES_DIRECTORY = Path(__file__).parent

HMWZ_CORE_DESCRIPTOR = ModuleDescriptor(
    key="hmwz",
    display_name="HmWz",
    version="0.1.0",
    commands=(
        Contribution(
            key="about-bot",
            value="hmwz.client.commands:AboutBot",
        ),
        Contribution(
            key="purge",
            value="hmwz.client.commands:Purge",
        ),
        Contribution(
            key="roles-export-members",
            value="hmwz.client.commands:RolesExportMembers",
        ),
        Contribution(
            key="set-timezone",
            value="hmwz.client.commands:SetTimezone",
        ),
        Contribution(
            key="snapshot",
            value="hmwz.client.snapshots.commands:SnapshotGroup",
        ),
    ),
)

BUNDLED_MODULE_DESCRIPTORS: tuple[ModuleDescriptor, ...] = (
    ModuleDescriptor(
        key="registration",
        display_name="Registration",
        version="0.1.0",
        module_factory=("hmwz.modules.registration.module:RegistrationModule"),
        commands=(
            Contribution(
                key="registration",
                value=("hmwz.modules.registration.commands:RegistrationGroup"),
            ),
        ),
        i18n=(
            Contribution(
                key="registration",
                value=I18nCatalog(_MODULES_DIRECTORY / "registration" / "i18n"),
            ),
        ),
        emojis=(
            Contribution(
                key="registration",
                value="hmwz.modules.registration.emojis:EMOJI_PACK",
            ),
        ),
        database=(
            Contribution(
                key="registration.models",
                value=DatabaseContribution(
                    models=(
                        "hmwz.modules.registration.models.persistence:RegistrationSettings",
                        "hmwz.modules.registration.models.persistence:RegistrationRole",
                        "hmwz.modules.registration.models.persistence:RegistrationMember",
                        "hmwz.modules.registration.models.persistence:RegistrationMessage",
                        "hmwz.modules.registration.models.persistence:RegistrationEventChannel",
                        "hmwz.modules.registration.models.persistence:RegistrationSnapshotMessage",
                    ),
                    metadata=(
                        "hmwz.modules.registration.models.persistence:metadata"
                    ),
                    migration_sources=("alembic/versions",),
                    legacy_tables=(
                        "DiscordMembers",
                        "DiscordChannels",
                        "DiscordRoles",
                    ),
                ),
            ),
        ),
    ),
    ModuleDescriptor(
        key="donation",
        display_name="Donation",
        version="0.1.0",
        module_factory="hmwz.modules.donation.module:DonationModule",
        commands=(
            Contribution(
                key="donation",
                value="hmwz.modules.donation.commands:DonationGroup",
            ),
        ),
        i18n=(
            Contribution(
                key="donation",
                value=I18nCatalog(_MODULES_DIRECTORY / "donation" / "i18n"),
            ),
        ),
        emojis=(
            Contribution(
                key="donation",
                value="hmwz.modules.donation.emojis:EMOJI_PACK",
            ),
        ),
        database=(
            Contribution(
                key="donation.models",
                value=DatabaseContribution(
                    models=(
                        "hmwz.modules.donation.models.persistence:DonationChannel",
                        "hmwz.modules.donation.models.persistence:DonationType",
                        "hmwz.modules.donation.models.persistence:Donation",
                    ),
                    metadata="hmwz.modules.donation.models.persistence:metadata",
                    migration_sources=("alembic/versions",),
                ),
            ),
        ),
    ),
    ModuleDescriptor(
        key="hs",
        display_name="Hades Star",
        version="0.1.0",
        dependencies=("registration",),
        module_factory="hmwz.modules.hs.module:HadesStarModule",
        commands=(
            Contribution(
                key="account",
                value="hmwz.modules.hs.account.commands:AccountGroup",
            ),
            Contribution(
                key="qs",
                value="hmwz.modules.hs.qs.commands:QsGroup",
            ),
            Contribution(
                key="wz",
                value="hmwz.modules.hs.wz.commands:WzGroup",
            ),
        ),
        i18n=(
            Contribution(
                key="account",
                value=I18nCatalog(_MODULES_DIRECTORY / "hs" / "account" / "i18n"),
            ),
            Contribution(
                key="qs",
                value=I18nCatalog(_MODULES_DIRECTORY / "hs" / "qs" / "i18n"),
            ),
            Contribution(
                key="wz",
                value=I18nCatalog(_MODULES_DIRECTORY / "hs" / "wz" / "i18n"),
            ),
        ),
        api=(
            Contribution(
                key="qs",
                value=ApiRouterContribution(
                    key="qs",
                    router_factory="hmwz.modules.hs.qs.api:create_router",
                    prefix="/v1/qs",
                    tags=("qs",),
                    permissions=("qs.read", "qs.report"),
                ),
            ),
        ),
        configuration=(
            Contribution(
                key="hs.qs",
                value=ConfigurationContribution(
                    schema="hmwz.modules.hs.configuration:QS_CONFIGURATION",
                    legacy_paths=("hs.qs",),
                ),
            ),
            Contribution(
                key="hs.wz",
                value=ConfigurationContribution(
                    schema="hmwz.modules.hs.configuration:WZ_CONFIGURATION",
                    legacy_paths=("hs.wz", "wz_registration"),
                ),
            ),
        ),
        emojis=(
            Contribution(
                key="qs",
                value="hmwz.modules.hs.qs.emojis:EMOJI_PACK",
            ),
            Contribution(
                key="hs.donation",
                value="hmwz.modules.hs.emojis:EMOJI_PACK",
            ),
        ),
        database=(
            Contribution(
                key="hs.account.models",
                value=DatabaseContribution(
                    models=("hmwz.modules.hs.account.models:MemberGameAccount",),
                    metadata=(
                        "hmwz.modules.hs.account.models.game_account:metadata"
                    ),
                    migration_sources=("alembic/versions",),
                ),
            ),
            Contribution(
                key="hs.qs.models",
                value=DatabaseContribution(
                    models=(
                        "hmwz.modules.hs.qs.models.persistence:HsQsEvent",
                        "hmwz.modules.hs.qs.models.persistence:HsQsPhase",
                        "hmwz.modules.hs.qs.models.persistence:HsQsMember",
                        "hmwz.modules.hs.qs.models.persistence:HsQsBase",
                        "hmwz.modules.hs.qs.models.persistence:HsQsBoost",
                    ),
                    metadata="hmwz.modules.hs.qs.models.persistence:metadata",
                    migration_sources=("alembic/versions",),
                    required_modules=("hs",),
                    legacy_tables=(
                        "QsList",
                        "QsRegistration",
                        "QsRegistrations",
                        "QsRoles",
                    ),
                ),
            ),
            Contribution(
                key="hs.wz.models",
                value=DatabaseContribution(
                    models=(
                        "hmwz.modules.hs.wz.models.persistence:HsWzRole",
                        "hmwz.modules.hs.wz.models.persistence:HsWzChannel",
                    ),
                    metadata="hmwz.modules.hs.wz.models.persistence:metadata",
                    migration_sources=("alembic/versions",),
                    required_modules=("hs",),
                    legacy_tables=(
                        "WzConfiguration",
                        "Configuration",
                        "WzConfig",
                    ),
                ),
            ),
        ),
        snapshot_processors=(
            Contribution(
                key="qs.base-destroyed",
                value=SnapshotProcessorContribution(
                    snapshot_type="QuantumStarBaseDestroyed",
                    factory=(
                        "hmwz.modules.hs.qs.snapshot_processor:"
                        "HsWebhookBaseDestroyedProcessor"
                    ),
                    module_key="qs",
                ),
            ),
            Contribution(
                key="qs.artifact-boosted",
                value=SnapshotProcessorContribution(
                    snapshot_type="QuantumStarArtifactBoosted",
                    factory=(
                        "hmwz.modules.hs.qs.snapshot_processor:"
                        "HsWebhookArtifactBoostedProcessor"
                    ),
                    module_key="qs",
                ),
            ),
        ),
        donation_types=(
            Contribution(
                key="credit",
                value="hmwz.modules.hs.donation:CREDIT_DONATION",
            ),
            Contribution(
                key="crystal",
                value="hmwz.modules.hs.donation:CRYSTAL_DONATION",
            ),
        ),
    ),
)
