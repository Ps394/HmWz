import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import UTC, datetime
from itertools import count
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, PropertyMock, patch

import aiosqlite
import discord
import httpx
import pytest
from fastapi import FastAPI

from hmwz.api import create_app
from hmwz.client import Client
from hmwz.i18n import RuntimeLocalizations
from hmwz.modules.hs.qs.commands import QsGroup
from hmwz.modules.hs.qs.models import BaseReport, Configuration, Phase, PingSettings
from hmwz.modules.hs.qs.models.ping_settings import PING_EVENTS, PingEvent
from hmwz.modules.hs.qs.commands.maintenance import QsMaintenanceConfirmation
from hmwz.modules.hs.player_matching import find_similar_name, resolve_hs_player
from hmwz.modules.hs.qs.module import QsModule
from hmwz.modules.hs.qs.notifications import QsNotifications
from hmwz.modules.hs.qs.overview import (
    OverviewView,
    bases_embeds,
    overview_embed,
)
from hmwz.modules.hs.qs.phases.accounts import AccountChoice
from hmwz.modules.hs.qs.phases.bases.views import (
    BaseReportConfirmation,
    reporting_choices,
)
from hmwz.modules.hs.qs.phases.embeds import (
    member_list,
    participants_embed,
    phase_embed,
    phase_title,
)
from hmwz.modules.hs.qs.phases.signups.views import SignupConfirmation
from hmwz.modules.hs.qs.phases.views import PhaseView
from hmwz.modules.hs.qs.setup import (
    DateModal,
    DurationSelect,
    PhaseSelect,
    PhaseTimeButton,
    PhaseTimeModal,
    OptionalThreadToggleButton,
    QsRoleSelection,
    QsSetupView,
    PingButton,
    setup_view,
    SetupButton,
)
from hmwz.modules.hs.qs.snapshot_processor import HsWebhookBaseDestroyedProcessor
from hmwz.client.snapshots import SnapshotDocument, SnapshotProcessorRegistry
from hmwz.client.snapshots.discord_reader import DiscordJsonSnapshotReader
from hmwz.client.snapshots import SnapshotService
from hmwz.client.snapshots.processing import SnapshotProcessing
from hmwz.client.snapshots.storage import TemporarySnapshotStore
from hmwz.modules.hs.account.repositories import MemberGameAccountRepository
from hmwz.modules.hs.qs.repositories.members import MemberSignup
from hmwz.modules.hs.qs.repositories.bases import DuplicateBaseReport
from hmwz.modules.manager import Manager
from hmwz.modules.protocols import MessageModuleProtocol
from hmwz.db.legacy import Database
from hmwz.utils.loaders import fetch_message


def missing() -> discord.NotFound:
    return discord.NotFound(Mock(status=404, reason="Not Found"), "missing")


@pytest.fixture
def notification_worker() -> object:
    with patch.object(QsNotifications, "start"):
        yield


@pytest.fixture
async def environment(tmp_path: Path, notification_worker: object) -> SimpleNamespace:
    database = Database(folder=str(tmp_path), filename="module.db")
    assert await database.execute("CREATE TABLE Servers (Guild INTEGER PRIMARY KEY)")
    assert await database.execute("INSERT INTO Servers VALUES (10)")
    accounts = MemberGameAccountRepository(database)
    assert await database.execute(accounts.table)
    assert await database.execute_many(
        "INSERT INTO game_accounts (guild, member, account_name, is_main) "
        "VALUES (?, ?, ?, ?)",
        tuple(
            (10, member_id, f"Account-{member_id}", True) for member_id in range(1000)
        ),
    )
    ids = count(1000)
    messages: dict[int, Mock] = {}
    threads: dict[int, Mock] = {}
    thread_creation_messages: list[Mock] = []
    role = Mock(spec=discord.Role, id=30, name="Qs", mention="<@&30>")
    role.is_default.return_value = False
    role.mentionable = True
    moderator = Mock(spec=discord.Role, id=31, name="Moderator")
    moderator.name = "Moderator"
    moderator.is_default.return_value = False
    guild = Mock(spec=discord.Guild)
    guild.id, guild.name, guild.preferred_locale = 10, "Guild", discord.Locale.german
    guild.roles = [role, moderator]
    guild.get_role.side_effect = lambda role_id: next(
        (item for item in guild.roles if item.id == role_id), None
    )
    guild.get_thread.side_effect = threads.get
    guild.get_member.return_value = None

    async def fetch_message(message_id: int) -> Mock:
        if message_id not in messages:
            raise missing()
        return messages[message_id]

    async def send(**kwargs: object) -> Mock:
        message = Mock(spec=discord.Message)
        message.id = next(ids)
        message.content = str(kwargs.get("content", ""))
        message.edit = AsyncMock(return_value=message)
        message.sent_kwargs = kwargs
        message.delete = AsyncMock(
            side_effect=lambda **kwargs: messages.pop(message.id, None)
        )
        messages[message.id] = message
        return message

    async def create_thread(**kwargs: object) -> Mock:
        thread = Mock(spec=discord.Thread)
        thread.id, thread.parent_id, thread.archived, thread.locked = (
            next(ids),
            20,
            False,
            False,
        )
        thread.guild = guild

        async def thread_send(**kwargs: object) -> Mock:
            message = await send(**kwargs)
            message.channel = thread
            return message

        async def purge(**kwargs: object) -> list[Mock]:
            deleted = [
                message for message in messages.values() if message.channel == thread
            ]
            for message in deleted:
                messages.pop(message.id)
            return deleted

        thread.send = AsyncMock(side_effect=thread_send)
        thread.purge = AsyncMock(side_effect=purge)
        thread.delete = AsyncMock(
            side_effect=lambda **kwargs: threads.pop(thread.id, None)
        )
        thread.fetch_message = AsyncMock(side_effect=fetch_message)
        thread.edit = AsyncMock(return_value=thread)
        threads[thread.id] = thread
        notice = await channel_send(content=kwargs["name"])
        notice.type = discord.MessageType.thread_created
        notice.author = SimpleNamespace(id=999)
        thread_creation_messages.append(notice)
        return thread

    channel = Mock(spec=discord.TextChannel)
    channel.id, channel.guild = 20, guild

    async def channel_send(**kwargs: object) -> Mock:
        message = await send(**kwargs)
        message.channel = channel
        return message

    async def channel_purge(**kwargs: object) -> list[Mock]:
        deleted = [
            message for message in messages.values() if message.channel == channel
        ]
        for message in deleted:
            messages.pop(message.id)
        return deleted

    async def channel_history(*, limit: int = 100) -> AsyncIterator[Mock]:
        channel_messages = [
            message for message in messages.values() if message.channel == channel
        ]
        for message in reversed(channel_messages[-limit:]):
            yield message

    channel.send = AsyncMock(side_effect=channel_send)
    channel.purge = AsyncMock(side_effect=channel_purge)
    channel.fetch_message = AsyncMock(side_effect=fetch_message)
    channel.create_thread = AsyncMock(side_effect=create_thread)
    channel.history = channel_history
    guild.get_channel.side_effect = lambda channel_id: (
        channel if channel_id == 20 else None
    )
    client = Mock(spec=Client)
    client._database = database
    client.user = SimpleNamespace(id=999)

    async def fetch_channel(channel_id: int) -> Mock:
        if channel_id not in threads:
            raise missing()
        return threads[channel_id]

    client.fetch_channel = AsyncMock(side_effect=fetch_channel)
    client.get_guild_timezone = AsyncMock(return_value="UTC")
    guild.fetch_channel = AsyncMock(side_effect=fetch_channel)
    module = QsModule(guild, client)
    assert await module.configure(20, 30, "2026-11-01", (0, 2, 4, 6, 22))
    return SimpleNamespace(
        module=module,
        guild=guild,
        channel=channel,
        role=role,
        moderator=moderator,
        client=client,
        messages=messages,
        threads=threads,
        thread_creation_messages=thread_creation_messages,
    )


def interaction(
    environment: SimpleNamespace, *, member_id: int = 100, roles: bool = True
) -> Mock:
    member = Mock(spec=discord.Member)
    member.id, member.guild = member_id, environment.guild
    member.display_name = f"Player {member_id}"
    member.roles = [environment.role, environment.moderator] if roles else []
    context = Mock(spec=discord.Interaction)
    context.type = discord.InteractionType.component
    context.guild_id, context.guild = 10, environment.guild
    context.channel, context.channel_id = environment.channel, 20
    context.user, context.locale = member, discord.Locale.german
    response_done = False

    async def acknowledge(**kwargs: object) -> None:
        nonlocal response_done
        response_done = True

    context.response = SimpleNamespace(
        send_message=AsyncMock(),
        defer=AsyncMock(side_effect=acknowledge),
        send_modal=AsyncMock(),
        edit_message=AsyncMock(),
        is_done=lambda: response_done,
    )
    context.followup = SimpleNamespace(send=AsyncMock(return_value=Mock()))
    original = Mock(spec=discord.InteractionMessage)
    original.delete = AsyncMock()
    context.original_response = AsyncMock(return_value=original)
    context.permissions = discord.Permissions(manage_messages=True)
    context.app_permissions = discord.Permissions(
        manage_messages=True, manage_threads=True
    )
    return context


def game_account(member_id: int) -> str:
    return f"Account-{member_id}"


async def submit_base_report(
    module: QsModule,
    context: discord.Interaction,
    phase_index: int,
    *,
    member: discord.Member | None = None,
) -> None:
    reporter_id = member.id if member is not None else context.user.id
    await module.bases.report_base(
        context,
        20,
        phase_index,
        game_account=game_account(reporter_id),
        member=member,
    )


def api_app(environment: SimpleNamespace) -> FastAPI:
    environment.client.get_guild.return_value = environment.guild
    environment.guild.get_member.side_effect = lambda member_id: SimpleNamespace(
        id=member_id, display_name=f"Player {member_id}"
    )
    environment.client.is_ready.return_value = True
    environment.client.module_manager = SimpleNamespace(
        get_module=AsyncMock(return_value=environment.module)
    )
    return create_app(environment.client, token="integration-secret")


@pytest.fixture
async def bot_api(
    environment: SimpleNamespace,
) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api_app(environment)),
        base_url="http://test",
        headers={"Authorization": "Bearer integration-secret"},
    ) as client:
        yield client


async def retract_base_report(
    module: QsModule,
    context: discord.Interaction,
    phase_index: int,
    member_id: int,
) -> None:
    await module.bases.withdraw_base(
        context, 20, phase_index, member_id, game_account(member_id)
    )


def setup_button(panel: QsSetupView, action: str) -> SetupButton:
    return next(
        item
        for item in panel.children
        if isinstance(item, SetupButton) and item.action == action
    )


@pytest.mark.parametrize(
    ("locale", "label"),
    [
        (discord.Locale.german, "Anmeldungen"),
        (discord.Locale.american_english, "Signups"),
    ],
)
@pytest.mark.parametrize("count", [0, 1, 12, 100])
def test_main_overview_highlights_localized_signup_count(
    locale: discord.Locale,
    label: str,
    count: int,
) -> None:
    guild = Mock(spec=discord.Guild, preferred_locale=locale)
    phase = Phase(1, 1793491200, 42, None)
    embed = overview_embed(
        guild,
        Configuration(20, 30, "2026-11-01", None, None),
        (phase,),
        {1: tuple(range(count))},
        0,
    )
    field = embed.fields[0]
    assert field.name == "Phase 1"
    assert field.value.splitlines() == [
        f"👥 **{label}: {count}**",
        f"<t:{phase.starts_at}:F> – <t:{phase.ends_at}:t>",
        "<#42>",
    ]
    assert not field.inline
    assert len(field.value) <= 1024


@pytest.mark.parametrize(
    ("locale", "start_label", "end_label", "instructions"),
    [
        (
            discord.Locale.german,
            "Eruptionsstart",
            "Eruptionsende",
            (
                "- Anmelden: Anmelden-Schaltfläche klicken, Hauptaccount (Discord-Mitglied) verwenden oder einen verknüpften Ingame-Account auswählen und bestätigen. Mehrere Accounts sind möglich.",
                "- Abmelden: die Abmelden-Schaltfläche der Phase klicken und den Account auswählen.",
                "- Mehrere Phasen möglich – jede Anmeldung ist unabhängig.",
            ),
        ),
        (
            discord.Locale.american_english,
            "Eruption start",
            "Eruption end",
            (
                "- Join: click Sign up, use the main account (Discord member) or choose a linked in-game account, then confirm. Multiple accounts are allowed.",
                "- Leave: click the phase's Unregister button and choose the account to remove.",
                "- Multiple phases allowed – each signup is independent.",
            ),
        ),
    ],
)
def test_main_overview_explains_signups_and_shows_eruption_without_role(
    locale: discord.Locale,
    start_label: str,
    end_label: str,
    instructions: tuple[str, ...],
) -> None:
    guild = Mock(spec=discord.Guild, preferred_locale=locale)
    configuration = Configuration(
        20, 30, "2026-11-01", None, None, eruption_start=1793570400
    )
    phase = Phase(1, configuration.eruption_start + 3600, 42, None)
    embed = overview_embed(guild, configuration, (phase,), {1: (100,)}, 3)
    description = embed.description
    assert description is not None
    assert f"{start_label}: <t:{configuration.eruption_start}:F>" in description
    assert f"{end_label}: <t:{configuration.eruption_end}:F>" in description
    assert description.split("\n\n")[-1].splitlines() == list(instructions)
    assert "**3 / 40**" in description
    assert "<@&" not in str(embed.to_dict())
    assert "Qs-Rolle" not in description
    assert "Qs role" not in description
    assert len(embed) <= 6000


@pytest.mark.asyncio
@pytest.mark.parametrize("reset_mode", [False, True])
@pytest.mark.parametrize(
    "locale", [discord.Locale.german, discord.Locale.american_english]
)
async def test_setup_menu_keeps_overview_and_separates_phase_controls(
    environment: SimpleNamespace,
    reset_mode: bool,
    locale: discord.Locale,
) -> None:
    environment.guild.preferred_locale = locale
    panel = await setup_view(environment.module, 20, 100, reset_mode=reset_mode)
    if locale == discord.Locale.german:
        expected = (
            [
                "Eruptionsstart festlegen",
                "Phasen Einstellung",
                "Bestätigung",
                "Abbrechen",
            ]
            if reset_mode
            else [
                "QS-Rolle",
                "Eruptionsstart festlegen",
                "Phasen Einstellung",
                "Ping Einstellungen",
                "HS-Webhook",
                "Speichern",
                "Abbrechen",
                "Mission-Thread",
                "Eisplanet-Boost-Thread",
            ]
        )
    else:
        expected = (
            ["Set eruption start", "Phase settings", "Confirmation", "Cancel"]
            if reset_mode
            else [
                "QS role",
                "Set eruption start",
                "Phase settings",
                "Ping settings",
                "HS webhook",
                "Save",
                "Cancel",
                "Mission thread",
                "Ice planet boost thread",
            ]
        )
    assert [item.label for item in panel.children] == expected
    assert all(item.emoji for item in panel.children)
    if reset_mode:
        assert all(isinstance(item, SetupButton) for item in panel.children)
    assert all(len(row["components"]) <= 5 for row in panel.to_components())
    summary = panel.embed().to_dict()["fields"]
    assert all(len(field["value"]) <= 1024 for field in summary)
    assert len(panel.embed()) <= 6000
    context = interaction(environment)
    await setup_button(panel, "phases").callback(context)
    assert [type(item) for item in panel.children] == [
        PhaseSelect,
        PhaseTimeButton,
        DurationSelect,
        SetupButton,
    ]
    assert (
        context.response.edit_message.await_args.kwargs["embed"].to_dict()["fields"]
        == summary
    )
    await setup_button(panel, "back").callback(context)
    assert [item.label for item in panel.children] == expected
    assert panel.embed().to_dict()["fields"] == summary
    panel.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize("reset_mode", [False, True])
async def test_setup_prefills_all_saved_phase_times_and_durations(
    environment: SimpleNamespace,
    reset_mode: bool,
) -> None:
    eruption_start = int(datetime(2026, 11, 2, tzinfo=UTC).timestamp())
    assert await environment.module.configure(
        20,
        30,
        "2026-11-02",
        (0, 2, 4, 6, 8),
        minutes=(7, 14, 21, 28, 35),
        eruption_start=eruption_start,
        durations=(1, 2, 3, 1, 1),
    )
    phases = await environment.module.qs.phases(10, 20)
    panel = await setup_view(environment.module, 20, 100, reset_mode=reset_mode)
    assert panel.hours == [0, 2, 4, 6, 8]
    assert panel.minutes == [7, 14, 21, 28, 35]
    assert panel.durations == [1, 2, 3, 1, 1]
    last_phase = panel.embed().fields[9]
    assert f"<t:{phases[-1].starts_at}:F>" in last_phase.value
    assert (
        f"<t:{phases[-1].starts_at}:F> – <t:{phases[-1].ends_at}:F>" in panel.content()
    )

    context = interaction(environment)
    await setup_button(panel, "phases").callback(context)
    phase_select = next(
        item for item in panel.children if isinstance(item, PhaseSelect)
    )
    with patch.object(
        discord.ui.Select, "values", new_callable=PropertyMock, return_value=["5"]
    ):
        await phase_select.callback(context)
    await next(
        item for item in panel.children if isinstance(item, PhaseTimeButton)
    ).callback(context)
    modal = context.response.send_modal.await_args.args[0]
    assert len(modal.children) == 1
    assert modal.time_input.default == "08:35"
    panel.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "time",
    ["24:00", "12:60", "no:15", "8:35", "08-35", "０８:３５"],
)
async def test_phase_time_modal_rejects_invalid_numeric_fields(
    environment: SimpleNamespace,
    time: str,
) -> None:
    panel = await setup_view(environment.module, 20, 100)
    modal = PhaseTimeModal(panel)
    original = (panel.hours[0], panel.minutes[0])
    context = interaction(environment)
    with patch.object(
        discord.ui.TextInput,
        "value",
        new_callable=PropertyMock,
        return_value=time,
    ):
        await modal.on_submit(context)
    assert (panel.hours[0], panel.minutes[0]) == original
    context.response.send_message.assert_awaited_once()
    panel.stop()


