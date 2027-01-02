"""Validate and import Discord-to-game-account mappings."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Literal, TypedDict

import discord

from hmwz.modules.protocols import AccountProvider


class AccountEntry(TypedDict):
    discord_username: str
    players: list[str]


type ImportStatus = Literal["add", "existing", "conflict", "unresolved"]


@dataclass
class ImportResult:
    imported: int = 0
    existing: int = 0
    skipped: int = 0
    issues: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ImportPreviewEntry:
    """One resolved import mapping and its prospective action."""

    status: ImportStatus
    discord_username: str
    account: str
    member_id: int | None = None
    member_name: str | None = None
    reason: str | None = None


@dataclass(frozen=True, slots=True)
class ImportPreview:
    """Fully validated account import without database writes."""

    entries: tuple[ImportPreviewEntry, ...]

    @property
    def additions(self) -> tuple[ImportPreviewEntry, ...]:
        """Return entries that will be inserted on confirmation."""
        return tuple(entry for entry in self.entries if entry.status == "add")

    def count(self, status: ImportStatus) -> int:
        """Count preview entries with one status."""
        return sum(entry.status == status for entry in self.entries)


def parse_entries(content: str | bytes) -> list[AccountEntry]:
    """Validate all entries before importing any accounts."""
    data = json.loads(content)
    if not isinstance(data, list):
        raise ValueError("The JSON must contain a list of account entries")
    entries: list[AccountEntry] = []
    for entry in data:
        if not isinstance(entry, dict):
            raise ValueError("Every account entry must be an object")
        username = entry.get("discord_username")
        players = entry.get("players")
        if (
            not isinstance(username, str)
            or not username.strip()
            or not isinstance(players, list)
            or not players
            or not all(
                isinstance(player, str) and 2 <= len(player.strip()) <= 100
                for player in players
            )
        ):
            raise ValueError("Invalid account entry")
        entries.append(
            {
                "discord_username": username.strip(),
                "players": [player.strip() for player in players],
            }
        )
    return entries


async def import_entries(
    guild: discord.Guild,
    repository: AccountProvider,
    entries: list[AccountEntry],
) -> ImportResult:
    """Build a preview and apply its additions for legacy callers."""
    preview = await preview_entries(guild, repository, entries)
    return await apply_preview(guild, repository, preview)


async def preview_entries(
    guild: discord.Guild,
    repository: AccountProvider,
    entries: list[AccountEntry],
) -> ImportPreview:
    """Resolve all import entries without changing persisted accounts."""
    members: dict[str, list[discord.Member]] = {}
    async for member in guild.fetch_members(limit=None):
        members.setdefault(member.name.casefold(), []).append(member)
        if member.discriminator != "0":
            members.setdefault(str(member).casefold(), []).append(member)

    preview_entries: list[ImportPreviewEntry] = []
    planned_owners: dict[str, int] = {}
    for entry in entries:
        username = entry["discord_username"]
        matches = members.get(username.casefold(), [])
        if len(matches) != 1:
            reason = f"Discord username {username!r}: {len(matches)} matches"
            preview_entries.extend(
                ImportPreviewEntry(
                    status="unresolved",
                    discord_username=username,
                    account=player,
                    reason=reason,
                )
                for player in entry["players"]
            )
            continue
        member = matches[0]
        for player in entry["players"]:
            existing = await repository.get(guild=guild, account=player)
            if existing:
                if existing[0].member == member.id:
                    preview_entries.append(
                        ImportPreviewEntry(
                            status="existing",
                            discord_username=username,
                            account=player,
                            member_id=member.id,
                            member_name=member.name,
                        )
                    )
                else:
                    preview_entries.append(
                        ImportPreviewEntry(
                            status="conflict",
                            discord_username=username,
                            account=player,
                            member_id=member.id,
                            member_name=member.name,
                            reason="Already owned by another member",
                        )
                    )
                continue
            planned_owner = planned_owners.get(player.casefold())
            if planned_owner is not None:
                preview_entries.append(
                    ImportPreviewEntry(
                        status="existing" if planned_owner == member.id else "conflict",
                        discord_username=username,
                        account=player,
                        member_id=member.id,
                        member_name=member.name,
                        reason=(
                            "Duplicate entry"
                            if planned_owner == member.id
                            else "Conflicting duplicate entry"
                        ),
                    )
                )
                continue
            planned_owners[player.casefold()] = member.id
            preview_entries.append(
                ImportPreviewEntry(
                    status="add",
                    discord_username=username,
                    account=player,
                    member_id=member.id,
                    member_name=member.name,
                )
            )
    return ImportPreview(tuple(preview_entries))


async def apply_preview(
    guild: discord.Guild,
    repository: AccountProvider,
    preview: ImportPreview,
) -> ImportResult:
    """Persist the additions from one previously shown preview."""
    result = ImportResult(existing=preview.count("existing"))
    result.skipped = preview.count("conflict") + preview.count("unresolved")
    result.issues.extend(
        entry.reason or f"Account {entry.account!r}: {entry.status}"
        for entry in preview.entries
        if entry.status in ("conflict", "unresolved")
    )
    for entry in preview.additions:
        assert entry.member_id is not None
        existing = await repository.get(guild=guild, account=entry.account)
        if existing:
            if existing[0].member == entry.member_id:
                result.existing += 1
            else:
                result.skipped += 1
                result.issues.append(
                    f"Account {entry.account!r}: ownership changed after preview"
                )
            continue
        if await repository.add(
            guild=guild,
            member=entry.member_id,
            member_name=entry.member_name or "",
            account=entry.account,
        ):
            result.imported += 1
        else:
            result.skipped += 1
            result.issues.append(f"Account {entry.account!r}: database insert failed")
    return result
