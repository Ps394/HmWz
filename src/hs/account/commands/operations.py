"""Application operations shared by account commands and the management panel."""

from __future__ import annotations

import discord

from hs.module import HadesStarModule


async def rename_linked_account(
    *,
    guild: discord.Guild,
    member: discord.Member,
    module: HadesStarModule,
    account: str,
    new_account: str,
) -> bool:
    """Rename an unverified account and dependent registration references."""
    if not await module.game_accounts.rename(
        guild=guild,
        member=member.id,
        account=account,
        new_account=new_account,
    ):
        return False
    if not await module.registration.registrations.rename_account(
        guild=guild,
        member=member.id,
        account=account,
        new_account=new_account,
    ):
        await module.game_accounts.rename(
            guild=guild,
            member=member.id,
            account=new_account,
            new_account=account,
        )
        return False
    await module.registration.compose_registration_overview(force=True)
    return True


async def remove_linked_account(
    *,
    guild: discord.Guild,
    member: discord.Member,
    module: HadesStarModule,
    account: str,
) -> bool:
    """Remove an owned account, its registrations, and obsolete Discord roles."""
    linked = await module.game_accounts.get(
        guild=guild, member=member.id, account=account
    )
    if not linked:
        return False

    canonical_account = linked[0].account
    registrations = await module.registration.registrations.get(
        guild=guild, member=member.id, account=canonical_account
    )
    all_registrations = await module.registration.registrations.get(
        guild=guild, member=member.id
    )
    role_ids = {
        record.role for record in registrations or () if record.role is not None
    }
    other_role_ids = {
        record.role
        for record in all_registrations or ()
        if record.account.casefold() != canonical_account.casefold()
        and record.role is not None
    }
    for role_id in role_ids - other_role_ids:
        role = guild.get_role(role_id)
        if role is not None and role in member.roles:
            await member.remove_roles(role, reason="WZ game account unlinked")

    if registrations and not await module.registration.registrations.remove(
        guild=guild, member=member.id, account=canonical_account
    ):
        return False
    if not await module.game_accounts.remove(
        guild=guild, member=member.id, account=canonical_account
    ):
        return False
    await module.registration.compose_registration_overview(force=True)
    return True
