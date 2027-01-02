"""Guild-scoped Hades Star extension composition."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import TYPE_CHECKING, cast

import discord

from hmwz.modules.module import Module
from hmwz.modules.protocols import AccountRecord, ModuleProtocol

from .account.repositories import MemberGameAccountRepository
from .account.verification import AccountVerificationService
from .fs.module import FsModule
from .qs.module import QsModule
from .registration.module import RegistrationModule
from .wz.module import WzModule

if TYPE_CHECKING:
    from hmwz.modules.protocols import ApplicationContext


class HadesStarModule(Module):
    """Compose every Hades Star guild module behind one extension descriptor."""

    module_key = "hs"

    def __init__(self, guild: discord.Guild, client: ApplicationContext) -> None:
        super().__init__(guild, client)
        self.account_provider = MemberGameAccountRepository(self.database)
        self.game_accounts = self.account_provider
        self.account_verification = AccountVerificationService(
            guild, self.account_provider
        )
        self.registration = RegistrationModule(guild, client)
        self.qs_module = QsModule(guild, client)
        self.wz = WzModule(guild, client)
        self.fs = FsModule(guild, client)
        self.qs = self.qs_module.qs
        self.bases = self.qs_module.bases
        self.publisher = self.qs_module.publisher

    @property
    def submodules(self) -> Sequence[ModuleProtocol]:
        """Return the separately addressable guild module instances."""
        return cast(
            Sequence[ModuleProtocol],
            (
                self.registration,
                self.qs_module,
                self.wz,
                self.fs,
            ),
        )

    async def sync(self, startup: bool = False) -> bool:
        """Initialize accounts first, then all dependent Hades Star modules."""
        if not await self.account_provider.migrate_schema():
            return False
        results = await asyncio.gather(
            *(module.sync(startup=startup) for module in self.submodules)
        )
        return all(results)

    async def ensure(self) -> bool:
        """Ensure content for every child module exposing an ensure hook."""
        hooks = [
            getattr(module, "ensure")
            for module in self.submodules
            if hasattr(module, "ensure")
        ]
        return all(await asyncio.gather(*(hook() for hook in hooks)))

    async def close(self) -> None:
        """Close every child resource that owns a worker."""
        self.account_verification.cancel_all()
        hooks = [
            getattr(module, "close")
            for module in self.submodules
            if hasattr(module, "close")
        ]
        await asyncio.gather(*(hook() for hook in hooks))

    async def on_disconnect(self) -> None:
        """Notify all child modules about a gateway disconnect."""
        hooks = [
            getattr(module, "on_disconnect")
            for module in self.submodules
            if hasattr(module, "on_disconnect")
        ]
        await asyncio.gather(*(hook() for hook in hooks))

    async def on_guild_timezone_update(self, guild: discord.Guild) -> bool:
        return await self._dispatch("on_guild_timezone_update", guild)

    async def on_guild_join(self, guild: discord.Guild) -> bool:
        return await self._dispatch("on_guild_join", guild)

    async def on_guild_update(
        self, before: discord.Guild, after: discord.Guild
    ) -> bool:
        return await self._dispatch("on_guild_update", before, after)

    async def on_guild_remove(self, guild: discord.Guild) -> bool:
        return await self._dispatch("on_guild_remove", guild)

    async def on_guild_channel_create(self, channel: discord.abc.GuildChannel) -> bool:
        return await self._dispatch("on_guild_channel_create", channel)

    async def on_guild_channel_update(
        self,
        before: discord.abc.GuildChannel,
        after: discord.abc.GuildChannel,
    ) -> bool:
        return await self._dispatch("on_guild_channel_update", before, after)

    async def on_guild_channel_delete(self, channel: discord.abc.GuildChannel) -> bool:
        return await self._dispatch("on_guild_channel_delete", channel)

    async def on_guild_role_update(
        self, before: discord.Role, after: discord.Role
    ) -> bool:
        return await self._dispatch("on_guild_role_update", before, after)

    async def on_guild_role_delete(self, role: discord.Role) -> bool:
        return await self._dispatch("on_guild_role_delete", role)

    async def on_member_update(
        self, before: discord.Member, after: discord.Member
    ) -> bool:
        return await self._dispatch("on_member_update", before, after)

    async def on_raw_member_remove(self, payload: object) -> bool:
        return await self._dispatch("on_raw_member_remove", payload)

    async def get(
        self,
        *,
        guild: discord.Guild,
        member: int | None = None,
        account: str | None = None,
        account_id: str | None = None,
    ) -> tuple[AccountRecord, ...] | None:
        """Implement the account capability for dependent HmWz modules."""
        return await self.account_provider.get(
            guild=guild,
            member=member,
            account=account,
            account_id=account_id,
        )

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
        return await self.account_provider.add(
            guild=guild,
            member=member,
            account=account,
            member_name=member_name,
            account_id=account_id,
            is_main=is_main,
        )

    async def remove(self, *, guild: discord.Guild, member: int, account: str) -> bool:
        """Unlink one account from a member."""
        return await self.account_provider.remove(
            guild=guild,
            member=member,
            account=account,
        )

    async def set_main(
        self, *, guild: discord.Guild, member: int, account: str
    ) -> bool:
        """Set one linked account as the main account."""
        return await self.account_provider.set_main(
            guild=guild,
            member=member,
            account=account,
        )

    async def remove_guild(self, *, guild: discord.Guild) -> bool:
        """Remove the account mappings owned by one guild."""
        return await self.account_provider.remove_guild(guild=guild)

    async def accounts_for_member(
        self, *, guild_id: int, member_id: int
    ) -> tuple[str, ...]:
        """Return all account names linked to one member."""
        return await self.account_provider.accounts_for_member(
            guild_id=guild_id,
            member_id=member_id,
        )

    async def main_account_for(self, *, guild_id: int, member_id: int) -> str | None:
        """Return the main account name for one member."""
        return await self.account_provider.main_account_for(
            guild_id=guild_id,
            member_id=member_id,
        )

    async def _dispatch(self, method_name: str, *args: object) -> bool:
        hooks = [
            getattr(module, method_name)
            for module in self.submodules
            if hasattr(module, method_name)
        ]
        results = await asyncio.gather(*(hook(*args) for hook in hooks))
        return all(results)
