"""Moderator account import with preview and explicit confirmation."""

from __future__ import annotations

import io
import logging
from typing import TYPE_CHECKING

import discord
from discord import Interaction, app_commands

from hmwz.configuration import MODERATOR_ROLES
from hmwz.i18n import CommandLocalizations, t
from hmwz.ui.components.ephemeral_view import EphemeralView
from hmwz.ui.embeds import create_embed
from hmwz.ui.messages import send_followup
from hmwz.utils.interactions import log_interaction
from hs.account.importer import (
    ImportPreview,
    apply_preview,
    parse_entries,
    preview_entries,
)

from .common import command_description, get_member_context

if TYPE_CHECKING:
    from hs.module import HadesStarModule

logger = logging.getLogger(__name__)
MAX_IMPORT_SIZE = 2 * 1024 * 1024


class AccountImportConfirmation(EphemeralView):
    """Show import changes and apply them after moderator confirmation."""

    def __init__(
        self,
        *,
        guild: discord.Guild,
        moderator: discord.Member,
        module: HadesStarModule,
        preview: ImportPreview,
        context: Interaction,
    ) -> None:
        super().__init__(timeout=300)
        self.guild = guild
        self.moderator_id = moderator.id
        self.module = module
        self.preview = preview
        self.apply.label = t(context, "account.import.apply")
        self.cancel.label = t(context, "account.import.cancel")

    async def interaction_check(self, interaction: Interaction) -> bool:
        member = interaction.user
        if (
            member.id == self.moderator_id
            and isinstance(member, discord.Member)
            and any(role.name in MODERATOR_ROLES for role in member.roles)
        ):
            return True
        await self.send_temporary_response(
            interaction, t(interaction, "account.import.denied")
        )
        return False

    @discord.ui.button(
        label="Apply",
        style=discord.ButtonStyle.success,
        custom_id="account_import_apply",
        row=0,
    )
    async def apply(self, interaction: Interaction, button: discord.ui.Button) -> None:
        await interaction.response.defer()
        result = await apply_preview(
            self.guild, self.module.game_accounts, self.preview
        )
        self.stop()
        await interaction.edit_original_response(
            content=t(
                interaction,
                "account.import.result",
                imported=result.imported,
                existing=result.existing,
                skipped=result.skipped,
            ),
            embed=None,
            view=None,
        )
        if result.issues:
            await send_followup(
                interaction,
                file=discord.File(
                    io.BytesIO(("\n".join(result.issues) + "\n").encode()),
                    filename="account-import-report.txt",
                ),
            )

    @discord.ui.button(
        label="Cancel",
        style=discord.ButtonStyle.secondary,
        custom_id="account_import_cancel",
        row=0,
    )
    async def cancel(self, interaction: Interaction, button: discord.ui.Button) -> None:
        self.stop()
        await interaction.response.edit_message(
            content=t(interaction, "account.import.cancelled"),
            embed=None,
            view=None,
        )


def _preview_embed(interaction: Interaction, preview: ImportPreview) -> discord.Embed:
    additions = preview.count("add")
    existing = preview.count("existing")
    conflicts = preview.count("conflict")
    unresolved = preview.count("unresolved")
    lines = [
        t(
            interaction,
            "account.import.preview_summary",
            additions=additions,
            existing=existing,
            conflicts=conflicts,
            unresolved=unresolved,
        )
    ]
    samples = [
        (f"{entry.status}: @{entry.discord_username} -> {entry.account}").replace(
            "`", "'"
        )
        for entry in preview.entries[:20]
    ]
    if samples:
        lines.append("```text\n" + "\n".join(samples) + "\n```")
    if len(preview.entries) > len(samples):
        lines.append(
            t(
                interaction,
                "account.import.preview_more",
                count=len(preview.entries) - len(samples),
            )
        )
    return create_embed(
        title=t(interaction, "account.import.preview_title"),
        description="\n".join(lines)[:4096],
        color=discord.Color.blurple(),
    )


@app_commands.command(
    name="import",
    description=command_description(
        "command.description.account.import",
        "Preview and import game accounts from a JSON file",
    ),
)
@app_commands.guild_only()
@app_commands.checks.has_any_role(*MODERATOR_ROLES)
@app_commands.describe(
    file=app_commands.locale_str(
        CommandLocalizations.get("en", {}).get(
            "parameter.description.account.import.file", "JSON file"
        ),
        key="account.import.file.description",
    )
)
@app_commands.checks.cooldown(1, 60, key=lambda interaction: interaction.guild_id)
async def account_import(interaction: Interaction, file: discord.Attachment) -> None:
    """Preview account mappings and require moderator confirmation."""
    await interaction.response.defer(ephemeral=True)
    if not file.filename.lower().endswith(".json") or file.size > MAX_IMPORT_SIZE:
        await send_followup(interaction, t(interaction, "account.import.invalid"))
        return
    try:
        content = await file.read()
        if len(content) > MAX_IMPORT_SIZE:
            raise ValueError("File exceeds size limit")
        entries = parse_entries(content)
        context = await get_member_context(interaction)
        if context is None:
            raise RuntimeError("Member context unavailable")
        guild, member, module = context
        preview = await preview_entries(guild, module.game_accounts, entries)
    except (ValueError, UnicodeDecodeError, RecursionError):
        await send_followup(interaction, t(interaction, "account.import.invalid"))
        return
    except discord.HTTPException:
        logger.exception(
            "%s Failed to download account import.", log_interaction(interaction)
        )
        await send_followup(interaction, t(interaction, "account.import.error"))
        return
    except Exception:
        logger.exception(
            "%s Account import preview failed.", log_interaction(interaction)
        )
        await send_followup(interaction, t(interaction, "account.import.error"))
        return

    view = AccountImportConfirmation(
        guild=guild,
        moderator=member,
        module=module,
        preview=preview,
        context=interaction,
    )
    if len(preview.entries) > 20:
        view.message = await send_followup(
            interaction,
            embed=_preview_embed(interaction, preview),
            file=discord.File(
                io.BytesIO(
                    (
                        "\n".join(
                            f"{entry.status}: @{entry.discord_username} -> "
                            f"{entry.account}"
                            for entry in preview.entries
                        )
                        + "\n"
                    ).encode()
                ),
                filename="account-import-preview.txt",
            ),
            view=view,
        )
    else:
        view.message = await send_followup(
            interaction,
            embed=_preview_embed(interaction, preview),
            view=view,
        )
