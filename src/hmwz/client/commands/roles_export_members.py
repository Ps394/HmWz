"""Application command for exporting guild members by selected roles."""

from __future__ import annotations

import csv
import io
import logging
from collections.abc import Iterable
from typing import Awaitable, cast

import discord
from discord import Interaction, app_commands

from hmwz.configuration import MODERATOR_ROLES
from hmwz.i18n import CommandLocalizations, t
from hmwz.ui.components.ephemeral_view import EphemeralView
from hmwz.ui.messages import (
    delete_temporary_message,
    send_initial_response,
    send_temporary_followup,
    send_temporary_response,
)

logger = logging.getLogger(__name__)


class RolesExportMembersView(EphemeralView):
    """Role picker with export and cancel actions."""

    def __init__(
        self,
        *,
        owner_id: int,
        guild: discord.Guild,
        context: discord.Interaction,
    ) -> None:
        super().__init__(timeout=180)
        self.owner_id = owner_id
        self.guild = guild
        self.selected_roles: list[discord.Role] = []

        self.role_select: discord.ui.RoleSelect = discord.ui.RoleSelect(
            placeholder=t(context, "hmwz.roles_export.role_placeholder"),
            min_values=0,
            max_values=25,
            row=0,
        )
        setattr(self.role_select, "callback", self._select_roles)
        self.add_item(self.role_select)

        export_button: discord.ui.Button = discord.ui.Button(
            label=t(context, "hmwz.roles_export.button.export"),
            style=discord.ButtonStyle.primary,
            row=1,
        )
        setattr(export_button, "callback", self._export)
        self.add_item(export_button)

        cancel_button: discord.ui.Button = discord.ui.Button(
            label=t(context, "hmwz.roles_export.button.cancel"),
            style=discord.ButtonStyle.secondary,
            row=1,
        )
        setattr(cancel_button, "callback", self._cancel)
        self.add_item(cancel_button)

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id == self.owner_id:
            return True
        await self.send_temporary_response(
            interaction,
            t(interaction, "hmwz.roles_export.error.owner_only"),
        )
        return False

    async def _select_roles(self, interaction: discord.Interaction) -> None:
        if not await self.interaction_check(interaction):
            return
        self.selected_roles = list(self.role_select.values)
        self.role_select.default_values = [
            discord.SelectDefaultValue(
                id=role.id,
                type=discord.SelectDefaultValueType.role,
            )
            for role in sorted(self.selected_roles, key=lambda role: role.id)
        ]
        await interaction.response.defer(thinking=False)

    async def _export(self, interaction: discord.Interaction) -> None:
        if not await self.interaction_check(interaction):
            return
        if not self.selected_roles:
            await self.send_temporary_response(
                interaction,
                t(interaction, "hmwz.roles_export.error.no_roles"),
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        self.stop()
        await delete_temporary_message(self.message)
        try:
            await _ensure_members_loaded(self.guild)
            csv_content = build_roles_export_csv(
                getattr(self.guild, "members", []),
                self.selected_roles,
                headers=(
                    t(interaction, "hmwz.roles_export.csv.username"),
                    t(interaction, "hmwz.roles_export.csv.display_name"),
                    t(interaction, "hmwz.roles_export.csv.count"),
                ),
            )
            payload = csv_content.encode("utf-8-sig")
            csv_file = discord.File(
                io.BytesIO(payload),
                filename=f"roles_export_members_{self.guild.id}.csv",
            )
            await send_temporary_followup(
                interaction,
                t(interaction, "hmwz.roles_export.success"),
                file=csv_file,
                ephemeral=True,
                delay=None,
            )
        except Exception:
            logger.exception(
                "Failed to export members for guild %s.",
                getattr(self.guild, "id", "unknown"),
            )
            await send_temporary_followup(
                interaction,
                t(interaction, "hmwz.roles_export.error.export_failed"),
                ephemeral=True,
            )

    async def _cancel(self, interaction: discord.Interaction) -> None:
        if not await self.interaction_check(interaction):
            return
        await self.dismiss(interaction)


async def _ensure_members_loaded(guild: discord.Guild) -> None:
    """Load uncached members when the Discord API supports it."""
    chunk = getattr(guild, "chunk", None)
    if callable(chunk):
        await cast(Awaitable[object], chunk(cache=True))


def build_roles_export_csv(
    members: Iterable[discord.Member],
    roles: Iterable[discord.Role],
    *,
    headers: tuple[str, str, str] = (
        "Discord_User",
        "Member_Anzeigename",
        "Anzahl",
    ),
) -> str:
    """Build a semicolon-separated member-role matrix."""
    selected_roles = sorted(
        list(roles),
        key=lambda role: (role.name.casefold(), role.id),
    )
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, delimiter=";", lineterminator="\n")
    writer.writerow([*headers, *(role.name for role in selected_roles)])

    selected_role_ids = {role.id for role in selected_roles}
    for member in sorted(
        (
            member
            for member in members
            if not getattr(member, "bot", False)
            and selected_role_ids.intersection(
                role.id for role in getattr(member, "roles", [])
            )
        ),
        key=lambda member: (
            getattr(member, "display_name", "").casefold(),
            getattr(member, "name", "").casefold(),
            getattr(member, "id", 0),
        ),
    ):
        member_role_ids = {role.id for role in getattr(member, "roles", [])}
        matches = [role for role in selected_roles if role.id in member_role_ids]
        writer.writerow(
            [
                getattr(member, "name", ""),
                getattr(member, "display_name", ""),
                len(matches),
                *("1" if role in matches else "0" for role in selected_roles),
            ]
        )
    return buffer.getvalue()


@app_commands.checks.has_any_role(*MODERATOR_ROLES)
@app_commands.guild_only()
@app_commands.checks.bot_has_permissions(attach_files=True)
@app_commands.command(
    name="roles-export-members",
    description=discord.app_commands.locale_str(
        CommandLocalizations.get("en", {}).get(
            "command.description.hmwz.roles_export_members",
            "Export members based on selected roles",
        ),
        key="hmwz.roles_export_members.description",
    ),
)
async def RolesExportMembers(interaction: Interaction) -> None:
    """Open the role selection panel for a member CSV export."""
    guild = interaction.guild
    if guild is None:
        await send_temporary_response(
            interaction,
            t(interaction, "hmwz.roles_export.error.guild_only"),
        )
        return

    view = RolesExportMembersView(
        owner_id=interaction.user.id,
        guild=guild,
        context=interaction,
    )
    await send_initial_response(
        interaction,
        t(interaction, "hmwz.roles_export.prompt"),
        view=view,
        ephemeral=True,
    )
    view.message = await interaction.original_response()


__all__ = ["RolesExportMembers", "RolesExportMembersView", "build_roles_export_csv"]
