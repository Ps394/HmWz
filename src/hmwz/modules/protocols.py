"""Protocols describing module lifecycles and supported Discord events.

The protocols define the asynchronous hooks called by the guild-scoped
module manager.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from collections.abc import Sequence
from typing import (
    TYPE_CHECKING,
    ClassVar,
    Generic,
    Protocol,
    TypeVar,
    runtime_checkable,
)

import discord

from hmwz import events

if TYPE_CHECKING:
    from hmwz.client.resources import DiscordResources
    from hmwz.db.runtime import DatabaseBackend
    from hmwz.client.overview import OverviewService
    from hmwz.client.snapshots import SnapshotService

    from .manager import Manager


@runtime_checkable
class ApplicationContext(Protocol):
    """Typed services exposed to guild-scoped extension modules."""

    resources: DiscordResources
    module_manager: Manager

    @property
    def database(self) -> DatabaseBackend:
        """Return the shared database backend."""
        ...

    @property
    def guilds(self) -> Sequence[discord.Guild]:
        """Return connected guilds."""
        ...

    @property
    def user(self) -> discord.ClientUser | None:
        """Return the authenticated bot user."""
        ...

    def get_guild(self, guild_id: int) -> discord.Guild | None:
        """Return a cached guild."""
        ...

    def is_ready(self) -> bool:
        """Return whether the Discord client is ready."""
        ...

    async def get_guild_timezone(self, guild_id: int) -> str:
        """Return the configured timezone for one guild."""
        ...

    def get_overview_service(self, guild: discord.Guild) -> OverviewService:
        """Return the shared overview service for one guild."""
        ...

    def get_snapshot_service(self, guild: discord.Guild) -> SnapshotService:
        """Return the shared snapshot service for one guild."""
        ...


@runtime_checkable
class ModuleProtocol(Protocol):
    """Contract for a guild-scoped module.

    Implementations can be created for a guild and synchronized by the manager.
    """

    guild: discord.Guild

    @classmethod
    async def create(
        cls, guild: discord.Guild, client: ApplicationContext
    ) -> ModuleProtocol:
        """Create a module instance for a guild."""
        ...

    async def sync(self, startup: bool = False) -> bool:
        """Synchronize the module's persisted state."""
        ...


@runtime_checkable
class CompositeModuleProtocol(Protocol):
    """Expose nested guild modules for neutral module type resolution."""

    @property
    def submodules(self) -> Sequence[ModuleProtocol]:
        """Return child modules owned by the composite module."""
        ...


@runtime_checkable
class GuildModuleProtocol(Protocol):
    """Contract for modules that handle guild lifecycle events."""

    async def on_guild_join(self, guild: discord.Guild) -> bool:
        """Handle the bot joining a guild."""
        ...

    async def on_guild_remove(self, guild: discord.Guild) -> bool:
        """Handle the bot leaving a guild."""
        ...


@runtime_checkable
class ContentModuleProtocol(Protocol):
    """Contract for modules that compose and synchronize domain content."""

    async def ensure(self) -> bool:
        """Compose and synchronize persisted domain content."""
        ...


MessageModuleProtocol = ContentModuleProtocol


@runtime_checkable
class RoleModuleProtocol(Protocol):
    """Contract for modules that handle guild role events."""

    async def on_guild_role_create(self, role: discord.Role) -> bool:
        """Handle creation of a guild role."""
        ...

    async def on_guild_role_update(
        self, before: discord.Role, after: discord.Role
    ) -> bool:
        """Handle an update to a guild role."""
        ...

    async def on_guild_role_delete(self, role: discord.Role) -> bool:
        """Handle deletion of a guild role."""
        ...


@runtime_checkable
class ChannelModuleProtocol(Protocol):
    """Contract for modules that handle guild channel events."""

    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> bool:
        """Handle creation of a guild channel."""
        ...

    async def on_guild_channel_update(
        self, before: discord.abc.GuildChannel, after: discord.abc.GuildChannel
    ) -> bool:
        """Handle an update to a guild channel."""
        ...

    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> bool:
        """Handle deletion of a guild channel."""
        ...


@runtime_checkable
class MemberModuleProtocol(Protocol):
    """Contract for modules that handle guild member events."""

    async def on_member_update(
        self, before: discord.Member, after: discord.Member
    ) -> bool:
        """Handle an update to a guild member."""
        ...

    async def on_raw_member_remove(self, payload: events.RawMemberRemoveEvent) -> bool:
        """Handle a member removal regardless of cache state."""
        ...


@runtime_checkable
class AccountRecord(Protocol):
    """One linked account exposed by an account provider."""

    @property
    def member(self) -> int: ...

    @property
    def member_name(self) -> str: ...

    @property
    def member_display_name(self) -> str: ...

    @property
    def account(self) -> str: ...

    @property
    def account_id(self) -> str | None: ...

    @property
    def account_name(self) -> str: ...

    @property
    def is_main(self) -> bool: ...