@pytest.mark.asyncio
async def test_setup_pads_missing_legacy_phase_with_defaults(
    environment: SimpleNamespace,
) -> None:
    phases = await environment.module.qs.phases(10, 20)
    assert await environment.module.qs.database.execute(
        "DELETE FROM hs_qs_phases WHERE guild=? AND channel=? AND phase=?",
        (10, 20, 5),
    )
    panel = await setup_view(environment.module, 20, 100, reset_mode=True)
    assert len(phases) == 5
    assert panel.hours == [0, 2, 4, 6, 8]
    assert panel.minutes == [0, 0, 0, 0, 0]
    assert panel.durations == [2, 2, 2, 2, 2]
    panel.stop()


@pytest.mark.asyncio
async def test_setup_role_and_date_actions_keep_the_overview(
    environment: SimpleNamespace,
) -> None:
    panel = await setup_view(environment.module, 20, 100)
    context = interaction(environment)
    await setup_button(panel, "role").callback(context)
    arguments = context.response.edit_message.await_args.kwargs
    assert arguments["embed"].to_dict()["fields"] == panel.embed().to_dict()["fields"]
    picker = arguments["view"]
    assert isinstance(picker, QsRoleSelection)
    back = next(item for item in picker.children if isinstance(item, SetupButton))
    await back.callback(context)
    assert picker.is_finished()
    assert context.response.edit_message.await_args.kwargs["view"] is panel
    await setup_button(panel, "date").callback(context)
    modal = context.response.send_modal.await_args.args[0]
    assert isinstance(modal, DateModal)
    assert modal.date_input.default == panel.date
    assert modal.time_input.default == "00:00"
    with patch.object(
        discord.ui.TextInput,
        "value",
        new_callable=PropertyMock,
        side_effect=["2026-11-02", "00:00"],
    ):
        await modal.on_submit(context)
    assert panel.date == "2026-11-02"
    assert panel.eruption_start == int(datetime(2026, 11, 2, tzinfo=UTC).timestamp())
    assert context.response.edit_message.await_args.kwargs["view"] is panel
    assert len(panel.children) == 9
    panel.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("date", "time"),
    [
        ("2026-02-31", "12:00"),
        ("2026-11-02", "9:00"),
        ("2026-11-02", "24:00"),
    ],
)
async def test_eruption_start_modal_rejects_invalid_date_and_time(
    environment: SimpleNamespace,
    date: str,
    time: str,
) -> None:
    panel = await setup_view(environment.module, 20, 100)
    original = panel.date, panel.eruption_start
    modal = DateModal(panel)
    context = interaction(environment)
    with patch.object(
        discord.ui.TextInput,
        "value",
        new_callable=PropertyMock,
        side_effect=[date, time],
    ):
        await modal.on_submit(context)
    assert (panel.date, panel.eruption_start) == original
    context.response.send_message.assert_awaited_once()
    panel.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("date", "time"),
    [("2026-03-29", "02:30"), ("2026-10-25", "02:30")],
)
async def test_eruption_start_modal_rejects_ambiguous_or_missing_local_time(
    environment: SimpleNamespace,
    date: str,
    time: str,
) -> None:
    panel = await setup_view(environment.module, 20, 100)
    panel.timezone = "Europe/Berlin"
    original = panel.date, panel.eruption_start
    modal = DateModal(panel)
    context = interaction(environment)
    with patch.object(
        discord.ui.TextInput,
        "value",
        new_callable=PropertyMock,
        side_effect=[date, time],
    ):
        await modal.on_submit(context)
    assert (panel.date, panel.eruption_start) == original
    context.response.send_message.assert_awaited_once()
    panel.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize("event", PING_EVENTS)
async def test_ping_settings_are_draft_only_until_save(
    environment: SimpleNamespace,
    event: PingEvent,
) -> None:
    panel = await setup_view(environment.module, 20, 100)
    context = interaction(environment)
    await setup_button(panel, "pings").callback(context)
    assert len(panel.children) == 5
    toggle = next(
        item
        for item in panel.children
        if isinstance(item, PingButton) and item.event == event
    )
    await toggle.callback(context)
    assert not panel.ping_settings.is_enabled(event)
    summary = next(
        field for field in panel.embed().fields if field.name == "🔔 Automatische Pings"
    )
    assert "Aus" in summary.value
    configuration = await environment.module.qs.get(10, 20)
    assert configuration.ping_settings == PingSettings()
    await setup_button(panel, "back").callback(context)
    with patch.object(panel, "finish", AsyncMock()):
        await setup_button(panel, "save").callback(context)
    restored = await setup_view(environment.module, 20, 100)
    assert restored.ping_settings == replace(PingSettings(), **{event: False})
    panel.stop()
    restored.stop()


@pytest.mark.asyncio
async def test_setup_cancel_discards_all_draft_changes_and_rejects_strangers(
    environment: SimpleNamespace,
) -> None:
    panel = await setup_view(environment.module, 20, 100)
    context = interaction(environment)
    await setup_button(panel, "pings").callback(context)
    toggle = next(item for item in panel.children if isinstance(item, PingButton))
    await toggle.callback(interaction(environment, member_id=101))
    assert panel.ping_settings == PingSettings()
    await toggle.callback(context)
    await setup_button(panel, "back").callback(context)
    panel.role_id = 31
    panel.hours[0] = 1
    await setup_button(panel, "cancel").callback(context)
    context.delete_original_response.assert_awaited_once()
    assert panel.is_finished()
    restored = await setup_view(environment.module, 20, 100)
    assert restored.role_id == 30
    assert restored.hours[0] == 0
    assert restored.ping_settings == PingSettings()
    restored.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize("disabled_event", PING_EVENTS)
async def test_automatic_ping_switches_are_independent_and_manual_ping_is_unaffected(
    environment: SimpleNamespace,
    disabled_event: PingEvent,
) -> None:
    module = environment.module
    settings = replace(PingSettings(), **{disabled_event: False})
    assert await module.configure(
        20, 30, "2026-11-01", (0, 2, 4, 6, 22), ping_settings=settings
    )
    phase = (await module.qs.phases(10, 20))[0]
    assert await module.qs.toggle(10, 20, 1, 100)
    thread = environment.threads[phase.thread_id]
    for event in PING_EVENTS:
        sends = environment.channel.send.await_count
        thread_sends = thread.send.await_count
        if event == "phase_start":
            assert await module.phase_pings.ping_participants(20, phase)
            assert thread.send.await_count - thread_sends == (event != disabled_event)
            assert environment.channel.send.await_count == sends
        else:
            assert await module.pings.ping(20, event=event, phase_index=1)
            assert environment.channel.send.await_count - sends == (
                event != disabled_event
            )
            assert thread.send.await_count == thread_sends
    sends = environment.channel.send.await_count
    assert await module.pings.ping(20)
    assert environment.channel.send.await_count == sends + 1


