"""Shared values and loaders for the account-management panel."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .menu import AccountManageView

type AccountEntries = tuple[tuple[str, bool], ...]


def parse_main_preference(value: str) -> bool | None:
    """Parse the optional localized yes/no field from the add-account modal."""
    normalized = value.strip().casefold()
    if normalized in {"", "no", "nein", "false", "0"}:
        return False
    if normalized in {"yes", "ja", "true", "1"}:
        return True
    return None


async def account_records(view: AccountManageView) -> AccountEntries:
    """Load owned account names and their main-account markers."""
    records = await view.module.game_accounts.get(
        guild=view.guild, member=view.member.id
    )
    return tuple((record.account, record.is_main) for record in records or ())