@runtime_checkable
class AccountProvider(Protocol):
    """Provide linked in-game accounts without coupling HmWz to an account module."""

    async def get(
        self,
        *,
        guild: discord.Guild,
        member: int | None = None,
        account: str | None = None,
        account_id: str | None = None,
    ) -> tuple[AccountRecord, ...] | None:
        """Return linked account records matching the supplied filters."""
        ...

    async def add(
        self,
        *,
        guild: discord.Guild,
        member: int,
        account: str,
        member_name: str | None = None,
        account_id: str | None = None,
        is_main: bool = False,
    ) -> bool:
        """Link one account to a member."""
        ...

    async def remove(self, *, guild: discord.Guild, member: int, account: str) -> bool:
        """Unlink one account from a member."""
        ...

    async def set_main(
        self, *, guild: discord.Guild, member: int, account: str
    ) -> bool:
        """Set one linked account as the main account."""
        ...

    async def remove_guild(self, *, guild: discord.Guild) -> bool:
        """Remove account mappings owned by a guild."""
        ...

    async def accounts_for_member(
        self, *, guild_id: int, member_id: int
    ) -> tuple[str, ...]:
        """Return account names linked to a member."""
        ...

    async def main_account_for(self, *, guild_id: int, member_id: int) -> str | None:
        """Return the member's main account name."""
        ...


type ModuleType = type[ModuleProtocol]
"""Type alias for a module class."""
type Modules = Sequence[ModuleProtocol]
"""Type alias for a sequence of module instances."""

type ModuleFactory = ModuleType | str
"""Module class or lazy ``module:attribute`` import reference."""

_ContributionType = TypeVar("_ContributionType", covariant=True)
_CONTRIBUTION_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_.-]*$")


@dataclass(frozen=True, slots=True)
class Contribution(Generic[_ContributionType]):
    """Named contribution supplied by a module descriptor."""

    key: str
    value: _ContributionType

    def __post_init__(self) -> None:
        """Validate the stable contribution key."""
        if not _CONTRIBUTION_KEY_PATTERN.fullmatch(self.key):
            raise ValueError(
                f"Contribution key {self.key!r} must be lowercase snake/dot/kebab case."
            )


def _validate_contributions(
    field_name: str, contributions: tuple[Contribution[object], ...]
) -> None:
    keys = [contribution.key for contribution in contributions]
    duplicates = sorted({key for key in keys if keys.count(key) > 1})
    if duplicates:
        raise ValueError(
            f"{field_name} contains duplicate contribution key(s): "
            f"{', '.join(duplicates)}."
        )


@dataclass(frozen=True, slots=True)
class ModuleDescriptor:
    """Describe one HmWz module or external extension."""

    contribution_fields: ClassVar[tuple[str, ...]] = (
        "commands",
        "configuration",
        "i18n",
        "api",
        "emojis",
        "database",
        "database_models",
        "database_migrations",
        "snapshot_providers",
        "snapshot_processors",
        "donation_types",
    )

    key: str
    display_name: str
    version: str
    module_factory: ModuleFactory | None = None
    dependencies: tuple[str, ...] = ()
    commands: tuple[Contribution[object], ...] = ()
    configuration: tuple[Contribution[object], ...] = ()
    i18n: tuple[Contribution[object], ...] = ()
    api: tuple[Contribution[object], ...] = ()
    emojis: tuple[Contribution[object], ...] = ()
    database: tuple[Contribution[object], ...] = ()
    database_models: tuple[Contribution[object], ...] = ()
    database_migrations: tuple[Contribution[object], ...] = ()
    snapshot_providers: tuple[Contribution[object], ...] = ()
    snapshot_processors: tuple[Contribution[object], ...] = ()
    donation_types: tuple[Contribution[object], ...] = ()

    def __post_init__(self) -> None:
        """Validate descriptor metadata and contribution namespaces."""
        if not _CONTRIBUTION_KEY_PATTERN.fullmatch(self.key):
            raise ValueError(
                f"Module key {self.key!r} must be lowercase snake/dot/kebab case."
            )
        if not self.display_name.strip():
            raise ValueError("Module display name must not be empty.")
        if not self.version.strip():
            raise ValueError("Module version must not be empty.")

        invalid_dependencies = [
            dependency
            for dependency in self.dependencies
            if not _CONTRIBUTION_KEY_PATTERN.fullmatch(dependency)
        ]
        if invalid_dependencies:
            raise ValueError(
                "Module dependencies must use valid module keys: "
                f"{', '.join(invalid_dependencies)}."
            )
        if self.key in self.dependencies:
            raise ValueError(f"Module {self.key!r} cannot depend on itself.")
        if len(self.dependencies) != len(set(self.dependencies)):
            raise ValueError(f"Module {self.key!r} contains duplicate dependencies.")

        for field_name in self.contribution_fields:
            _validate_contributions(
                field_name,
                getattr(self, field_name),
            )

    @property
    def has_module_factory(self) -> bool:
        """Return whether the descriptor contributes a guild-scoped module."""
        return self.module_factory is not None
