"""Guild-scoped Hades Star extension composition."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import discord

from hmwz.modules.hs.account.repositories import MemberGameAccountRepository
from hmwz.modules.hs.qs.module import QsModule
from hmwz.modules.hs.wz.module import WzModule
from hmwz.modules.module import Module

if TYPE_CHECKING:
    from hmwz.modules.protocols import ApplicationContext


    class HadesStarModule(Module):
    """Compose Hades Star account, QS, and WZ services behind one module."""

    module_key = "hs"

    def __init__(self, guild: discord.Guild, client: ApplicationContext) -> None:
        super().__init__(guild, client)
        self.account_provider = MemberGameAccountRepository(self.database)
        self.game_accounts = self.account_provider
        self.qs = QsModule(guild, client)
        self.wz = WzModule(guild, client)
        self.bases = self.qs.bases
        self.publisher = self.qs.publisher

    async def sync(self, startup: bool = False) -> bool:
        """Synchronize every Hades Star submodule."""
        results = await asyncio.gather(
            self.account_provider.migrate_schema(),
            self.qs.sync(startup=startup),
            self.wz.sync(startup=startup),
        )
        return all(results)

    async def ensure(self) -> bool:
        """Ensure content owned by the QS submodule."""
        ensure = getattr(self.qs, "ensure", None)
        return await ensure() if ensure is not None else True

    async def close(self) -> None:
        """Close submodule resources that expose a close hook."""
        for submodule in (self.qs, self.wz):
            close = getattr(submodule, "close", None)
            if close is not None:
                await close()

    async def get(
        self,
        *,
        guild: discord.Guild,
        member: int | None = None,
        account: str | None = None,
        account_id: str | None = None,
    ) -> object:
        return await self.account_provider.get(
            guild=guild,
            member=member,
            account=account,
            account_id=account_id,
        )

    async def remove_guild(self, *, guild: discord.Guild) -> bool:
        return await self.account_provider.remove_guild(guild=guild)

    async def accounts_for_member(
        self, *, guild_id: int, member_id: int
    ) -> tuple[str, ...]:
        return await self.account_provider.accounts_for_member(
            guild_id=guild_id,
            member_id=member_id,
        )

    async def main_account_for(
        self, *, guild_id: int, member_id: int
    ) -> str | None:
        return await self.account_provider.main_account_for(
            guild_id=guild_id,
            member_id=member_id,
        )

    def __getattr__(self, name: str) -> object:
        """Forward Hades Star lifecycle handlers to the owning submodules."""
        handlers = [
            getattr(submodule, name)
            for submodule in (self.qs, self.wz)
            if hasattr(submodule, name)
        ]
        if not handlers:
            raise AttributeError(name)

        async def dispatch(*args: object, **kwargs: object) -> bool:
            results = await asyncio.gather(
                *(handler(*args, **kwargs) for handler in handlers),
                return_exceptions=True,
            )
            if any(isinstance(result, Exception) for result in results):
                return False
            return all(bool(result) for result in results)

        return dispatch