@pytest.mark.asyncio
async def test_phase_start_ping_sends_only_phase_instruction_and_qs_role(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    phase = (await module.qs.phases(10, 20))[0]
    for member_id in range(100, 109):
        assert await module.qs.toggle(10, 20, phase.index, member_id)

    assert await module.phase_pings.ping_participants(20, phase)

    thread = environment.threads[phase.thread_id]
    sent = thread.send.await_args
    content = sent.kwargs["content"]
    assert content == (
        "### Phase 1 beginnt jetzt.\n"
        "<@&30> beachtet die Anmeldungen bei den Basenzerstörungen.\n"
        "**Bei Abweichungen bitte hier absprechen!**"
    )
    assert not any(f"<@{member_id}>" in content for member_id in range(100, 109))
    mentions = sent.kwargs["allowed_mentions"]
    assert mentions.roles == [environment.role]
    assert not mentions.users
    assert not mentions.everyone


@pytest.mark.asyncio
async def test_phase_start_ping_does_not_list_or_split_many_signups(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    phase = (await module.qs.phases(10, 20))[0]
    signups = tuple(range(300))
    thread = environment.threads[phase.thread_id]
    sends_before = thread.send.await_count
    with patch.object(module.qs, "members", AsyncMock(return_value=signups)) as members:
        assert await module.phase_pings.ping_participants(20, phase)

    sent_messages = thread.send.await_args_list[sends_before:]
    assert len(sent_messages) == 1
    assert sent_messages[0].kwargs["content"] == (
        "### Phase 1 beginnt jetzt.\n"
        "<@&30> beachtet die Anmeldungen bei den Basenzerstörungen.\n"
        "**Bei Abweichungen bitte hier absprechen!**"
    )
    assert not any(
        f"<@{member_id}>" in sent_messages[0].kwargs["content"] for member_id in signups
    )
    assert sent_messages[0].kwargs["allowed_mentions"].roles == [environment.role]
    members.assert_awaited_once()


@pytest.mark.asyncio
async def test_disabled_notifications_are_consumed_and_settings_survive_reset(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    settings = PingSettings(False, False, False, False)
    assert await module.configure(
        20, 30, "2026-11-01", (0, 2, 4, 6, 22), ping_settings=settings
    )
    assert await module.qs.toggle(10, 20, 1, 100)
    for number in range(8):
        await module.qs.report(
            10, 20, 1, number, game_account(number), f"Player {number}", number
        )
    configuration = await module.qs.get(10, 20)
    start, end = configuration.eruption_start, configuration.eruption_end
    sends = environment.channel.send.await_count
    thread_sends = sum(
        thread.send.await_count for thread in environment.threads.values()
    )
    await module.notifications.tick(start + 1, start - 1)
    await module.notifications.tick(end + 1, start + 1)
    assert environment.channel.send.await_count == sends
    assert (
        sum(thread.send.await_count for thread in environment.threads.values())
        == thread_sends
    )
    current = await module.qs.get(10, 20)
    assert current.start_notified and current.end_notified
    phases = await module.qs.phases(10, 20)
    assert all(phase.start_notified for phase in phases)
    assert phases[0].goal_notified
    assert not module.notifications.pending
    await module.qs.configure(
        10,
        20,
        30,
        "2026-11-01",
        "UTC",
        tuple(phase.starts_at for phase in phases),
        ping_settings=PingSettings(),
    )
    await module.notifications.tick(end + 31, end + 1)
    assert environment.channel.send.await_count == sends
    assert (
        sum(thread.send.await_count for thread in environment.threads.values())
        == thread_sends
    )
    await module.qs.configure(
        10,
        20,
        30,
        "2026-11-01",
        "UTC",
        tuple(phase.starts_at for phase in phases),
        ping_settings=settings,
    )
    panel = await setup_view(module, 20, 100, reset_mode=True)
    context = interaction(environment)
    panel.date, panel.eruption_start = "2026-11-02", end
    await setup_button(panel, "save").callback(context)
    confirmation = context.response.edit_message.await_args.kwargs["view"]
    environment.channel.purge.assert_not_awaited()
    with patch.object(confirmation, "finish", AsyncMock()):
        await confirmation.confirm.callback(context)
    current = await module.qs.get(10, 20)
    assert current.eruption_start == end
    assert current.ping_settings == settings
    assert not current.start_notified and not current.end_notified
    assert not await module.qs.reports(10, 20)
    panel.stop()


@pytest.mark.asyncio
async def test_setup_creates_exact_five_threads_and_persistent_views(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    assert isinstance(module, MessageModuleProtocol)
    assert environment.channel.create_thread.await_count == 5
    assert len(environment.thread_creation_messages) == 5
    assert all(
        notice.delete.await_count == 1
        for notice in environment.thread_creation_messages
    )
    assert all(
        notice.id not in environment.messages
        for notice in environment.thread_creation_messages
    )
    assert len(module.publisher.views) == 6
    assert all(view.is_persistent() for view in module.publisher.views.values())
    unrelated = await environment.channel.send(content="Another thread")
    unrelated.type = discord.MessageType.thread_created
    unrelated.author = SimpleNamespace(id=999)
    assert await module.publisher.refresh(20)
    assert unrelated.id in environment.messages
    configuration = await module.qs.get(10, 20)
    overview = environment.messages[configuration.message_id]
    embed = overview.sent_kwargs["embeds"][0]
    assert "0 / 40" in embed.description
    assert len(embed.fields) == 5
    assert [field.name for field in embed.fields] == [
        f"Phase {index}" for index in range(1, 6)
    ]
    assert all(
        field.value.startswith("👥 **Anmeldungen: 0**\n") for field in embed.fields
    )
    assert len(overview.sent_kwargs["view"].children) == 10
    assert all(
        len(environment.messages[phase.message_id].sent_kwargs["view"].children) == 2
        for phase in await module.qs.phases(10, 20)
    )


@pytest.mark.asyncio
async def test_restart_restores_views_without_duplicate_threads_or_messages(
    environment: SimpleNamespace,
) -> None:
    restored = QsModule(environment.guild, environment.client)
    assert await restored.sync(startup=True)
    assert await restored.ensure()
    assert environment.channel.create_thread.await_count == 5
    assert len(environment.messages) == 12
    assert len(restored.publisher.views) == 6


@pytest.mark.asyncio
async def test_archived_uncached_thread_is_reused(environment: SimpleNamespace) -> None:
    phase = (await environment.module.qs.phases(10, 20))[0]
    thread = environment.threads[phase.thread_id]
    thread.archived = True
    environment.guild.get_thread.side_effect = lambda thread_id: None
    assert await environment.module.ensure()
    thread.edit.assert_awaited_once_with(name="Phase 1 - 00:00 – 02:00", archived=False)
    assert environment.channel.create_thread.await_count == 5


@pytest.mark.asyncio
async def test_deleted_overview_restored_without_losing_data(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    await module.qs.toggle(10, 20, 1, 100)
    await module.qs.report(10, 20, 1, 100, game_account(100), "Player", 1)
    configuration = await module.qs.get(10, 20)
    del environment.messages[configuration.message_id]
    assert await module.resources.restore_deleted_messages({configuration.message_id})
    new_configuration = await module.qs.get(10, 20)
    assert new_configuration.message_id != configuration.message_id
    assert await module.qs.members(10, 20, 1) == (100,)
    assert len(await module.qs.reports(10, 20)) == 1


@pytest.mark.asyncio
async def test_deleted_phase_thread_restored_and_link_updated(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    phase = (await module.qs.phases(10, 20))[0]
    del environment.threads[phase.thread_id]
    del environment.messages[phase.message_id]
    assert await module.resources.restore_deleted_threads({phase.thread_id})
    replacement = (await module.qs.phases(10, 20))[0]
    assert replacement.thread_id != phase.thread_id
    assert replacement.message_id != phase.message_id
    configuration = await module.qs.get(10, 20)
    embed = environment.messages[configuration.message_id].edit.await_args.kwargs[
        "embeds"
    ][0]
    assert f"<#{replacement.thread_id}>" in embed.fields[0].value


@pytest.mark.asyncio
async def test_multi_phase_signup_updates_both_overviews(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    for index in (1, 5):
        await module.signups.toggle_phase(interaction(environment), 20, index)
    assert await module.qs.members(10, 20, 1) == (100,)
    assert await module.qs.members(10, 20, 5) == (100,)
    phase = (await module.qs.phases(10, 20))[0]
    embed = environment.messages[phase.members_message_id].edit.await_args.kwargs[
        "embeds"
    ][0]
    assert embed.description == (
        "### Anmeldungen (1)\n🎯 #1 · Account-100\n\n### Support (0)\nKeine"
    )
    await module.signups.toggle_phase(interaction(environment), 20, 1)
    assert await module.qs.members(10, 20, 1) == ()
    assert await module.qs.members(10, 20, 5) == (100,)


@pytest.mark.asyncio
async def test_phase_signup_can_select_linked_account(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    phase = (await module.qs.phases(10, 20))[0]
    configuration = await module.qs.get(10, 20)
    assert configuration is not None
    context = interaction(environment)
    await module.publisher.views[configuration.message_id].children[0].callback(context)
    view = context.response.send_message.await_args.kwargs["view"]
    assert isinstance(view, SignupConfirmation)
    assert view.selected_account == "account-0"
    assert not view.confirm.disabled
    assert {option.label for option in view.selection.options} == {
        "Account-100",
    }

    view.select_account("account-0")
    confirmed = interaction(environment)
    confirmed.message = SimpleNamespace(delete=AsyncMock())
    await view.confirm.callback(confirmed)
    assert await module.qs.member_signups(10, 20, phase.index) == (
        MemberSignup(100, "Account-100"),
    )
    updated = environment.messages[phase.members_message_id].edit.await_args.kwargs[
        "embeds"
    ][0]
    assert "Account-100" in updated.description
    assert "<@100>" not in updated.description

    no_accounts_left = interaction(environment)
    await (
        module.publisher.views[configuration.message_id]
        .children[0]
        .callback(no_accounts_left)
    )
    assert "bereits" in no_accounts_left.response.send_message.await_args.args[0]
    assert "view" not in no_accounts_left.response.send_message.await_args.kwargs

    unregister = interaction(environment)
    await (
        module.publisher.views[configuration.message_id]
        .children[5]
        .callback(unregister)
    )
    unregister_view = unregister.response.send_message.await_args.kwargs["view"]
    assert isinstance(unregister_view, SignupConfirmation)
    assert {option.label for option in unregister_view.selection.options} == {
        "Account-100",
    }
    confirmed = interaction(environment)
    confirmed.message = SimpleNamespace(delete=AsyncMock())
    await unregister_view.confirm.callback(confirmed)
    assert await module.qs.member_signups(10, 20, phase.index) == ()


@pytest.mark.asyncio
async def test_phase_signup_defaults_to_main_account_without_selection(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    phase = (await module.qs.phases(10, 20))[1]
    configuration = await module.qs.get(10, 20)
    assert configuration is not None
    context = interaction(environment)
    await module.publisher.views[configuration.message_id].children[1].callback(context)
    view = context.response.send_message.await_args.kwargs["view"]
    assert isinstance(view, SignupConfirmation)
    confirmed = interaction(environment)
    confirmed.message = SimpleNamespace(delete=AsyncMock())
    await view.confirm.callback(confirmed)
    assert await module.qs.member_signups(10, 20, phase.index) == (
        MemberSignup(100, "Account-100"),
    )
    unregister = interaction(environment)
    await (
        module.publisher.views[configuration.message_id]
        .children[6]
        .callback(unregister)
    )
    unregister_view = unregister.response.send_message.await_args.kwargs["view"]
    confirmed = interaction(environment)
    confirmed.message = SimpleNamespace(delete=AsyncMock())
    await unregister_view.confirm.callback(confirmed)
    assert await module.qs.member_signups(10, 20, phase.index) == ()


@pytest.mark.asyncio
async def test_phase_signup_rejects_an_account_unlinked_before_confirmation(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    phase = (await module.qs.phases(10, 20))[0]
    configuration = await module.qs.get(10, 20)
    assert configuration is not None
    context = interaction(environment)
    await module.publisher.views[configuration.message_id].children[0].callback(context)
    view = context.response.send_message.await_args.kwargs["view"]
    assert isinstance(view, SignupConfirmation)
    view.select_account("account-0")
    assert await module.game_accounts.remove(
        guild=environment.guild, member=100, account="Account-100"
    )
    confirmed = interaction(environment)
    confirmed.message = SimpleNamespace(delete=AsyncMock())
    await view.confirm.callback(confirmed)
    assert await module.qs.member_signups(10, 20, phase.index) == ()
    assert "nicht mehr" in confirmed.followup.send.await_args.args[0]


@pytest.mark.asyncio
async def test_member_without_role_cannot_join_or_report(
    environment: SimpleNamespace,
) -> None:
    context = interaction(environment, roles=False)
    await environment.module.signups.toggle_phase(context, 20, 1)
    context.followup.send.assert_awaited()
    await submit_base_report(
        environment.module, interaction(environment, roles=False), 1
    )
    assert await environment.module.qs.members(10, 20, 1) == ()
    assert await environment.module.qs.reports(10, 20) == ()


@pytest.mark.asyncio
async def test_api_lists_qs_events(
    environment: SimpleNamespace,
    bot_api: httpx.AsyncClient,
) -> None:
    response = await bot_api.get("/v1/qs/guilds/10/events")

    assert response.status_code == 200, response.text
    events = response.json()
    assert len(events) == 1
    assert events[0]["guild_id"] == 10
    assert events[0]["channel_id"] == 20
    assert [phase["index"] for phase in events[0]["phases"]] == [1, 2, 3, 4, 5]


@pytest.mark.asyncio
async def test_api_rejects_missing_bearer_token(
    environment: SimpleNamespace,
) -> None:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=api_app(environment)),
        base_url="http://test",
    ) as client:
        response = await client.get("/v1/qs/guilds/10/events")

    assert response.status_code == 401, response.text
    assert response.headers["www-authenticate"] == "Bearer"


@pytest.mark.asyncio
async def test_api_reports_base_for_linked_account(
    environment: SimpleNamespace,
    bot_api: httpx.AsyncClient,
) -> None:
    response = await bot_api.post(
        "/v1/qs/guilds/10/channels/20/base-reports",
        json={
            "phase_index": 1,
            "discord_user": 100,
            "game_account": "account-100",
        },
    )

    assert response.status_code == 201, response.text
    assert response.json() == {
        "guild_id": 10,
        "channel_id": 20,
        "phase_index": 1,
        "member_id": 100,
        "game_account": "account-100",
        "refreshed": True,
        "notified": True,
    }
    report = (await environment.module.qs.reports(10, 20))[0]
    assert report.member_id == 100
    assert report.game_account is None


@pytest.mark.asyncio
async def test_api_rejects_duplicate_account_report(
    environment: SimpleNamespace,
    bot_api: httpx.AsyncClient,
) -> None:
    request = {
        "phase_index": 1,
        "discord_user": 100,
        "game_account": "Account-100",
    }
    first = await bot_api.post(
        "/v1/qs/guilds/10/channels/20/base-reports",
        json=request,
    )
    duplicate = await bot_api.post(
        "/v1/qs/guilds/10/channels/20/base-reports",
        json={**request, "phase_index": 5},
    )

    assert first.status_code == 201, first.text
    assert duplicate.status_code == 409
    assert len(await environment.module.qs.reports(10, 20)) == 1


@pytest.mark.asyncio
async def test_api_rejects_unlinked_account(
    bot_api: httpx.AsyncClient,
) -> None:
    response = await bot_api.post(
        "/v1/qs/guilds/10/channels/20/base-reports",
        json={"phase_index": 1, "discord_user": 100, "game_account": "Unknown"},
    )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_api_rejects_account_owned_by_another_discord_user(
    bot_api: httpx.AsyncClient,
) -> None:
    response = await bot_api.post(
        "/v1/qs/guilds/10/channels/20/base-reports",
        json={
            "phase_index": 1,
            "discord_user": 100,
            "game_account": "Account-101",
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"] == "The account is not linked to this member."


@pytest.mark.asyncio
async def test_api_reports_blank_account_using_discord_display_name(
    environment: SimpleNamespace,
    bot_api: httpx.AsyncClient,
) -> None:
    member = SimpleNamespace(id=5000, display_name="Sposers🍻")
    environment.guild.get_member.side_effect = lambda member_id: (
        member if member_id == member.id else None
    )

    response = await bot_api.post(
        "/v1/qs/guilds/10/channels/20/base-reports",
        json={"phase_index": 1, "discord_user": 5000, "game_account": "   "},
    )

    assert response.status_code == 201, response.text
    report = (await environment.module.qs.reports(10, 20))[0]
    assert report.member_id == 5000
    assert report.game_account is None
    assert report.display_name == "Sposers🍻"


@pytest.mark.asyncio
async def test_api_requires_discord_user_and_account_fields(
    bot_api: httpx.AsyncClient,
) -> None:
    missing_user = await bot_api.post(
        "/v1/qs/guilds/10/channels/20/base-reports",
        json={"phase_index": 1, "game_account": ""},
    )
    missing_account = await bot_api.post(
        "/v1/qs/guilds/10/channels/20/base-reports",
        json={"phase_index": 1, "discord_user": 100},
    )

    assert missing_user.status_code == 422
    assert missing_account.status_code == 422


@pytest.mark.asyncio
async def test_base_report_requires_phase_to_have_started(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    phase = (await module.qs.phases(10, 20))[0]
    context = interaction(environment)
    with patch(
        "hmwz.modules.hs.qs.phases.bases.service.time.time",
        return_value=phase.starts_at - 1,
    ):
        await submit_base_report(module, context, phase.index)
    assert "noch nicht begonnen" in context.followup.send.await_args.args[0]
    assert await module.qs.reports(10, 20) == ()

    with patch(
        "hmwz.modules.hs.qs.phases.bases.service.time.time",
        return_value=phase.starts_at,
    ):
        await submit_base_report(module, interaction(environment), phase.index)
    assert len(await module.qs.reports(10, 20)) == 1


@pytest.mark.asyncio
async def test_reporting_once_across_phases_updates_every_counter(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    await submit_base_report(module, interaction(environment), 1)
    repeated = interaction(environment)
    await submit_base_report(module, repeated, 5)
    assert "bereits" in repeated.followup.send.await_args.args[0]
    assert len(await module.qs.reports(10, 20)) == 1
    for phase in await module.qs.phases(10, 20):
        message = environment.messages[phase.message_id]
        kwargs = (
            message.edit.await_args.kwargs
            if message.edit.await_args
            else message.sent_kwargs
        )
        embed = kwargs["embeds"][0]
        assert f"{1 if phase.index == 1 else 0} / 8" in embed.description


@pytest.mark.asyncio
async def test_invalid_phase_is_rejected_without_data(
    environment: SimpleNamespace,
) -> None:
    for number in (0, 41):
        context = interaction(environment)
        await submit_base_report(environment.module, context, number)
        context.followup.send.assert_awaited()
    assert await environment.module.qs.reports(10, 20) == ()


@pytest.mark.asyncio
async def test_role_rechecked_when_modal_is_submitted(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    phase = (await module.qs.phases(10, 20))[0]
    view = module.publisher.views[phase.message_id]
    context = interaction(environment)
    await view.children[0].callback(context)
    confirmation = context.response.send_message.await_args.kwargs["view"]
    assert isinstance(confirmation, BaseReportConfirmation)
    confirmation.select_account("account-0")
    denied = interaction(environment, roles=False)
    denied.message = SimpleNamespace(delete=AsyncMock())
    await confirmation.confirm.callback(denied)
    confirmation.message.delete.assert_awaited_once_with()
    denied.message.delete.assert_not_awaited()
    assert await module.qs.reports(10, 20) == ()


@pytest.mark.asyncio
async def test_report_requires_a_linked_account(
    environment: SimpleNamespace,
) -> None:
    phase = (await environment.module.qs.phases(10, 20))[0]
    context = interaction(environment, member_id=5000)
    await (
        environment.module.publisher.views[phase.message_id]
        .children[0]
        .callback(context)
    )
    assert "keinen Account mehr" in context.response.send_message.await_args.args[0]
    assert "view" not in context.response.send_message.await_args.kwargs
    assert await environment.module.qs.reports(10, 20) == ()


@pytest.mark.asyncio
async def test_moderator_cannot_report_without_linked_accounts(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    moderator = interaction(environment)
    moderator.user.roles = [environment.moderator]
    moderator.client = SimpleNamespace(
        module_manager=SimpleNamespace(get_module=AsyncMock(return_value=module))
    )
    target = interaction(environment, member_id=5000).user
    group = QsGroup()
    await group.get_command("report").callback(moderator, target, 1)
    assert "keinen Account mehr" in moderator.response.send_message.await_args.args[0]
    assert "view" not in moderator.response.send_message.await_args.kwargs
    assert await module.qs.reports(10, 20) == ()


@pytest.mark.asyncio
async def test_withdrawal_with_multiple_identities_keeps_selection(
    environment: SimpleNamespace,
) -> None:
    view = BaseReportConfirmation(
        environment.module,
        20,
        1,
        5000,
        choices=(
            AccountChoice("report-0", None, "Player 5000", report_key="member:5000"),
            AccountChoice("report-1", "Alt", "Alt", report_key="account:Alt"),
        ),
        prompt="Choose report",
        withdraw_member_id=5000,
    )
    assert view.selection in view.children
    assert not view.confirm.disabled
    assert view.selected_account == "report-0"
    assert view.selection.options[0].default
    view.stop()


@pytest.mark.asyncio
async def test_report_view_paginates_more_than_twenty_five_aliases(
    environment: SimpleNamespace,
) -> None:
    for number in range(26):
        assert await environment.module.game_accounts.add(
            guild=environment.guild, member=100, account=f"Extra-{number:02}"
        )
    phase = (await environment.module.qs.phases(10, 20))[0]
    context = interaction(environment)
    await (
        environment.module.publisher.views[phase.message_id]
        .children[0]
        .callback(context)
    )
    view = context.response.send_message.await_args.kwargs["view"]
    assert isinstance(view, BaseReportConfirmation)
    assert len(view.selection.options) == 25
    assert view.previous_button is not None and view.previous_button.disabled
    assert view.next_button is not None and not view.next_button.disabled
    await view.next_button.callback(context)
    assert view.page == 1
    assert len(view.selection.options) == 2
    assert view.previous_button is not None and not view.previous_button.disabled
    assert view.next_button is not None and view.next_button.disabled


def test_report_command_offers_phase_choices() -> None:
    command = QsGroup().get_command("report")
    assert isinstance(command, discord.app_commands.Command)
    phase_parameter = next(
        parameter for parameter in command.parameters if parameter.name == "phase"
    )

    assert [(choice.name, choice.value) for choice in phase_parameter.choices] == [
        ("Phase 1", 1),
        ("Phase 2", 2),
        ("Phase 3", 3),
        ("Phase 4", 4),
        ("Phase 5", 5),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize("moderated", [False, True])
async def test_main_account_is_default_even_with_linked_accounts(
    environment: SimpleNamespace, moderated: bool
) -> None:
    module = environment.module
    phase = (await module.qs.phases(10, 20))[0]
    context = interaction(environment)
    if moderated:
        context.user.roles = [environment.moderator]
        context.client = SimpleNamespace(
            module_manager=SimpleNamespace(get_module=AsyncMock(return_value=module))
        )
        target = interaction(environment, member_id=101).user
        group = QsGroup()
        await group.get_command("report").callback(context, target, phase.index)
    else:
        target = context.user
        await module.publisher.views[phase.message_id].children[0].callback(context)
    view = context.response.send_message.await_args.kwargs["view"]
    assert view.selection in view.children
    assert not view.confirm.disabled
    assert view.selected_account == "account-0"
    assert view.selection.options[0].label == f"Account-{target.id}"
    assert view.selection.options[0].default
    assert len(view.selection.options) == 1

    confirmed = interaction(environment)
    if moderated:
        confirmed.user.roles = [environment.moderator]
    with patch(
        "hmwz.modules.hs.qs.phases.bases.service.time.time",
        return_value=phase.starts_at,
    ):
        await view.confirm.callback(confirmed)
    report = (await module.qs.reports(10, 20))[0]
    assert report.member_id == target.id
    assert report.game_account is None
    assert report.display_name == f"Account-{target.id}"


@pytest.mark.asyncio
async def test_selecting_alt_updates_default_option_and_saves_alt(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    phase = (await module.qs.phases(10, 20))[0]
    context = interaction(environment)
    await module.publisher.views[phase.message_id].children[0].callback(context)
    view = context.response.send_message.await_args.kwargs["view"]
    await module.game_accounts.add(
        guild=environment.guild, member=100, account="Alt-100"
    )
    view = BaseReportConfirmation(
        module,
        20,
        phase.index,
        100,
        choices=reporting_choices(
            await module.access.game_accounts_for(100),
            main_account="Account-100",
            member_id=100,
            reports=(),
        ),
        prompt="Select",
    )
    view.select_account("account-1")
    assert not view.selection.options[0].default
    assert view.selection.options[1].default
    confirmed = interaction(environment)
    confirmed.message = SimpleNamespace(delete=AsyncMock())
    with patch(
        "hmwz.modules.hs.qs.phases.bases.service.time.time",
        return_value=phase.starts_at,
    ):
        await view.confirm.callback(confirmed)
    report = (await module.qs.reports(10, 20))[0]
    assert report.game_account == "Alt-100"


@pytest.mark.asyncio
async def test_main_member_and_main_account_reports_are_alias_duplicates(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    await module.game_accounts.database.execute(
        "UPDATE game_accounts SET is_main=1 "
        "WHERE guild=? AND member=? AND account_name=?",
        (10, 100, "Account-100"),
    )

    await module.qs.report(10, 20, 1, 100, None, "Player", 1)
    with pytest.raises(DuplicateBaseReport):
        await module.qs.report(10, 20, 1, 100, "Account-100", "Account-100", 2)


@pytest.mark.asyncio
async def test_external_report_is_alias_duplicate_after_account_mapping(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    assert await module.game_accounts.add(
        guild=environment.guild,
        member=100,
        account="Unknown",
    )
    await module.qs.report(
        10,
        20,
        1,
        0,
        None,
        "Unknown",
        1,
        "external:unknown",
    )

    with pytest.raises(DuplicateBaseReport):
        await module.qs.report(10, 20, 1, 100, "Unknown", "Unknown", 2)


@pytest.mark.asyncio
async def test_main_account_and_alt_can_be_reported_and_withdrawn_separately(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    assert await module.game_accounts.add(
        guild=environment.guild, member=100, account="Alt-100"
    )
    phase = (await module.qs.phases(10, 20))[0]
    for selection in ("account-0", "account-1"):
        context = interaction(environment)
        await module.publisher.views[phase.message_id].children[0].callback(context)
        view = context.response.send_message.await_args.kwargs["view"]
        view.select_account(selection)
        with patch(
            "hmwz.modules.hs.qs.phases.bases.service.time.time",
            return_value=phase.starts_at,
        ):
            await view.confirm.callback(interaction(environment))
    assert {report.game_account for report in await module.qs.reports(10, 20)} == {
        None,
        "Alt-100",
    }

    withdrawal = interaction(environment)
    await module.publisher.views[phase.message_id].children[1].callback(withdrawal)
    view = withdrawal.response.send_message.await_args.kwargs["view"]
    assert view.selection in view.children
    assert not view.confirm.disabled
    main_choice = next(choice for choice in view.choices if choice.game_account is None)
    assert view.selected_account == main_choice.key
    alt_choice = next(choice for choice in view.choices if choice.game_account)
    view.select_account(alt_choice.key)
    await view.confirm.callback(interaction(environment))
    remaining = await module.qs.reports(10, 20)
    assert len(remaining) == 1
    assert remaining[0].game_account is None


@pytest.mark.asyncio
@pytest.mark.parametrize("moderated", [False, True])
@pytest.mark.parametrize("withdraw_main", [False, True])
async def test_withdraw_defaults_to_main_when_alt_was_reported_first(
    environment: SimpleNamespace, moderated: bool, withdraw_main: bool
) -> None:
    module = environment.module
    target_id = 101 if moderated else 100
    assert await module.game_accounts.add(
        guild=environment.guild, member=target_id, account=f"Alt-{target_id}"
    )
    await module.qs.report(
        10, 20, 1, target_id, f"Alt-{target_id}", f"Alt-{target_id}", 1
    )
    await module.qs.report(10, 20, 1, target_id, None, "Player", 2)
    context = interaction(environment)
    phase = (await module.qs.phases(10, 20))[0]
    if moderated:
        context.user.roles = [environment.moderator]
        context.client = SimpleNamespace(
            module_manager=SimpleNamespace(get_module=AsyncMock(return_value=module))
        )
        target = interaction(environment, member_id=target_id).user
        group = QsGroup()
        await group.get_command("withdraw").callback(context, target)
    else:
        await module.publisher.views[phase.message_id].children[1].callback(context)
    view = context.response.send_message.await_args.kwargs["view"]
    assert view.selection in view.children
    main = next(choice for choice in view.choices if choice.game_account is None)
    assert view.selected_account == main.key
    assert not view.confirm.disabled
    assert next(
        option for option in view.selection.options if option.value == main.key
    ).default
    assert main.label in context.response.send_message.await_args.args[0]
    if not withdraw_main:
        alt = next(choice for choice in view.choices if choice.game_account is not None)
        view.select_account(alt.key)
        assert next(
            option for option in view.selection.options if option.value == alt.key
        ).default
    confirmed = interaction(environment)
    if moderated:
        confirmed.user.roles = [environment.moderator]
    await view.confirm.callback(confirmed)
    reports = await module.qs.reports(10, 20)
    assert len(reports) == 1
    assert reports[0].game_account == (f"Alt-{target_id}" if withdraw_main else None)


@pytest.mark.asyncio
async def test_withdrawal_without_main_report_uses_available_account(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    assert await module.game_accounts.add(
        guild=environment.guild, member=100, account="Alt-100"
    )
    await module.qs.report(10, 20, 1, 100, "Alt-100", "Alt-100", 1)
    phase = (await module.qs.phases(10, 20))[0]
    context = interaction(environment)
    await module.publisher.views[phase.message_id].children[1].callback(context)
    view = context.response.send_message.await_args.kwargs["view"]
    assert view.selected_account == view.choices[0].key
    assert not view.confirm.disabled
    assert view.selection in view.children
    view.stop()


@pytest.mark.asyncio
async def test_withdrawal_shows_preselected_main_on_later_page(
    environment: SimpleNamespace,
) -> None:
    choices = tuple(
        AccountChoice(f"report-{index}", f"Alt-{index}", f"Alt-{index}")
        for index in range(25)
    ) + (AccountChoice("main", None, "Main"),)
    view = BaseReportConfirmation(
        environment.module,
        20,
        1,
        100,
        choices=choices,
        prompt="Withdraw",
        withdraw_member_id=100,
    )
    assert view.page == 1
    assert view.selected_account == "main"
    assert view.selection.options[0].default
    view.stop()


@pytest.mark.asyncio
async def test_member_can_report_once_for_each_linked_account(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    assert await module.game_accounts.add(
        guild=environment.guild, member=100, account="Alt-100"
    )
    phase = (await module.qs.phases(10, 20))[0]
    context = interaction(environment)
    await module.publisher.views[phase.message_id].children[0].callback(context)
    view = context.response.send_message.await_args.kwargs["view"]
    view.select_account("account-1")
    confirmed = interaction(environment)
    confirmed.message = SimpleNamespace(delete=AsyncMock())
    with patch(
        "hmwz.modules.hs.qs.phases.bases.service.time.time",
        return_value=phase.starts_at,
    ):
        await view.confirm.callback(confirmed)
    await submit_base_report(module, interaction(environment), 2)
    assert {report.game_account for report in await module.qs.reports(10, 20)} == {
        "Alt-100",
        None,
    }

    report_context = interaction(environment)
    await module.publisher.views[phase.message_id].children[0].callback(report_context)
    assert (
        "keinen Account mehr" in report_context.response.send_message.await_args.args[0]
    )
    assert "view" not in report_context.response.send_message.await_args.kwargs

    withdrawal_context = interaction(environment)
    await (
        module.publisher.views[phase.message_id]
        .children[1]
        .callback(withdrawal_context)
    )
    withdrawal_view = withdrawal_context.response.send_message.await_args.kwargs["view"]
    assert isinstance(withdrawal_view, BaseReportConfirmation)
    assert {choice.game_account for choice in withdrawal_view.choices} == {"Alt-100"}

    repeated = interaction(environment)
    with patch(
        "hmwz.modules.hs.qs.phases.bases.service.time.time",
        return_value=phase.starts_at,
    ):
        await module.bases.report_base(
            repeated, 20, phase.index, game_account="Alt-100"
        )
    assert "bereits" in repeated.followup.send.await_args.args[0]
    assert len(await module.qs.reports(10, 20)) == 2


@pytest.mark.asyncio
async def test_role_loss_removes_signups_but_keeps_base_history(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    await module.qs.toggle(10, 20, 1, 100)
    await module.qs.report(10, 20, 1, 100, game_account(100), "Player", 0)
    before = interaction(environment).user
    after = interaction(environment, roles=False).user
    assert await module.on_member_update(before, after)
    assert await module.qs.members(10, 20, 1) == ()
    assert len(await module.qs.reports(10, 20)) == 1


@pytest.mark.asyncio
async def test_ping_explicitly_allows_only_configured_role(
    environment: SimpleNamespace,
) -> None:
    assert await environment.module.pings.ping(20)
    mentions = environment.channel.send.await_args.kwargs["allowed_mentions"]
    assert mentions.roles == [environment.role]
    assert not mentions.users
    assert not mentions.everyone
    configuration = await environment.module.qs.get(10, 20)
    assert (
        environment.messages[configuration.message_id]
        .sent_kwargs["allowed_mentions"]
        .to_dict()["parse"]
        == []
    )


@pytest.mark.asyncio
async def test_ping_does_not_claim_notification_without_permission(
    environment: SimpleNamespace,
) -> None:
    environment.role.mentionable = False
    environment.guild.me = Mock(spec=discord.Member)
    environment.channel.permissions_for.return_value = discord.Permissions.none()
    initial_sends = environment.channel.send.await_count
    assert not await environment.module.pings.ping(20)
    assert environment.channel.send.await_count == initial_sends


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["signup", "report"])
async def test_database_failure_is_explicitly_reported(
    environment: SimpleNamespace, action: str
) -> None:
    module = environment.module
    context = interaction(environment)
    if action == "signup":
        with patch.object(
            module.qs,
            "toggle",
            AsyncMock(side_effect=aiosqlite.OperationalError("locked")),
        ):
            await module.signups.toggle_phase(context, 20, 1)
    else:
        with patch.object(
            module.qs,
            "report",
            AsyncMock(side_effect=aiosqlite.OperationalError("locked")),
        ):
            await submit_base_report(module, context, 1)
    assert "nicht gespeichert" in context.followup.send.await_args.args[0]
    assert await module.qs.members(10, 20, 1) == ()
    assert await module.qs.reports(10, 20) == ()


@pytest.mark.asyncio
async def test_discord_failure_is_visible_and_retry_reuses_thread(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    phase = (await module.qs.phases(10, 20))[0]
    environment.messages[phase.members_message_id].edit.side_effect = discord.Forbidden(
        Mock(status=403, reason="Forbidden"), "denied"
    )
    context = interaction(environment)
    await module.signups.toggle_phase(context, 20, 1)
    assert await module.qs.members(10, 20, 1) == (100,)
    assert "nicht vollständig" in context.followup.send.await_args.args[0]
    environment.messages[phase.members_message_id].edit.side_effect = None
    assert await module.ensure()
    assert environment.channel.create_thread.await_count == 5


@pytest.mark.asyncio
async def test_setup_uses_phase_picker_and_manual_hour_minute_input(
    environment: SimpleNamespace,
) -> None:
    panel = await setup_view(environment.module, 20, 100)
    await setup_button(panel, "phases").callback(interaction(environment))
    assert any(isinstance(item, PhaseTimeButton) for item in panel.children)
    assert (
        len(
            next(
                item for item in panel.children if isinstance(item, PhaseSelect)
            ).options
        )
        == 5
    )
    assert isinstance(QsRoleSelection(panel), QsRoleSelection)
    assert await panel.interaction_check(interaction(environment))
    assert not await panel.interaction_check(interaction(environment, member_id=101))
    assert not await panel.interaction_check(interaction(environment, roles=False))
    panel.stop()


def test_destroyed_base_listing_obeys_discord_limits_and_lists_all_40() -> None:
    guild = Mock(spec=discord.Guild, preferred_locale=discord.Locale.german)
    guild.get_member.return_value = None
    reports = tuple(
        BaseReport(999999999999999999 + index, (index % 5) + 1, f"Player {index}", 0)
        for index in range(1, 41)
    )
    embeds = bases_embeds(guild, reports)
    assert sum(len(embed) for embed in embeds) <= 6000
    assert all(len(embed.description) <= 4096 for embed in embeds)
    listing = "\n".join(embed.description for embed in embeds)
    assert all(f"Player {index}" in listing for index in range(1, 41))
    numbered_lines = [
        line for line in listing.splitlines() if not line.startswith("**Phase ")
    ]
    assert [line.split(". ", 1)[0] for line in numbered_lines] == [
        str(index) for index in range(1, 41)
    ]
    assert (
        len(
            member_list(
                guild, tuple(999999999999999999 + index for index in range(200))
            )
        )
        < 1024
    )
    guild.get_member.side_effect = lambda member_id: SimpleNamespace(
        display_name=f"Player {member_id}"
    )
    assert member_list(
        guild,
        (
            MemberSignup(100, "Account-100"),
            MemberSignup(101, None),
            MemberSignup(102, "Account-102"),
        ),
    ) == ("🎯 #1 · Account-100\n🎯 #2 · Account unbekannt\n🎯 #3 · Account-102")
    with patch(
        "hmwz.modules.hs.qs.phases.embeds.emojis.get",
        side_effect=lambda name, _: (
            "<:qs_station:123>"
            if name == "qs-station"
            else "<:qs_station_destroyed:456>"
        ),
    ):
        destroyed = member_list(
            guild,
            (
                MemberSignup(100, "Account-100", True),
                MemberSignup(101, "Account-101"),
            ),
        )
    assert destroyed == (
        "<:qs_station_destroyed:456> #1 · Account-100\n"
        "<:qs_station:123> #2 · Account-101"
    )
    participants = participants_embed(
        guild,
        Phase(1, 0, None, None),
        tuple(MemberSignup(index, None) for index in range(100, 109)),
    )
    assert participants.title == "Phase 1"
    assert not participants.fields
    assert "### Anmeldungen (9)" in participants.description
    assert "### Support (0)" in participants.description
    assert "➖ #9 · Account unbekannt" in participants.description
    phase_one_report = participants_embed(
        guild,
        Phase(1, 0, None, None),
        (MemberSignup(100, "Account-100"),),
        reports=(
            BaseReport(
                member_id=100,
                phase_index=1,
                display_name="Account-100",
                created_at=1,
                game_account="Account-100",
                report_key="account:Account-100",
            ),
            BaseReport(
                member_id=101,
                phase_index=1,
                display_name="Support Without Signup",
                created_at=2,
                report_key="member:101",
            ),
        ),
    )
    assert "### Support (0)" in phase_one_report.description


@pytest.mark.asyncio
async def test_support_only_contains_signed_up_players_from_previous_phases(
    environment: SimpleNamespace,
) -> None:
    guild = environment.guild
    members = (MemberSignup(100, "Account-100"),)
    reports = (
        BaseReport(
            member_id=100,
            phase_index=1,
            display_name="Signed Account",
            created_at=1,
            game_account="Account-100",
            report_key="account:Account-100",
        ),
        BaseReport(
            member_id=101,
            phase_index=1,
            display_name="Unsigned Account",
            created_at=2,
            game_account="Account-101",
            report_key="account:Account-101",
        ),
    )
    phase_two = participants_embed(
        guild,
        Phase(2, 7200, None, None),
        members,
        reports=reports,
    )
    assert "### Support" in phase_two.description
    assert "Account-100" in phase_two.description
    assert "Account-101" not in phase_two.description


def test_participants_embed_separates_support_and_limits_total_visible_entries() -> (
    None
):
    guild = Mock(spec=discord.Guild, preferred_locale=discord.Locale.german)
    guild.get_member.side_effect = lambda member_id: SimpleNamespace(
        display_name=f"Player-{member_id}"
    )
    members = tuple(
        MemberSignup(index, f"Regular-{index}") for index in range(1, 34)
    ) + tuple(MemberSignup(index, f"Support-{index}") for index in range(100, 110))
    reports = tuple(
        BaseReport(
            member_id=index,
            phase_index=1,
            display_name=f"Support-{index}",
            created_at=index,
            game_account=f"Support-{index}",
            report_key=f"account:Support-{index}",
        )
        for index in range(100, 110)
    )

    embed = participants_embed(guild, Phase(2, 0, None, None), members, reports=reports)

    assert embed.title == "Phase 2"
    assert "### Anmeldungen (33)" in embed.description
    assert "### Support (10)" in embed.description
    assert "… und 1 weitere" in embed.description
    assert "… und 10 weitere" in embed.description
    assert "🎯 #1 · Regular-1" in embed.description
    assert "Support-100" not in embed.description


def test_participant_names_are_truncated_without_counting_layout() -> None:
    guild = Mock(spec=discord.Guild, preferred_locale=discord.Locale.german)
    account = "A" * 40

    assert member_list(guild, (MemberSignup(1, account),)).endswith("A" * 29 + "…")

    embed = participants_embed(
        guild,
        Phase(2, 0, None, None),
        (MemberSignup(1, account),),
        reports=(
            BaseReport(
                member_id=1,
                phase_index=1,
                display_name=account,
                created_at=1,
                game_account=account,
                report_key=f"account:{account}",
            ),
        ),
    )
    assert f"- {'A' * 29}…" in embed.description
    assert account not in embed.description


def test_participant_render_limits_can_be_disabled() -> None:
    guild = Mock(spec=discord.Guild, preferred_locale=discord.Locale.german)
    account = "A" * 40
    members = tuple(MemberSignup(index, f"Regular-{index}") for index in range(1, 34))
    members += (MemberSignup(100, account),)
    reports = (
        BaseReport(
            member_id=100,
            phase_index=1,
            display_name=account,
            created_at=1,
            game_account=account,
            report_key=f"account:{account}",
        ),
    )

    with (
        patch(
            "hmwz.modules.hs.qs.phases.embeds.MAX_VISIBLE_PARTICIPANTS",
            None,
        ),
        patch(
            "hmwz.modules.hs.qs.phases.embeds.MAX_VISIBLE_NAME_LENGTH",
            None,
        ),
    ):
        embed = participants_embed(
            guild, Phase(2, 0, None, None), members, reports=reports
        )

    assert "Regular-33" in embed.description
    assert f"- {account}" in embed.description
    assert "… und" not in embed.description


@pytest.mark.parametrize(
    ("locale", "end_label", "instructions", "progress", "bases_label", "empty"),
    [
        (
            discord.Locale.german,
            "Ende",
            "- Basis zerstört? „Basis als zerstört melden“ klicken, einen Ingame-Account auswählen und bestätigen.\n"
            "- Pro Ingame-Account eine Meldung pro Eruption.",
            "Basen in dieser Phase zerstört",
            "In dieser Phase gemeldete Basen",
            "Keine",
        ),
        (
            discord.Locale.american_english,
            "End",
            "- Destroyed a base? Click “Report a destroyed base”, choose an in-game account, then confirm.\n"
            "- One report per in-game account per eruption.",
            "Bases destroyed in this phase",
            "Bases reported in this phase",
            "None",
        ),
    ],
)
def test_phase_overview_shows_separate_times_and_brief_report_instructions(
    locale: discord.Locale,
    end_label: str,
    instructions: str,
    progress: str,
    bases_label: str,
    empty: str,
) -> None:
    guild = Mock(spec=discord.Guild, preferred_locale=locale)
    phase = Phase(1, 1793491200, None, None, duration_hours=3)
    embed = phase_embed(guild, phase, ())
    assert embed.title == "Phase 1"
    assert embed.description == (
        f"Start <t:{phase.starts_at}:F>\n{end_label} <t:{phase.ends_at}:F>"
        f"\n\n{instructions}\n\n{progress}: **0 / 8**"
    )
    assert embed.fields[0].name == bases_label
    assert embed.fields[0].value == empty
    assert not embed.fields[0].inline
    assert len(embed) <= 6000


def test_destroyed_base_listing_groups_by_phase_and_keeps_fifo_numbering() -> None:
    guild = Mock(spec=discord.Guild, preferred_locale=discord.Locale.german)
    guild.get_member.return_value = None
    reports = (
        BaseReport(103, 3, "Third", 15, game_account="Third"),
        BaseReport(102, 1, "Second", 20, game_account="Second"),
        BaseReport(101, 1, "First", 10, game_account="First"),
        BaseReport(104, 3, "Fourth", 12, game_account="Fourth"),
    )

    embed = bases_embeds(guild, reports)[0]

    assert embed.title == "Qs · Zerstörte Basen (4 / 40)"
    assert embed.description == (
        "**Phase 1**\n1. First\n2. Second\n**Phase 3**\n3. Fourth\n4. Third"
    )


def test_numbered_lists_preserve_phase_filtering_and_embed_limits() -> None:
    guild = Mock(spec=discord.Guild, preferred_locale=discord.Locale.german)
    guild.get_member.side_effect = lambda member_id: SimpleNamespace(
        display_name=f"Player {member_id}"
    )
    assert member_list(guild, tuple(range(100, 110))) == "\n".join(
        f"{'🎯' if index <= 8 else '➖'} #{index} · Account unbekannt"
        for index in range(1, 11)
    )
    assert (
        len(member_list(guild, tuple(10**20 - 1 - index for index in range(200))))
        <= 1024
    )
    guild.get_member.side_effect = None
    guild.get_member.return_value = None
    reports = (
        BaseReport(100, 2, "Other", 0),
        BaseReport(101, 1, "First", 1),
        BaseReport(102, 1, "Second", 2),
    )
    embed = phase_embed(guild, Phase(1, 0, None, None), reports)
    assert embed.fields[0].value == "1. First\n2. Second"
    worst_case = tuple(BaseReport(index, 1, "*" * 32, index) for index in range(60))
    pages = bases_embeds(guild, worst_case)
    assert len(pages) > 1
    assert all(page.description.startswith("**Phase 1**") for page in pages)
    lines = [
        line
        for page in pages
        for line in page.description.splitlines()
        if not line.startswith("**Phase ")
    ]
    assert [line.split(". ", 1)[0] for line in lines] == [
        str(index) for index in range(1, 61)
    ]
    assert all(len(page.description) <= 3000 for page in pages)
    assert sum(len(page) for page in pages) <= 6000


@pytest.mark.asyncio
async def test_setup_draft_editing_and_save_end_to_end(
    environment: SimpleNamespace,
) -> None:
    panel = await setup_view(environment.module, 20, 100)
    context = interaction(environment)
    await setup_button(panel, "phases").callback(context)
    phase_select = next(
        item for item in panel.children if isinstance(item, PhaseSelect)
    )
    with patch.object(
        discord.ui.Select, "values", new_callable=PropertyMock, return_value=["5"]
    ):
        await phase_select.callback(context)
    start_time = next(
        item for item in panel.children if isinstance(item, PhaseTimeButton)
    )
    await start_time.callback(context)
    time_modal = context.response.send_modal.await_args.args[0]
    assert isinstance(time_modal, PhaseTimeModal)
    assert len(time_modal.children) == 1
    assert time_modal.time_input.default == "22:00"
    with patch.object(
        discord.ui.TextInput,
        "value",
        new_callable=PropertyMock,
        return_value="22:15",
    ):
        await time_modal.on_submit(context)
    duration_select = next(
        item for item in panel.children if isinstance(item, DurationSelect)
    )
    with patch.object(
        discord.ui.Select, "values", new_callable=PropertyMock, return_value=["1"]
    ):
        await duration_select.callback(context)
    await setup_button(panel, "back").callback(context)
    picker = QsRoleSelection(panel)
    await picker.select_entities(context, [31])
    modal = DateModal(panel)
    with patch.object(
        discord.ui.TextInput,
        "value",
        new_callable=PropertyMock,
        side_effect=["2026-11-02", "00:00"],
    ):
        await modal.on_submit(context)
    configuration = await environment.module.qs.get(10, 20)
    assert configuration.role_id == 30
    assert configuration.date == "2026-11-01"
    with patch.object(panel, "finish", AsyncMock()) as finish:
        save = next(
            item
            for item in panel.children
            if isinstance(item, SetupButton) and item.action == "save"
        )
        await save.callback(context)
        finish.assert_awaited_once()
    configuration = await environment.module.qs.get(10, 20)
    assert configuration.role_id == 31
    assert configuration.date == "2026-11-02"
    phases = await environment.module.qs.phases(10, 20)
    assert phases[-1].starts_at == int(
        datetime(2026, 11, 2, 22, 15, tzinfo=UTC).timestamp()
    )
    assert phases[-1].duration_hours == 1
    assert len(environment.messages) == 12
    panel.stop()


@pytest.mark.asyncio
async def test_qs_setup_command_opens_owner_bound_shared_panel(
    environment: SimpleNamespace,
) -> None:
    context = interaction(environment)
    context.client = SimpleNamespace(
        module_manager=SimpleNamespace(
            get_module=AsyncMock(return_value=environment.module)
        )
    )
    group = QsGroup()
    await group.get_command("setup").callback(context)
    view = context.response.send_message.await_args.kwargs["view"]
    assert view.owner_id == 100
    assert view.message is context.original_response.return_value
    assert context.response.send_message.await_args.kwargs["ephemeral"]
    view.stop()


@pytest.mark.asyncio
async def test_successful_and_invalid_base_form_submission(
    environment: SimpleNamespace,
) -> None:
    confirmation = BaseReportConfirmation(
        environment.module,
        20,
        5,
        100,
        choices=(AccountChoice("account-0", game_account(100), game_account(100)),),
        prompt="Confirm report",
    )
    confirmation.select_account("account-0")
    invalid = interaction(environment)
    invalid.user.id = 101
    await confirmation.confirm.callback(invalid)
    invalid.response.send_message.assert_awaited()
    assert await environment.module.qs.reports(10, 20) == ()
    context = interaction(environment)
    context.message = SimpleNamespace(delete=AsyncMock())
    assert confirmation.selection in confirmation.children
    await confirmation.confirm.callback(context)
    reports = await environment.module.qs.reports(10, 20)
    assert len(reports) == 1
    assert reports[0].display_name == game_account(100)
    assert reports[0].game_account is None
    assert reports[0].phase_index == 5


@pytest.mark.asyncio
async def test_channel_deletion_removes_only_qs_state_and_stops_views(
    environment: SimpleNamespace,
) -> None:
    views = tuple(environment.module.publisher.views.values())
    assert await environment.module.on_guild_channel_delete(environment.channel)
    assert await environment.module.qs.get(10, 20) is None
    assert not environment.module.publisher.views
    assert all(view.is_finished() for view in views)
    assert await environment.module.qs.database.fetch_one(
        "SELECT 1 FROM Servers WHERE Guild=10"
    )


def test_qs_commands_registered_without_queue_dependency() -> None:
    client = Client.__new__(Client)
    client.CommandTree = discord.app_commands.CommandTree(
        discord.Client(intents=discord.Intents.none())
    )
    client.registered_commands = 0
    asyncio.run(Client.register_commands(client))
    assert "qs" in {command.name for command in client.CommandTree.get_commands()}
    assert "queue" not in {
        command.name for command in client.CommandTree.get_commands()
    }
    assert {command.name for command in QsGroup().commands} == {
        "setup",
        "remove",
        "reset",
        "report",
        "withdraw",
    }


def test_catalogs_cover_all_new_qs_keys_in_both_languages() -> None:
    german = {
        key
        for key in RuntimeLocalizations["de"]
        if key.startswith(("qs.event.", "qs.admin."))
    }
    english = {
        key
        for key in RuntimeLocalizations["en"]
        if key.startswith(("qs.event.", "qs.admin."))
    }
    assert german == english


@pytest.mark.asyncio
async def test_client_routes_raw_phase_thread_deletion(
    environment: SimpleNamespace,
) -> None:
    client = SimpleNamespace(
        resources=SimpleNamespace(restore_deleted_threads=AsyncMock(return_value=True))
    )
    payload = SimpleNamespace(guild_id=10, thread_id=123)
    await Client.on_raw_thread_delete(client, payload)
    client.resources.restore_deleted_threads.assert_awaited_once_with({123})


@pytest.mark.asyncio
async def test_five_phases_and_durations_saved_from_setup(
    environment: SimpleNamespace,
) -> None:
    panel = await setup_view(environment.module, 20, 100)
    context = interaction(environment)
    await setup_button(panel, "phases").callback(context)
    assert len(panel.hours) == 5
    assert (
        len(
            next(
                item for item in panel.children if isinstance(item, PhaseSelect)
            ).options
        )
        == 5
    )
    duration = next(item for item in panel.children if isinstance(item, DurationSelect))
    with patch.object(
        discord.ui.Select, "values", new_callable=PropertyMock, return_value=["3"]
    ):
        await duration.callback(context)
    await setup_button(panel, "back").callback(context)
    with patch.object(panel, "finish", AsyncMock()):
        save = next(
            item
            for item in panel.children
            if isinstance(item, SetupButton) and item.action == "save"
        )
        await save.callback(context)
    phases = await environment.module.qs.phases(10, 20)
    assert len(phases) == 5
    assert phases[0].duration_hours == 3
    assert phases[0].ends_at - phases[0].starts_at == 10800
    assert len(environment.threads) == 5
    panel.stop()


@pytest.mark.asyncio
async def test_single_role_selection_rejects_multiple_and_non_moderator(
    environment: SimpleNamespace,
) -> None:
    panel = await setup_view(environment.module, 20, 100)
    picker = QsRoleSelection(panel)
    await picker.select_entities(interaction(environment), [30, 31])
    assert panel.role_id == 30
    await picker.select_entities(interaction(environment, roles=False), [31])
    assert panel.role_id == 30
    picker.stop()
    panel.stop()


@pytest.mark.asyncio
async def test_reset_preserves_threads_clears_all_messages_data_and_notifications(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    await module.qs.toggle(10, 20, 1, 100)
    await module.qs.report(10, 20, 1, 100, game_account(100), "Player", 1)
    await module.qs.notified(10, 20, "start")
    await module.qs.notified(10, 20, "end")
    await module.qs.notified(10, 20, "goal", 1)
    phases = await module.qs.phases(10, 20)
    for thread in environment.threads.values():
        await thread.send(content="unrelated pinned message")
    await environment.channel.send(content="unrelated main channel message")
    old_ids = set(environment.messages)
    assert await module.reset_tool(
        20,
        "2026-11-02",
        (0, 3, 6, 20, 22),
        eruption_start=1793577600,
        durations=(3, 1, 2, 1, 2),
    )
    new_phases = await module.qs.phases(10, 20)
    assert [phase.thread_id for phase in new_phases] == [
        phase.thread_id for phase in phases
    ]
    assert len(environment.threads) == 5
    environment.channel.purge.assert_awaited_once()
    channel_purge = environment.channel.purge.await_args.kwargs
    assert channel_purge["limit"] is None
    assert channel_purge["bulk"] is True
    assert channel_purge["reason"] == "Qs cycle reset"
    assert callable(channel_purge["check"])
    for phase in new_phases:
        purge = environment.threads[phase.thread_id].purge
        purge.assert_awaited_once()
        thread_purge = purge.await_args.kwargs
        assert thread_purge["limit"] is None
        assert thread_purge["bulk"] is False
        assert thread_purge["reason"] == "Qs cycle reset"
        assert callable(thread_purge["check"])
    assert await module.qs.members(10, 20, 1) == ()
    assert await module.qs.reports(10, 20) == ()
    configuration = await module.qs.get(10, 20)
    assert configuration.eruption_start == 1793577600
    assert configuration.eruption_end == 1793664000
    assert not configuration.start_notified and not configuration.end_notified
    assert all(not phase.goal_notified for phase in new_phases)
    assert not old_ids & {phase.message_id for phase in new_phases}
    assert all(phase.members_message_id in environment.messages for phase in new_phases)
    assert not {phase.members_message_id for phase in phases} & {
        phase.members_message_id for phase in new_phases
    }


@pytest.mark.asyncio
async def test_optional_threads_are_created_with_read_only_boost_overview(
    environment: SimpleNamespace,
) -> None:
    assert await environment.module.configure(
        20,
        30,
        "2026-11-01",
        (0, 2, 4, 6, 22),
        mission_enabled=True,
        ice_planet_boost_enabled=True,
    )
    configuration = await environment.module.qs.get(10, 20)
    assert configuration is not None
    assert configuration.mission_enabled
    assert configuration.ice_planet_boost_enabled
    mission = environment.threads[configuration.mission_thread_id]
    boost = environment.threads[configuration.ice_planet_boost_thread_id]
    mission_messages = [
        message
        for message in environment.messages.values()
        if message.channel is mission
    ]
    assert all("embeds" not in message.sent_kwargs for message in mission_messages)
    assert any(
        "Dieser Qs-Thread ist bereit" in message.sent_kwargs.get("content", "")
        for message in mission_messages
    )
    overview_messages = [
        message
        for message in environment.messages.values()
        if message.channel is boost and "embeds" in message.sent_kwargs
    ]
    assert len(overview_messages) == 1
    assert overview_messages[0].sent_kwargs["embeds"][0].title == (
        "🧊 Eisplanet Boost · 0 von 80"
    )
    boost.edit.assert_any_await(locked=True)
    assert mission.send.await_args.kwargs["content"] == (
        "<@&30> · Dieser Qs-Thread ist bereit."
    )
    boost_content_calls = [
        call.kwargs["content"]
        for call in boost.send.await_args_list
        if "content" in call.kwargs
    ]
    assert boost_content_calls == ["<@&30> · Dieser Qs-Thread ist bereit."]
    overview = environment.messages[configuration.message_id]
    overview_edit = overview.edit.await_args
    overview_fields = overview_edit.kwargs["embeds"][0].fields
    optional_field = next(
        field for field in overview_fields if field.name == "💬 Zusätzliche Threads"
    )
    assert f"<#{configuration.mission_thread_id}>" in optional_field.value
    assert f"<#{configuration.ice_planet_boost_thread_id}>" in optional_field.value
    ready_text = "<@&30> · Dieser Qs-Thread ist bereit."
    mission_ready_pings = sum(
        call.kwargs.get("content") == ready_text
        for call in mission.send.await_args_list
    )
    boost_ready_pings = sum(
        call.kwargs.get("content") == ready_text for call in boost.send.await_args_list
    )
    await mission.send(content="missionsbesprechung")
    await boost.send(content="unrelated")
    assert await environment.module.reset_tool(
        20,
        "2026-11-02",
        (0, 2, 4, 6, 22),
        eruption_start=1793577600,
        durations=(2,) * 5,
    )
    refreshed = await environment.module.qs.get(10, 20)
    assert refreshed is not None
    assert refreshed.mission_thread_id == configuration.mission_thread_id
    assert refreshed.ice_planet_boost_thread_id == (
        configuration.ice_planet_boost_thread_id
    )
    mission.purge.assert_awaited()
    boost.purge.assert_awaited()
    assert (
        sum(
            call.kwargs.get("content") == ready_text
            for call in mission.send.await_args_list
        )
        == mission_ready_pings + 1
    )
    assert (
        sum(
            call.kwargs.get("content") == ready_text
            for call in boost.send.await_args_list
        )
        == boost_ready_pings + 1
    )


@pytest.mark.asyncio
async def test_optional_thread_toggles_are_persisted_from_setup(
    environment: SimpleNamespace,
) -> None:
    panel = await setup_view(environment.module, 20, 100)
    context = interaction(environment)
    for kind in ("mission", "ice_planet_boost"):
        toggle = next(
            item
            for item in panel.children
            if isinstance(item, OptionalThreadToggleButton) and item.kind == kind
        )
        await toggle.callback(context)
    with patch.object(panel, "finish", AsyncMock()):
        await setup_button(panel, "save").callback(context)
    configuration = await environment.module.qs.get(10, 20)
    assert configuration is not None
    assert configuration.mission_enabled
    assert configuration.ice_planet_boost_enabled
    panel.stop()


@pytest.mark.asyncio
async def test_boost_snapshot_is_deduplicated_and_updates_read_only_overview(
    environment: SimpleNamespace,
) -> None:
    assert await environment.module.qs.database.execute(
        "UPDATE game_accounts SET account = ? "
        "WHERE guild=? AND account_name=?",
        ("ignored", 10, "Account-100"),
    )
    assert await environment.module.configure(
        20,
        30,
        "2026-11-01",
        (0, 2, 4, 6, 22),
        hs_webhook_active=True,
        hs_corporation_name="Hinterm Mars",
        ice_planet_boost_enabled=True,
    )
    document = SnapshotDocument(
        source_type="discord",
        source_id="boost-1",
        guild_id=10,
        sha256="event-key-1",
        payload={
            "EventType": "QuantumStarArtifactBoosted",
            "Timestamp": "2026-11-01T01:00:00Z",
            "Corporation": {"CorporationName": "Hinterm Mars"},
            "Player": {"PlayerID": "ignored", "PlayerName": "Unknown Alias"},
        },
    )
    assert await environment.module.hs_boost_processor.process(document)
    assert await environment.module.hs_boost_processor.process(document)
    renamed_document = SnapshotDocument(
        source_type="discord",
        source_id="boost-2",
        guild_id=10,
        sha256="event-key-2",
        payload={
            "EventType": "QuantumStarArtifactBoosted",
            "Timestamp": "2026-11-01T02:00:00Z",
            "Corporation": {"CorporationName": "Hinterm Mars"},
            "Player": {"PlayerID": "different", "PlayerName": "Account 100"},
        },
    )
    assert await environment.module.hs_boost_processor.process(renamed_document)
    participants = await environment.module.qs.boost_participants(10, 20)
    assert [(item.player_name, item.boosts) for item in participants] == [
        ("Account-100", 2)
    ]
    configuration = await environment.module.qs.get(10, 20)
    assert configuration is not None
    message = environment.messages[configuration.ice_planet_boost_message_id]
    edited = message.edit.await_args.kwargs["embeds"][0]
    assert edited.title == ("🧊 Eisplanet Boost · 2 von 80")
    assert "Account-100 · **2 Boosts**" in edited.description


@pytest.mark.asyncio
async def test_event_notifications_use_mission_thread_when_enabled(
    environment: SimpleNamespace,
) -> None:
    assert await environment.module.configure(
        20,
        30,
        "2026-11-01",
        (0, 2, 4, 6, 22),
        mission_enabled=True,
    )
    configuration = await environment.module.qs.get(10, 20)
    assert configuration is not None
    mission = environment.threads[configuration.mission_thread_id]
    channel_sends = environment.channel.send.await_count

    assert await environment.module.pings.ping(20, event="start")

    assert environment.channel.send.await_count == channel_sends
    assert mission.send.await_args.kwargs["content"] == (
        "<@&30> · Die Eruption beginnt jetzt."
    )


@pytest.mark.asyncio
async def test_eruption_start_pings_each_enabled_auxiliary_thread_once(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    assert await module.configure(
        20,
        30,
        "2026-11-01",
        (0, 2, 4, 6, 22),
        mission_enabled=True,
        ice_planet_boost_enabled=True,
    )
    configuration = await module.qs.get(10, 20)
    assert configuration is not None
    mission = environment.threads[configuration.mission_thread_id]
    boost = environment.threads[configuration.ice_planet_boost_thread_id]
    mission_count = mission.send.await_count
    boost_count = boost.send.await_count
    start = configuration.eruption_start

    await module.notifications.tick(start + 1, start - 1)

    assert mission.send.await_count == mission_count + 1
    assert boost.send.await_count == boost_count + 1
    assert mission.send.await_args.kwargs["content"] == (
        "<@&30> · Die Eruption beginnt jetzt."
    )
    assert boost.send.await_args.kwargs["content"] == (
        "<@&30> · Dieser Qs-Thread ist bereit."
    )


@pytest.mark.asyncio
async def test_hs_player_utility_does_not_resolve_display_name(
    environment: SimpleNamespace,
) -> None:
    member = Mock(spec=discord.Member)
    member.id = 4242
    member.display_name = "Moon [Pilot]"
    environment.guild.members = [member]

    resolved = await resolve_hs_player(
        guild=environment.guild,
        game_accounts=environment.module.game_accounts,
        player_name="moon pilot",
    )

    assert resolved is None


def test_similar_name_helper_requires_threshold_and_unique_best() -> None:
    assert (
        find_similar_name("Galactic Navigators", ("Galactic Navigator",))
        == "Galactic Navigator"
    )
    assert find_similar_name("unrelated", ("Galactic Navigator",)) is None
    assert (
        find_similar_name(
            "Interstellar Explorer",
            ("Interstellar ExplorerA", "Interstellar ExplorerB"),
        )
        is None
    )
    with pytest.raises(ValueError):
        find_similar_name("name", ("name",), min_similarity=1.1)


@pytest.mark.asyncio
async def test_hs_player_utility_uses_similarity_only_for_unique_account(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    assert await module.game_accounts.add(
        guild=environment.guild,
        member=4242,
        account="Galactic Navigator",
    )
    assert await module.game_accounts.add(
        guild=environment.guild,
        member=4243,
        account="Interstellar ExplorerA",
    )
    assert await module.game_accounts.add(
        guild=environment.guild,
        member=4244,
        account="Interstellar ExplorerB",
    )

    similar = await resolve_hs_player(
        guild=environment.guild,
        game_accounts=module.game_accounts,
        player_name="Galactic Navigators",
    )
    ambiguous = await resolve_hs_player(
        guild=environment.guild,
        game_accounts=module.game_accounts,
        player_name="Interstellar Explorer",
    )

    assert similar is not None
    assert similar.member_id == 4242
    assert similar.game_account == "Galactic Navigator"
    assert ambiguous is None


@pytest.mark.asyncio
async def test_remove_deletes_only_managed_resources_and_data(
    environment: SimpleNamespace,
) -> None:
    unrelated = await environment.channel.send(content="keep this")
    phases = await environment.module.qs.phases(10, 20)
    assert await environment.module.remove_tool(20)
    assert await environment.module.qs.get(10, 20) is None
    assert await environment.module.qs.phases(10, 20) == ()
    assert not environment.threads
    assert unrelated.id in environment.messages
    assert not environment.module.publisher.views
    environment.channel.purge.assert_not_awaited()
    assert len(phases) == 5
    assert await environment.module.qs.database.fetch_one(
        "SELECT 1 FROM Servers WHERE Guild=10"
    )


@pytest.mark.asyncio
async def test_reset_rejects_schedule_before_deleting_anything(
    environment: SimpleNamespace,
) -> None:
    with pytest.raises(ValueError):
        await environment.module.reset_tool(
            20,
            "2026-11-02",
            (0, 3, 6, 23),
            eruption_start=1793577600,
            durations=(1, 2, 3, 3),
        )
    environment.channel.purge.assert_not_awaited()
    assert len(environment.threads) == 5


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["reset", "remove"])
async def test_partial_cleanup_blocks_restoration_and_is_retryable(
    environment: SimpleNamespace, action: str
) -> None:
    module = environment.module
    phase = (await module.qs.phases(10, 20))[1]
    thread = environment.threads[phase.thread_id]
    operation = thread.purge if action == "reset" else thread.delete
    original = operation.side_effect
    operation.side_effect = discord.Forbidden(
        Mock(status=403, reason="Forbidden"), "denied"
    )

    async def execute() -> bool:
        if action == "remove":
            return await module.remove_tool(20)
        return await module.reset_tool(
            20,
            "2026-11-02",
            (0, 2, 4, 6, 22),
            eruption_start=1793577600,
            durations=(2,) * 5,
        )

    assert not await execute()
    configuration = await module.qs.get(10, 20)
    assert configuration.state == ("removing" if action == "remove" else "resetting")
    sends = environment.channel.send.await_count
    assert await module.resources.restore_deleted_messages({configuration.message_id})
    assert await module.ensure()
    assert environment.channel.send.await_count == sends
    operation.side_effect = original
    assert await execute()


@pytest.mark.asyncio
async def test_reset_draft_does_not_delete_until_confirmation(
    environment: SimpleNamespace,
) -> None:
    panel = await setup_view(environment.module, 20, 100, reset_mode=True)
    panel.minutes[0] = 15
    context = interaction(environment)
    save = next(
        item
        for item in panel.children
        if isinstance(item, SetupButton) and item.action == "save"
    )
    await save.callback(context)
    confirmation = context.response.edit_message.await_args.kwargs["view"]
    assert isinstance(confirmation, QsMaintenanceConfirmation)
    environment.channel.purge.assert_not_awaited()
    with patch.object(confirmation, "finish", AsyncMock()):
        await confirmation.confirm.callback(context)
    environment.channel.purge.assert_awaited()
    phases = await environment.module.qs.phases(10, 20)
    assert phases[0].starts_at == int(
        datetime(2026, 11, 1, 0, 15, tzinfo=UTC).timestamp()
    )
    panel.stop()


@pytest.mark.asyncio
async def test_confirmation_rechecks_owner_permissions_and_cancel_is_safe(
    environment: SimpleNamespace,
) -> None:
    view = QsMaintenanceConfirmation(environment.module, 20, 100, action="remove")
    stranger = interaction(environment, member_id=101)
    await view.confirm.callback(stranger)
    environment.channel.purge.assert_not_awaited()
    assert await environment.module.qs.get(10, 20) is not None
    context = interaction(environment)
    context.permissions = discord.Permissions.none()
    assert not await view.interaction_check(context)
    context.permissions = discord.Permissions(manage_messages=True)
    context.message = SimpleNamespace(delete=AsyncMock())
    await view.cancel.callback(context)
    context.delete_original_response.assert_awaited_once()
    assert await environment.module.qs.get(10, 20) is not None


@pytest.mark.asyncio
async def test_start_end_notifications_once_and_no_offline_catchup(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    configuration = await module.qs.get(10, 20)
    start, end = configuration.eruption_start, configuration.eruption_end
    with patch.object(module.pings, "ping", AsyncMock(return_value=True)) as ping:
        await module.notifications.tick(start - 1, None)
        ping.assert_not_awaited()
        await module.notifications.tick(start + 1, start - 1)
        ping.assert_awaited_once_with(20, event="start")
        await module.notifications.tick(start + 30, start + 1)
        assert ping.await_count == 1
        await module.notifications.tick(end + 1, end - 1)
        assert ping.await_count == 2
        assert ping.await_args.kwargs["event"] == "end"
    await module.qs.configure(
        10,
        20,
        30,
        "2026-11-02",
        "UTC",
        (end, end + 7200, end + 14400, end + 21600, end + 28800),
        eruption_start=end,
    )
    with patch.object(module.pings, "ping", AsyncMock(return_value=True)) as ping:
        await module.notifications.tick(end + 86401, None)
        ping.assert_not_awaited()
    current = await module.qs.get(10, 20)
    assert current.start_notified and current.end_notified


@pytest.mark.asyncio
async def test_eight_base_target_ping_exactly_once_per_phase(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    with patch.object(module.pings, "ping", AsyncMock(return_value=True)) as ping:
        for number in range(1, 8):
            await submit_base_report(
                module, interaction(environment, member_id=number), 1
            )
        ping.assert_not_awaited()
        await submit_base_report(module, interaction(environment, member_id=8), 1)
        ping.assert_awaited_once_with(20, event="goal", phase_index=1)
        await submit_base_report(module, interaction(environment, member_id=9), 1)
        await module.notifications.goals(20)
        assert ping.await_count == 1
    reports = await module.qs.reports(10, 20)
    assert len(reports) == 9
    phases = await module.qs.phases(10, 20)
    embed = environment.messages[phases[0].message_id].edit.await_args.kwargs["embeds"][
        0
    ]
    assert "9 / 8" in embed.description
    assert "überschritten" not in embed.description
    restored = QsModule(environment.guild, environment.client)
    assert (await restored.qs.phases(10, 20))[0].goal_notified


@pytest.mark.asyncio
async def test_notification_failure_retries_without_marking_delivered(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    start = (await module.qs.get(10, 20)).eruption_start
    with patch.object(
        module.pings, "ping", AsyncMock(side_effect=[False, True])
    ) as ping:
        await module.notifications.tick(start + 1, start - 1)
        assert not (await module.qs.get(10, 20)).start_notified
        await module.notifications.tick(start + 31, start + 1)
        assert ping.await_count == 2
        assert (await module.qs.get(10, 20)).start_notified


@pytest.mark.asyncio
async def test_disconnect_discards_window_and_shutdown_stops_worker(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    module.notifications.last_tick = 123.0
    client = Mock()
    manager = Manager(client)
    manager._modules_by_guild[10] = [module]
    await manager.on_disconnect()
    assert module.notifications.last_tick is None
    with patch.object(module.notifications.worker, "cancel") as cancel:
        await manager.close()
        cancel.assert_called_once()


@pytest.mark.asyncio
async def test_past_schedule_configured_online_does_not_trigger_catchup(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    start = (await module.qs.get(10, 20)).eruption_start
    with patch.object(module.pings, "ping", AsyncMock(return_value=True)) as ping:
        await module.notifications.tick(start + 100, start + 70)
        ping.assert_not_awaited()
    assert (await module.qs.get(10, 20)).start_notified


@pytest.mark.asyncio
async def test_actual_notification_worker_starts_and_can_be_cancelled(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    module.client.is_ready.return_value = True
    ticked = asyncio.Event()

    async def tick(now: float, previous: float | None) -> None:
        ticked.set()

    with patch.object(module.notifications, "tick", side_effect=tick):
        task = module.notifications.worker.start()
        try:
            await asyncio.wait_for(ticked.wait(), timeout=2)
            assert module.notifications.worker.is_running()
        finally:
            module.notifications.stop()
            with pytest.raises(asyncio.CancelledError):
                await task


@pytest.mark.asyncio
async def test_reset_command_opens_schedule_draft_and_remove_command_only_previews(
    environment: SimpleNamespace,
) -> None:
    context = interaction(environment)
    context.client = SimpleNamespace(
        module_manager=SimpleNamespace(
            get_module=AsyncMock(return_value=environment.module)
        )
    )
    group = QsGroup()
    await group.get_command("reset").callback(context)
    draft = context.response.send_message.await_args.kwargs["view"]
    assert draft.reset_mode
    draft.stop()
    await group.get_command("remove").callback(context)
    confirmation = context.response.send_message.await_args.kwargs["view"]
    assert isinstance(confirmation, QsMaintenanceConfirmation)
    environment.channel.purge.assert_not_awaited()
    assert len(environment.threads) == 5
    confirmation.stop()


@pytest.mark.asyncio
async def test_module_rejects_non_five_phase_schedule(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    await module.qs.report(10, 20, 5, 100, game_account(100), "Player", 1)
    with pytest.raises(ValueError):
        await module.configure(20, 30, "2026-11-01", (0, 2, 4, 6))
    assert len(await module.qs.phases(10, 20)) == 5
    assert len(environment.threads) == 5
    assert len(await module.qs.reports(10, 20)) == 1


@pytest.mark.asyncio
async def test_evening_schedule_saved_displayed_and_reset_consistently(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    start = int(datetime(2026, 11, 1, 22, tzinfo=UTC).timestamp())
    assert await module.configure(
        20,
        30,
        "2026-11-01",
        (22, 8, 12, 16, 19),
        eruption_start=start,
        durations=(3, 3, 3, 3, 2),
    )
    phases = await module.qs.phases(10, 20)
    assert phases[0].starts_at == start
    assert phases[1].starts_at == start + 10 * 3600
    panel = await setup_view(module, 20, 100)
    fields = panel.embed().fields
    assert f"<t:{phases[0].starts_at}:F>" in fields[5].value
    assert f"<t:{phases[1].starts_at}:F>" in fields[6].value
    panel.stop()
    assert await module.reset_tool(
        20,
        "2026-11-02",
        (22, 8, 12, 16, 19),
        eruption_start=start + 86400,
        durations=(3, 3, 3, 3, 2),
    )
    reset_phases = await module.qs.phases(10, 20)
    assert [phase.starts_at for phase in reset_phases] == [
        phase.starts_at + 86400 for phase in phases
    ]


@pytest.mark.asyncio
async def test_target_notification_failure_is_reported_and_retryable(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    for number in range(1, 8):
        await module.qs.report(10, 20, 1, number, game_account(number), "Player", 1)
    context = interaction(environment, member_id=8)
    with patch.object(module.pings, "ping", AsyncMock(return_value=False)):
        await submit_base_report(module, context, 1)
    assert "Ziel-Ping" in context.followup.send.await_args.args[0]
    assert not (await module.qs.phases(10, 20))[0].goal_notified
    with patch.object(module.pings, "ping", AsyncMock(return_value=True)) as ping:
        assert await module.notifications.goals(20)
        ping.assert_awaited_once_with(20, event="goal", phase_index=1)


@pytest.mark.asyncio
async def test_player_name_is_shown_without_mentions_and_survives_departure(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    context = interaction(environment)
    context.user.display_name = "Moon Player"
    await submit_base_report(module, context, 1)
    reports = await module.qs.reports(10, 20)
    assert reports[0].display_name == game_account(100)
    listing = bases_embeds(environment.guild, reports)[0].description
    assert game_account(100) in listing
    assert "<@100>" not in listing
    environment.guild.get_member.return_value = SimpleNamespace(display_name="New Name")
    assert game_account(100) in bases_embeds(environment.guild, reports)[0].description
    environment.guild.get_member.return_value = None
    assert game_account(100) in bases_embeds(environment.guild, reports)[0].description


@pytest.mark.asyncio
async def test_cancel_base_report_does_not_record_data(
    environment: SimpleNamespace,
) -> None:
    view = BaseReportConfirmation(
        environment.module,
        20,
        1,
        100,
        choices=(AccountChoice("account-0", game_account(100), game_account(100)),),
        prompt="Confirm report",
    )
    context = interaction(environment)
    context.message = SimpleNamespace(delete=AsyncMock())
    await view.cancel.callback(context)
    context.delete_original_response.assert_awaited_once()
    assert await environment.module.qs.reports(10, 20) == ()
    assert view.is_finished()


def test_player_report_names_remain_within_embed_limits() -> None:
    guild = Mock(spec=discord.Guild, preferred_locale=discord.Locale.german)
    guild.get_member.return_value = None
    reports = tuple(BaseReport(index, 1, "*" * 32, index) for index in range(40))
    from hmwz.modules.hs.qs.models import Phase

    embed = phase_embed(guild, Phase(1, 0, None, None), reports)
    assert all(len(field.value) <= 1024 for field in embed.fields)
    assert sum(len(embed) for embed in bases_embeds(guild, reports)) <= 6000


@pytest.mark.asyncio
async def test_signup_buttons_have_short_labels_and_pair_rows(
    environment: SimpleNamespace,
) -> None:
    start = int(datetime(2026, 11, 1, 21, tzinfo=UTC).timestamp())
    phases = tuple(
        Phase(index, start + (index - 1) * 3600, None, None, 2) for index in range(1, 6)
    )
    phase = phases[0]
    overview = OverviewView(environment.module, 20, phases)
    thread = PhaseView(environment.module, 20, phase)
    button = next(
        item for item in overview.children if item.custom_id == "qs:toggle:20:1"
    )
    assert button.label == "➕ Phase 1"
    assert button.custom_id == "qs:toggle:20:1"
    unregister = next(
        item for item in overview.children if item.custom_id == "qs:leave:20:1"
    )
    assert unregister.label == "➖ Phase 1"
    assert unregister.custom_id == "qs:leave:20:1"
    for phase in phases:
        signup = next(
            item
            for item in overview.children
            if item.custom_id == f"qs:toggle:20:{phase.index}"
        )
        leave = next(
            item
            for item in overview.children
            if item.custom_id == f"qs:leave:20:{phase.index}"
        )
        assert signup.row == leave.row == phase.index - 1
    assert len(thread.children) == 2
    assert thread.children[0].custom_id == "qs:report:20:1"
    overview.stop()
    thread.stop()


@pytest.mark.asyncio
async def test_guild_timezone_update_refreshes_phase_threads_not_signup_labels(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    environment.client.get_guild_timezone = AsyncMock(return_value="UTC")
    start = int(datetime(2026, 11, 1, 21, tzinfo=UTC).timestamp())
    assert await module.configure(
        20,
        30,
        "2026-11-01",
        (22, 8, 12, 16, 19),
        durations=(3, 2, 2, 2, 2),
        eruption_start=start,
    )
    assert await module.publisher.refresh(20)
    configuration = await module.qs.get(10, 20)
    overview = module.publisher.views[configuration.message_id]
    expected_labels = [
        *(f"➕ Phase {index}" for index in range(1, 6)),
        *(f"➖ Phase {index}" for index in range(1, 6)),
    ]
    assert [button.label for button in overview.children] == expected_labels

    environment.client.get_guild_timezone.return_value = "Europe/Berlin"
    assert await module.on_guild_timezone_update()

    configuration = await module.qs.get(10, 20)
    phases = await module.qs.phases(10, 20)
    overview = module.publisher.views[configuration.message_id]
    assert [button.label for button in overview.children] == expected_labels
    for phase, button in zip(phases, overview.children[: len(phases)]):
        thread = module.publisher.views[phase.message_id]
        assert len(thread.children) == 2
        assert thread.children[0].custom_id == f"qs:report:20:{phase.index}"
        environment.threads[phase.thread_id].edit.assert_awaited_with(
            name=phase_title(environment.guild, phase, "Europe/Berlin"),
            archived=False,
        )


@pytest.mark.asyncio
async def test_created_threads_use_number_and_period(
    environment: SimpleNamespace,
) -> None:
    names = [
        call.kwargs["name"]
        for call in environment.channel.create_thread.await_args_list
    ]
    assert names == [
        "Phase 1 - 00:00 – 02:00",
        "Phase 2 - 02:00 – 04:00",
        "Phase 3 - 04:00 – 06:00",
        "Phase 4 - 06:00 – 08:00",
        "Phase 5 - 22:00 – 00:00",
    ]


@pytest.mark.asyncio
async def test_participant_lists_are_only_posted_in_their_phase_threads(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    await module.signups.toggle_phase(interaction(environment, member_id=100), 20, 1)
    await module.signups.toggle_phase(interaction(environment, member_id=101), 20, 2)
    configuration = await module.qs.get(10, 20)
    overview = environment.messages[configuration.message_id].edit.await_args.kwargs[
        "embeds"
    ][0]
    assert "<@100>" not in str(overview.to_dict())
    assert "<@101>" not in str(overview.to_dict())
    for phase in await module.qs.phases(10, 20):
        assert f"<#{phase.thread_id}>" in overview.fields[phase.index - 1].value
        field = overview.fields[phase.index - 1]
        assert field.name == f"Phase {phase.index}"
        assert field.value.splitlines()[0] == (
            f"👥 **Anmeldungen: {1 if phase.index in (1, 2) else 0}**"
        )
        participants = environment.messages[phase.members_message_id]
        kwargs = (
            participants.edit.await_args.kwargs
            if participants.edit.await_args
            else participants.sent_kwargs
        )
        embed = kwargs["embeds"][0]
        assert "<@100>" not in embed.description
        assert "<@101>" not in embed.description
        expected_account = (
            f"Account-{100 if phase.index == 1 else 101}"
            if phase.index in (1, 2)
            else None
        )
        assert expected_account in embed.description if expected_account else True
        status = environment.messages[phase.message_id].sent_kwargs["embeds"][0]
        assert "<@100>" not in str(status.to_dict())
        assert "<@101>" not in str(status.to_dict())
        assert kwargs["view"] is None


@pytest.mark.asyncio
async def test_deleted_participant_embed_is_restored_without_duplicate_status(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    await module.signups.toggle_phase(interaction(environment), 20, 1)
    phase = (await module.qs.phases(10, 20))[0]
    old_id = phase.members_message_id
    del environment.messages[old_id]
    assert await module.resources.restore_deleted_messages({old_id})
    restored = (await module.qs.phases(10, 20))[0]
    assert restored.members_message_id != old_id
    assert restored.message_id == phase.message_id
    message = environment.messages[restored.members_message_id]
    assert message.sent_kwargs["view"] is None
    assert message.sent_kwargs["embeds"][0].description == (
        "### Anmeldungen (1)\n🎯 #1 · Account-100\n\n### Support (0)\nKeine"
    )
    assert len(environment.messages) == 12


@pytest.mark.asyncio
async def test_refresh_uses_shared_message_loader(environment: SimpleNamespace) -> None:
    with patch(
        "hmwz.modules.hs.qs.publishing.fetch_message", wraps=fetch_message
    ) as loader:
        assert await environment.module.ensure()
    assert loader.await_count == 12
    assert all(
        call.kwargs == {"raise_on_error": True} for call in loader.await_args_list
    )


@pytest.mark.asyncio
async def test_main_overview_counts_track_join_leave_and_restart(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    await module.signups.toggle_phase(interaction(environment, member_id=100), 20, 1)
    await module.signups.toggle_phase(interaction(environment, member_id=101), 20, 1)
    await module.signups.toggle_phase(interaction(environment, member_id=100), 20, 2)
    configuration = await module.qs.get(10, 20)
    message = environment.messages[configuration.message_id]
    embed = message.edit.await_args.kwargs["embeds"][0]
    assert [field.name for field in embed.fields[:2]] == ["Phase 1", "Phase 2"]
    assert [field.value.splitlines()[0] for field in embed.fields[:2]] == [
        "👥 **Anmeldungen: 2**",
        "👥 **Anmeldungen: 1**",
    ]
    await module.signups.toggle_phase(interaction(environment, member_id=100), 20, 1)
    restored = QsModule(environment.guild, environment.client)
    assert await restored.ensure()
    embed = message.edit.await_args.kwargs["embeds"][0]
    assert [field.name for field in embed.fields[:2]] == ["Phase 1", "Phase 2"]
    assert all(
        field.value.startswith("👥 **Anmeldungen: 1**\n") for field in embed.fields[:2]
    )
    assert "<@100>" not in str(embed.to_dict())
    assert "<@101>" not in str(embed.to_dict())


@pytest.mark.asyncio
async def test_remove_uses_shared_message_loader(environment: SimpleNamespace) -> None:
    with patch(
        "hmwz.modules.hs.qs.maintenance.fetch_message", wraps=fetch_message
    ) as loader:
        assert await environment.module.remove_tool(20)
    assert loader.await_count == 2
    assert all(
        call.kwargs == {"raise_on_error": True} for call in loader.await_args_list
    )


@pytest.mark.asyncio
async def test_player_withdraws_own_report_and_can_report_again(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    await submit_base_report(module, interaction(environment), 1)
    player = interaction(environment)
    player.user.roles = [environment.role]
    phase = (await module.qs.phases(10, 20))[0]
    await module.publisher.views[phase.message_id].children[1].callback(player)
    confirmation = player.response.send_message.await_args.kwargs["view"]
    assert isinstance(confirmation, BaseReportConfirmation)
    confirmation.select_account("report-0")
    confirmed = interaction(environment)
    confirmed.user.roles = [environment.role]
    await confirmation.confirm.callback(confirmed)
    assert await module.qs.reports(10, 20) == ()
    configuration = await module.qs.get(10, 20)
    assert (
        "0 / 40"
        in environment.messages[configuration.message_id]
        .edit.await_args.kwargs["embeds"][0]
        .description
    )
    await submit_base_report(module, interaction(environment), 2)
    assert (await module.qs.reports(10, 20))[0].phase_index == 2


@pytest.mark.asyncio
async def test_withdrawal_rejects_other_player_wrong_phase_and_lost_role(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    await submit_base_report(module, interaction(environment), 1)
    player = interaction(environment, member_id=101)
    player.user.roles = [environment.role]
    await retract_base_report(module, player, 1, 100)
    assert player.followup.send.await_count == 1
    own = interaction(environment)
    own.user.roles = [environment.role]
    await retract_base_report(module, own, 2, 100)
    assert "Keine passende" in own.followup.send.await_args.args[0]
    denied = interaction(environment, roles=False)
    await retract_base_report(module, denied, 1, 100)
    assert len(await module.qs.reports(10, 20)) == 1


@pytest.mark.asyncio
async def test_moderator_command_withdraws_foreign_report_and_revalidates_permissions(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    await submit_base_report(module, interaction(environment, member_id=101), 1)
    moderator = interaction(environment)
    moderator.user.roles = [environment.moderator]
    phase = (await module.qs.phases(10, 20))[0]
    await module.publisher.views[phase.message_id].children[1].callback(moderator)
    assert "Keine passende" in moderator.response.send_message.await_args.args[0]
    manager = SimpleNamespace(get_module=AsyncMock(return_value=module))
    moderator.client = SimpleNamespace(module_manager=manager)
    target = interaction(environment, member_id=101).user
    target.display_name = "Moon"
    group = QsGroup()
    await group.get_command("withdraw").callback(moderator, target)
    confirmation = moderator.response.send_message.await_args.kwargs["view"]
    assert isinstance(confirmation, BaseReportConfirmation)
    confirmation.select_account("report-0")
    assert "101" in moderator.response.send_message.await_args.args[0]
    foreign = interaction(environment, member_id=102)
    await confirmation.confirm.callback(foreign)
    assert len(await module.qs.reports(10, 20)) == 1
    lost_privileges = interaction(environment)
    lost_privileges.user.roles = [environment.role]
    await confirmation.confirm.callback(lost_privileges)
    assert len(await module.qs.reports(10, 20)) == 1
    allowed = interaction(environment)
    allowed.user.roles = [environment.moderator]
    await retract_base_report(module, allowed, 1, 101)
    assert await module.qs.reports(10, 20) == ()


@pytest.mark.asyncio
async def test_withdrawal_cancel_retains_data_and_closes_dialog(
    environment: SimpleNamespace,
) -> None:
    await submit_base_report(environment.module, interaction(environment), 1)
    confirmation = BaseReportConfirmation(
        environment.module,
        20,
        1,
        100,
        choices=(
            AccountChoice(
                "account-0",
                game_account(100),
                game_account(100),
                "Phase 1",
            ),
        ),
        prompt="Retract report",
        withdraw_member_id=100,
        withdraw_reports=await environment.module.qs.reports(10, 20),
    )
    context = interaction(environment)
    await confirmation.cancel.callback(context)
    context.delete_original_response.assert_awaited_once()
    assert len(await environment.module.qs.reports(10, 20)) == 1


@pytest.mark.asyncio
async def test_withdrawal_does_not_retrigger_goal_ping(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    with patch.object(module.pings, "ping", AsyncMock(return_value=True)) as ping:
        for member_id in range(1, 9):
            await submit_base_report(
                module, interaction(environment, member_id=member_id), 1
            )
        await retract_base_report(module, interaction(environment), 1, 8)
        assert len(await module.qs.reports(10, 20)) == 7
        await submit_base_report(module, interaction(environment, member_id=8), 1)
        assert ping.await_count == 1
    assert (await module.qs.phases(10, 20))[0].goal_notified


@pytest.mark.asyncio
async def test_moderator_button_retracts_only_own_report_without_selection(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    await submit_base_report(module, interaction(environment), 1)
    context = interaction(environment)
    phase = (await module.qs.phases(10, 20))[0]
    await module.publisher.views[phase.message_id].children[1].callback(context)
    view = context.response.send_message.await_args.kwargs["view"]
    assert isinstance(view, BaseReportConfirmation)
    assert view.withdraw_member_id == 100
    assert view.selection in view.children
    view.select_account("report-0")
    assert "100" in context.response.send_message.await_args.args[0]
    view.stop()


@pytest.mark.asyncio
async def test_moderator_report_command_saves_target_account(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    moderator = interaction(environment)
    moderator.user.roles = [environment.moderator]
    moderator.client = SimpleNamespace(
        module_manager=SimpleNamespace(get_module=AsyncMock(return_value=module))
    )
    target = interaction(environment, member_id=101).user
    target.roles = []
    target.display_name = "Moon Player"
    group = QsGroup()
    await group.get_command("report").callback(moderator, target, 2)
    view = moderator.response.send_message.await_args.kwargs["view"]
    view.select_account("account-0")
    assert "101" in moderator.response.send_message.await_args.args[0]
    assert await module.qs.reports(10, 20) == ()
    confirmed = interaction(environment)
    confirmed.user.roles = [environment.moderator]
    await view.confirm.callback(confirmed)
    reports = await module.qs.reports(10, 20)
    assert len(reports) == 1
    assert reports[0].member_id == 101
    assert reports[0].display_name == "Account-101"
    assert reports[0].phase_index == 2
    await submit_base_report(module, interaction(environment), 1, member=target)
    assert len(await module.qs.reports(10, 20)) == 1


@pytest.mark.asyncio
async def test_moderator_addition_rejects_lost_permissions_and_invalid_phase(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    group = QsGroup()
    moderator = interaction(environment)
    moderator.client = SimpleNamespace(
        module_manager=SimpleNamespace(get_module=AsyncMock(return_value=module))
    )
    target = interaction(environment, member_id=101).user
    await group.get_command("report").callback(moderator, target, 2)
    view = moderator.response.send_message.await_args.kwargs["view"]
    view.select_account("account-0")
    denied = interaction(environment)
    denied.user.roles = [environment.role]
    await view.confirm.callback(denied)
    assert await module.qs.reports(10, 20) == ()
    invalid = interaction(environment)
    await submit_base_report(module, invalid, 6, member=target)
    assert await module.qs.reports(10, 20) == ()
    assert invalid.followup.send.await_count == 1


def test_unavailable_legacy_report_does_not_display_numeric_identity() -> None:
    guild = Mock(spec=discord.Guild, preferred_locale=discord.Locale.german)
    guild.get_member.return_value = None
    report = BaseReport(123456789012345678, 1, "", 0)
    description = bases_embeds(guild, (report,))[0].description
    assert "123456789012345678" not in description
    assert "Account unbekannt" in description


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["signup", "report", "withdraw"])
async def test_actions_acknowledge_before_waiting_for_channel_lock(
    environment: SimpleNamespace, action: str
) -> None:
    module = environment.module
    context = interaction(environment)
    acknowledged = asyncio.Event()
    original_defer = context.response.defer.side_effect

    async def defer(**kwargs: object) -> None:
        await original_defer(**kwargs)
        acknowledged.set()

    context.response.defer.side_effect = defer
    lock = module.publisher.lock(20)
    await lock.acquire()
    if action == "signup":
        task = asyncio.create_task(module.signups.toggle_phase(context, 20, 1))
    elif action == "report":
        task = asyncio.create_task(submit_base_report(module, context, 1))
    else:
        task = asyncio.create_task(retract_base_report(module, context, 1, 100))
    try:
        await asyncio.wait_for(acknowledged.wait(), timeout=1)
        assert not task.done()
        context.response.defer.assert_awaited_once_with(ephemeral=True, thinking=True)
        assert await module.qs.members(10, 20, 1) == ()
        assert await module.qs.reports(10, 20) == ()
    finally:
        lock.release()
        await task
    context.response.send_message.assert_not_awaited()
    context.followup.send.assert_awaited_once()


@pytest.mark.asyncio
async def test_failed_acknowledgement_does_not_change_signup(
    environment: SimpleNamespace,
) -> None:
    context = interaction(environment)
    context.response.defer.side_effect = missing()
    with pytest.raises(discord.NotFound):
        await environment.module.signups.toggle_phase(context, 20, 1)
    assert await environment.module.qs.members(10, 20, 1) == ()


@pytest.mark.asyncio
async def test_burst_signups_patch_only_affected_lists_and_overview_once(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    phases = await module.qs.phases(10, 20)
    configuration = await module.qs.get(10, 20)
    with patch(
        "hmwz.modules.hs.qs.publishing.fetch_message", wraps=fetch_message
    ) as fetch:
        await asyncio.gather(
            module.signups.toggle_phase(interaction(environment, member_id=100), 20, 1),
            module.signups.toggle_phase(interaction(environment, member_id=101), 20, 1),
            module.signups.toggle_phase(interaction(environment, member_id=102), 20, 2),
        )
    assert fetch.await_count == 3
    expected = {
        configuration.message_id,
        phases[0].members_message_id,
        phases[1].members_message_id,
    }
    assert {
        message_id
        for message_id, message in environment.messages.items()
        if message.edit.await_count
    } == expected
    embed = environment.messages[configuration.message_id].edit.await_args.kwargs[
        "embeds"
    ][0]
    assert embed.fields[0].name == "Phase 1"
    assert embed.fields[0].value.startswith("👥 **Anmeldungen: 2**\n")
    assert embed.fields[1].name == "Phase 2"
    assert embed.fields[1].value.startswith("👥 **Anmeldungen: 1**\n")
    assert not module.publisher.pending_updates


@pytest.mark.asyncio
async def test_mixed_mutations_coalesce_without_editing_unrelated_messages(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    phases = await module.qs.phases(10, 20)
    configuration = await module.qs.get(10, 20)
    await asyncio.gather(
        module.signups.toggle_phase(interaction(environment, member_id=100), 20, 1),
        submit_base_report(module, interaction(environment, member_id=101), 2),
        submit_base_report(module, interaction(environment, member_id=102), 2),
    )
    expected = {
        configuration.message_id,
        configuration.bases_message_id,
        phases[0].members_message_id,
        phases[1].message_id,
        phases[1].members_message_id,
    }
    edited = {
        message_id
        for message_id, message in environment.messages.items()
        if message.edit.await_count
    }
    assert edited == expected
    status = environment.messages[phases[1].message_id].edit.await_args.kwargs[
        "embeds"
    ][0]
    assert "2 / 8" in status.description


@pytest.mark.asyncio
async def test_batched_failure_notifies_every_saved_signup(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    phase = (await module.qs.phases(10, 20))[0]
    environment.messages[phase.members_message_id].edit.side_effect = discord.Forbidden(
        Mock(status=403, reason="Forbidden"), "denied"
    )
    first, second = (
        interaction(environment, member_id=100),
        interaction(environment, member_id=101),
    )
    await asyncio.gather(
        module.signups.toggle_phase(first, 20, 1),
        module.signups.toggle_phase(second, 20, 1),
    )
    assert await module.qs.members(10, 20, 1) == (100, 101)
    for context in (first, second):
        assert "nicht vollständig" in context.followup.send.await_args.args[0]
    assert environment.messages[phase.members_message_id].edit.await_count == 1
    environment.messages[phase.members_message_id].edit.side_effect = None
    assert await module.ensure()


@pytest.mark.asyncio
async def test_update_arriving_during_flush_is_not_lost(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    entered, release = asyncio.Event(), asyncio.Event()
    refresh = module.publisher.refresh
    calls = 0

    async def blocked_refresh(channel_id: int, **kwargs: object) -> bool:
        nonlocal calls
        calls += 1
        if calls == 1:
            entered.set()
            await release.wait()
        return await refresh(channel_id, **kwargs)

    with patch.object(module.publisher, "refresh", side_effect=blocked_refresh):
        first = asyncio.create_task(
            module.signups.toggle_phase(interaction(environment, member_id=100), 20, 1)
        )
        await asyncio.wait_for(entered.wait(), 2)
        second = asyncio.create_task(
            module.signups.toggle_phase(interaction(environment, member_id=101), 20, 1)
        )
        release.set()
        await asyncio.gather(first, second)
    assert calls == 2
    configuration = await module.qs.get(10, 20)
    assert (
        environment.messages[configuration.message_id]
        .edit.await_args.kwargs["embeds"][0]
        .fields[0]
        .value.splitlines()[0]
        == "👥 **Anmeldungen: 2**"
    )


@pytest.mark.asyncio
async def test_close_drains_queued_updates(environment: SimpleNamespace) -> None:
    module = environment.module
    async with module.publisher.lock(20):
        await module.qs.toggle(10, 20, 1, 100)
        task = module.publisher.queue_update(20, 1)
    await module.close()
    assert task.done() and task.result()
    assert not module.publisher.pending_updates


@pytest.mark.asyncio
async def test_withdrawal_batch_updates_only_base_surfaces(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    await module.qs.report(10, 20, 1, 100, game_account(100), "First", 0)
    await module.qs.report(10, 20, 1, 101, game_account(101), "Second", 1)
    assert await module.ensure()
    for message in environment.messages.values():
        message.edit.reset_mock()
    configuration = await module.qs.get(10, 20)
    phases = await module.qs.phases(10, 20)
    await asyncio.gather(
        retract_base_report(module, interaction(environment), 1, 100),
        retract_base_report(module, interaction(environment), 1, 101),
    )
    expected = {
        configuration.message_id,
        configuration.bases_message_id,
        phases[0].message_id,
        phases[0].members_message_id,
    }
    edited = {
        message_id
        for message_id, message in environment.messages.items()
        if message.edit.await_count
    }
    assert edited == expected
    assert await module.qs.reports(10, 20) == ()


@pytest.mark.asyncio
async def test_selective_signup_update_recreates_deleted_participant_message(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    phase = (await module.qs.phases(10, 20))[0]
    del environment.messages[phase.members_message_id]
    await module.signups.toggle_phase(interaction(environment), 20, 1)
    restored = (await module.qs.phases(10, 20))[0]
    assert restored.members_message_id != phase.members_message_id
    assert restored.message_id == phase.message_id
    assert environment.messages[restored.members_message_id].sent_kwargs["embeds"][
        0
    ].description == (
        "### Anmeldungen (1)\n🎯 #1 · Account-100\n\n### Support (0)\nKeine"
    )
    environment.messages[phase.message_id].edit.assert_not_awaited()


@pytest.mark.asyncio
async def test_phase_start_pings_qs_role_once_without_a_signup_list(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    await module.qs.toggle(10, 20, 1, 100)
    await module.qs.toggle(10, 20, 1, 101)
    await module.qs.toggle(10, 20, 2, 102)
    phase = (await module.qs.phases(10, 20))[0]
    thread = environment.threads[phase.thread_id]
    thread.send.reset_mock()
    await module.notifications.tick(phase.starts_at + 1, phase.starts_at - 1)
    calls = [call for call in thread.send.await_args_list if "content" in call.kwargs]
    assert len(calls) == 1
    message = calls[0].kwargs
    assert message["content"] == (
        "### Phase 1 beginnt jetzt.\n"
        "<@&30> beachtet die Anmeldungen bei den Basenzerstörungen.\n"
        "**Bei Abweichungen bitte hier absprechen!**"
    )
    mentions = message["allowed_mentions"]
    assert mentions.roles == [environment.role]
    assert not mentions.users and not mentions.everyone
    assert (await module.qs.phases(10, 20))[0].start_notified
    restored = QsModule(environment.guild, environment.client)
    await restored.notifications.tick(phase.starts_at + 31, phase.starts_at + 1)
    assert (
        len([call for call in thread.send.await_args_list if "content" in call.kwargs])
        == 1
    )


@pytest.mark.asyncio
async def test_phase_start_offline_skip_and_empty_phase(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    phase = (await module.qs.phases(10, 20))[0]
    await module.qs.toggle(10, 20, 1, 100)
    with patch.object(
        module.phase_pings, "ping_participants", AsyncMock(return_value=True)
    ) as ping:
        await module.notifications.tick(phase.starts_at + 1, None)
        ping.assert_not_awaited()
    second = (await module.qs.phases(10, 20))[1]
    thread = environment.threads[second.thread_id]
    thread.send.reset_mock()
    await module.notifications.tick(second.starts_at + 1, second.starts_at - 1)
    thread.send.assert_not_awaited()
    assert (await module.qs.phases(10, 20))[1].start_notified


@pytest.mark.asyncio
async def test_failed_phase_start_ping_retries_online(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    phase = (await module.qs.phases(10, 20))[0]
    with patch.object(
        module.phase_pings, "ping_participants", AsyncMock(side_effect=[False, True])
    ) as ping:
        await module.notifications.tick(phase.starts_at + 1, phase.starts_at - 1)
        assert not (await module.qs.phases(10, 20))[0].start_notified
        await module.notifications.tick(phase.starts_at + 31, phase.starts_at + 1)
        assert ping.await_count == 2
    assert (await module.qs.phases(10, 20))[0].start_notified


@pytest.mark.asyncio
async def test_phase_start_markers_reset_with_new_schedule(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    await module.qs.notified(10, 20, "phase_start", 1)
    assert (await module.qs.phases(10, 20))[0].start_notified
    await module.qs.configure(
        10,
        20,
        30,
        "2026-11-01",
        "UTC",
        (0, 7200, 14400, 21600, 28800),
        reset=True,
    )
    assert all(not phase.start_notified for phase in await module.qs.phases(10, 20))


@pytest.mark.asyncio
async def test_withdrawal_database_error_keeps_report_and_notifies(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    await submit_base_report(module, interaction(environment), 1)
    context = interaction(environment)
    with patch.object(
        module.qs,
        "withdraw_report",
        AsyncMock(side_effect=aiosqlite.OperationalError("failed")),
    ):
        await retract_base_report(module, context, 1, 100)
    assert len(await module.qs.reports(10, 20)) == 1
    assert context.followup.send.await_count == 1


@pytest.mark.asyncio
async def test_hs_base_processor_maps_account_and_corporation(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    assert await module.game_accounts.add(
        guild=environment.guild,
        member=100,
        account="ID-linked-account",
        account_id="player-123",
    )
    assert await module.configure(
        20,
        30,
        "2026-11-01",
        (0, 2, 4, 6, 22),
        hs_webhook_active=True,
        hs_corporation_name="Hinterm Mars",
    )
    phase = (await module.qs.phases(10, 20))[0]
    processor = HsWebhookBaseDestroyedProcessor(module)
    document = SnapshotDocument(
        source_type="discord",
        source_id="1",
        guild_id=10,
        channel_id=999,
        payload={
            "Player": {
                "PlayerID": "player-123",
                "PlayerName": "Account-100",
            },
            "ArtifactsMadeQuantum": 26,
            "QuantumStarID": "star-1",
            "Corporation": {"CorporationName": "Hinterm Mars"},
            "EventType": "QuantumStarBaseDestroyed",
            "Timestamp": datetime.fromtimestamp(phase.starts_at + 60, UTC).isoformat(),
        },
    )

    assert await processor.process(document)
    reports = await module.qs.reports(10, 20)
    assert len(reports) == 1
    assert reports[0].member_id == 100
    assert reports[0].game_account == "ID-linked-account"
    assert reports[0].display_name == "ID-linked-account"


@pytest.mark.asyncio
async def test_hs_base_processor_matches_account_despite_emoji(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    assert await module.configure(
        20,
        30,
        "2026-11-01",
        (0, 2, 4, 6, 22),
        hs_webhook_active=True,
        hs_corporation_name="Hinterm Mars",
    )
    phase = (await module.qs.phases(10, 20))[0]
    document = SnapshotDocument(
        source_type="discord",
        source_id="emoji-player",
        guild_id=10,
        channel_id=999,
        payload={
            "Player": {
                "PlayerID": "unrelated-player-id",
                "PlayerName": "👑Account-100✨",
            },
            "Corporation": {"CorporationName": "Hinterm Mars"},
            "EventType": "QuantumStarBaseDestroyed",
            "Timestamp": datetime.fromtimestamp(phase.starts_at + 60, UTC).isoformat(),
        },
    )

    assert await HsWebhookBaseDestroyedProcessor(module).process(document)
    report = (await module.qs.reports(10, 20))[0]
    assert report.member_id == 100
    assert report.game_account is None


@pytest.mark.asyncio
async def test_hs_base_processor_dispatches_exact_webhook_payload(
    environment: SimpleNamespace,
    caplog: pytest.LogCaptureFixture,
) -> None:
    module = environment.module
    assert await module.configure(
        20,
        30,
        "2026-12-18",
        (8, 10, 12, 14, 16),
        durations=(2, 2, 2, 2, 2),
        hs_webhook_active=True,
        hs_corporation_name="Hinterm Mond",
    )
    document = SnapshotDocument(
        source_type="discord",
        source_id="webhook-message",
        guild_id=10,
        channel_id=999,
        payload={
            "Player": {
                "PlayerID": (
                    "6565f28a1ffd6a53ecb51de784b94b6a9a0e3e883ecbefec8fe15258fdc4724f"
                ),
                "PlayerName": "Dax",
            },
            "ArtifactsMadeQuantum": 31,
            "QuantumStarID": (
                "a7c0093c4d21037e7a81a775b7b99a491539dff7707af0aaf611388ef7a8aa12"
            ),
            "Corporation": {
                "CorporationID": (
                    "3a4286c6f512d1e0b6d9866b1a1bb0f29abc36fd4a82b7b2cb39df192fce125d"
                ),
                "CorporationName": "Hinterm Mond",
                "SymbolIdx": 41,
                "BorderIdx": 5,
                "Color1Idx": 5,
                "Color2Idx": 11,
            },
            "EventType": "QuantumStarBaseDestroyed",
            "Timestamp": "2026-12-18T08:05:26.9065017Z",
        },
    )
    registry = SnapshotProcessorRegistry()
    registry.register(
        "qs", "QuantumStarBaseDestroyed", HsWebhookBaseDestroyedProcessor(module)
    )

    with caplog.at_level("INFO"):
        assert await SnapshotProcessing(registry).process(document)

    reports = await module.qs.reports(10, 20)
    assert len(reports) == 1
    assert reports[0].display_name == "Dax"
    assert reports[0].member_id == 0
    assert "HS base snapshot processed" in caplog.text
    assert "Snapshot processing succeeded" in caplog.text


@pytest.mark.asyncio
async def test_hs_base_processor_logs_failed_dispatch(
    environment: SimpleNamespace,
    caplog: pytest.LogCaptureFixture,
) -> None:
    module = environment.module
    assert await module.configure(
        20,
        30,
        "2026-12-18",
        (8, 10, 12, 14, 16),
        durations=(2, 2, 2, 2, 2),
        hs_webhook_active=True,
        hs_corporation_name="Hinterm Mars",
    )
    document = SnapshotDocument(
        source_type="discord",
        source_id="wrong-corporation",
        guild_id=10,
        channel_id=999,
        payload={
            "Player": {"PlayerID": "player", "PlayerName": "Dax"},
            "Corporation": {"CorporationName": "Hinterm Mond"},
            "EventType": "QuantumStarBaseDestroyed",
            "Timestamp": "2026-12-18T08:05:26.9065017Z",
        },
    )
    registry = SnapshotProcessorRegistry()
    registry.register(
        "qs", "QuantumStarBaseDestroyed", HsWebhookBaseDestroyedProcessor(module)
    )

    with caplog.at_level("WARNING"):
        assert not await SnapshotProcessing(registry).process(document)

    assert "Snapshot processing failed" in caplog.text


@pytest.mark.asyncio
async def test_hs_base_processor_uses_external_identity_when_unmapped(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    assert await module.configure(
        20,
        30,
        "2026-11-01",
        (0, 2, 4, 6, 22),
        hs_webhook_active=True,
        hs_corporation_name="Hinterm Mars",
    )
    phase = (await module.qs.phases(10, 20))[0]
    processor = HsWebhookBaseDestroyedProcessor(module)
    document = SnapshotDocument(
        source_type="discord",
        source_id="2",
        guild_id=10,
        channel_id=999,
        payload={
            "Player": {"PlayerID": "unknown-player", "PlayerName": "Unknown"},
            "Corporation": {"CorporationName": "Hinterm Mars"},
            "EventType": "QuantumStarBaseDestroyed",
            "Timestamp": datetime.fromtimestamp(phase.starts_at + 60, UTC).isoformat(),
        },
    )

    assert await processor.process(document)
    reports = await module.qs.reports(10, 20)
    assert len(reports) == 1
    assert reports[0].member_id == 0
    assert reports[0].display_name == "Unknown"

    changed_id_document = SnapshotDocument(
        source_type=document.source_type,
        source_id="new-player-id",
        guild_id=document.guild_id,
        channel_id=document.channel_id,
        payload={
            **document.payload,
            "Player": {"PlayerID": "different-id", "PlayerName": "Unknown"},
        },
    )
    assert await processor.process(changed_id_document)
    assert len(await module.qs.reports(10, 20)) == 1


@pytest.mark.asyncio
async def test_snapshot_reader_reads_every_json_attachment(
    tmp_path: Path,
) -> None:
    guild = Mock(spec=discord.Guild)
    guild.id = 10
    reader = DiscordJsonSnapshotReader(guild, storage=TemporarySnapshotStore(tmp_path))
    attachments = []
    for attachment_id, player_name in ((1, "First"), (2, "Second")):
        attachment = Mock()
        attachment.id = attachment_id
        attachment.filename = f"event-{attachment_id}.json"
        attachment.size = 128
        attachment.read = AsyncMock(
            return_value=json.dumps({"PlayerName": player_name}).encode()
        )
        attachments.append(attachment)
    message = Mock(spec=discord.Message)
    message.id = 123
    message.attachments = attachments

    documents = await reader._read_message_documents(channel_id=20, message=message)

    assert [document.attachment_id for document in documents] == [1, 2]
    assert [document.payload["PlayerName"] for document in documents] == [
        "First",
        "Second",
    ]


@pytest.mark.asyncio
async def test_snapshot_service_processes_every_message_document(
    environment: SimpleNamespace,
) -> None:
    module = SnapshotService(environment.guild, environment.client)
    documents = tuple(
        SnapshotDocument(
            source_type="discord",
            source_id="123",
            guild_id=10,
            channel_id=20,
            attachment_id=attachment_id,
            payload={"EventType": "QuantumStarBaseDestroyed"},
        )
        for attachment_id in (1, 2)
    )
    module.reader.read_all_by_message = AsyncMock(return_value=documents)
    module.processor_registry.register(
        "qs",
        "QuantumStarBaseDestroyed",
        Mock(process=AsyncMock(return_value=True)),
    )
    module.processing.process = AsyncMock(return_value=True)
    message = Mock(spec=discord.Message)
    message.id = 123
    message.channel = environment.channel

    assert await module._validate_message(message)
    assert [
        call.args[0].attachment_id for call in module.processing.process.await_args_list
    ] == [
        1,
        2,
    ]


@pytest.mark.asyncio
async def test_hs_base_processor_ignores_other_corporation(
    environment: SimpleNamespace,
) -> None:
    module = environment.module
    assert await module.configure(
        20,
        30,
        "2026-11-01",
        (0, 2, 4, 6, 22),
        hs_webhook_active=True,
        hs_corporation_name="Hinterm Mars",
    )
    phase = (await module.qs.phases(10, 20))[0]
    processor = HsWebhookBaseDestroyedProcessor(module)
    document = SnapshotDocument(
        source_type="discord",
        source_id="3",
        guild_id=10,
        channel_id=999,
        payload={
            "Player": {"PlayerID": "unknown-player", "PlayerName": "Unknown"},
            "Corporation": {"CorporationName": "Andromeda"},
            "EventType": "QuantumStarBaseDestroyed",
            "Timestamp": datetime.fromtimestamp(phase.starts_at + 60, UTC).isoformat(),
        },
    )

    assert not await processor.process(document)
    assert await module.qs.reports(10, 20) == ()
