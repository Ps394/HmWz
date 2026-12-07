"""Unmanaged models matching the PostgreSQL schema owned by the bot."""

from __future__ import annotations

from django.db import models


class BotModel(models.Model):
    """Base class for tables whose schema is managed outside Django."""

    class Meta:
        abstract = True
        managed = False


class Server(BotModel):
    """Discord guild registered with the bot."""

    guild = models.BigIntegerField(primary_key=True, db_column="guild")
    name = models.TextField(db_column="name", null=True)
    timezone = models.TextField(db_column="timezone", default="Europe/Berlin")

    class Meta(BotModel.Meta):
        db_table = "servers"
        verbose_name = "Server"
        verbose_name_plural = "Server"

    def __str__(self) -> str:
        return self.name or str(self.guild)


class GameAccount(BotModel):
    """Game account linked to a Discord member."""

    pk = models.CompositePrimaryKey("guild", "member", "account")
    guild = models.BigIntegerField(db_column="guild")
    member = models.BigIntegerField(db_column="member")
    account = models.TextField(db_column="account")

    class Meta(BotModel.Meta):
        db_table = "gameaccounts"
        verbose_name = "Spielaccount"
        verbose_name_plural = "Spielaccounts"

    def __str__(self) -> str:
        return self.account


class RegistrationSettings(BotModel):
    """Channel-scoped registration configuration."""

    pk = models.CompositePrimaryKey("guild", "channel")
    guild = models.BigIntegerField(db_column="guild")
    channel = models.BigIntegerField(db_column="channel")
    message = models.BigIntegerField(db_column="message", null=True)
    title = models.TextField(db_column="title", null=True)
    description = models.TextField(db_column="description", null=True)
    show_lock_emojis = models.BigIntegerField(db_column="showlockemojis", default=1)

    class Meta(BotModel.Meta):
        db_table = "registration_settings"
        verbose_name = "Anmeldekonfiguration"
        verbose_name_plural = "Anmeldekonfigurationen"

    def __str__(self) -> str:
        return self.title or f"Guild {self.guild}, Kanal {self.channel}"


class RegistrationRole(BotModel):
    """Role offered by a registration channel."""

    pk = models.CompositePrimaryKey("guild", "role")
    guild = models.BigIntegerField(db_column="guild")
    channel = models.BigIntegerField(db_column="channel", default=0)
    role = models.BigIntegerField(db_column="role")
    permanent = models.BooleanField(db_column="permanent", null=True)
    score = models.BigIntegerField(db_column="score", null=True, default=1)

    class Meta(BotModel.Meta):
        db_table = "registration_roles"
        verbose_name = "Anmelderolle"
        verbose_name_plural = "Anmelderollen"

    def __str__(self) -> str:
        return str(self.role)


class RegistrationMember(BotModel):
    """Member registration in a registration channel."""

    pk = models.CompositePrimaryKey("guild", "channel", "member", "alias")
    guild = models.BigIntegerField(db_column="guild")
    channel = models.BigIntegerField(db_column="channel", default=0)
    member = models.BigIntegerField(db_column="member")
    alias = models.TextField(db_column="alias", default="")
    role = models.BigIntegerField(db_column="role", null=True)
    timestamp = models.TextField(db_column="timestamp", null=True)
    member_username = models.TextField(db_column="memberusername", null=True)
    member_display_name = models.TextField(db_column="memberdisplayname", null=True)
    role_name = models.TextField(db_column="rolename", null=True)

    class Meta(BotModel.Meta):
        db_table = "registration_members"
        verbose_name = "Anmeldung"
        verbose_name_plural = "Anmeldungen"

    def __str__(self) -> str:
        name = self.member_display_name or self.member_username
        return f"{name or self.member}: {self.alias or self.role}"


class DonationChannel(BotModel):
    """Donation setup for one Discord channel."""

    pk = models.CompositePrimaryKey("guild", "channel")
    guild = models.BigIntegerField(db_column="guild")
    channel = models.BigIntegerField(db_column="channel")
    message = models.BigIntegerField(db_column="message", null=True)
    ranking_message = models.BigIntegerField(db_column="rankingmessage", null=True)
    summary_message = models.BigIntegerField(db_column="summarymessage", null=True)
    title = models.TextField(db_column="title", default="Donations")
    description = models.TextField(db_column="description", default="")
    goal_hours = models.BigIntegerField(db_column="goalhours", null=True)
    recent_limit = models.BigIntegerField(db_column="recentlimit", default=20)
    show_ranking = models.BigIntegerField(db_column="showranking", default=1)
    rush_start_at = models.TextField(db_column="rushstartat", null=True)
    current_cycle = models.BigIntegerField(db_column="currentcycle", default=1)
    timezone = models.TextField(db_column="timezone", default="UTC")
    show_donations = models.BigIntegerField(db_column="showdonations", default=1)
    donations_enabled = models.BigIntegerField(db_column="donationsenabled", default=1)
    export_channel = models.BigIntegerField(db_column="exportchannel", null=True)
    target_at = models.TextField(db_column="targetat", null=True)
    ranking_channel = models.BigIntegerField(db_column="rankingchannel", null=True)

    class Meta(BotModel.Meta):
        db_table = "donation_channels"
        verbose_name = "Spendenkanal"
        verbose_name_plural = "Spendenkanäle"

    def __str__(self) -> str:
        return self.title


class DonationType(BotModel):
    """Donation input definition for one channel."""

    pk = models.CompositePrimaryKey("guild", "channel")
    guild = models.BigIntegerField(db_column="guild")
    channel = models.BigIntegerField(db_column="channel")
    name = models.TextField(db_column="name")
    kind = models.TextField(db_column="kind")
    unit = models.TextField(db_column="unit")
    input_mode = models.TextField(db_column="inputmode")
    choices = models.TextField(db_column="choices", default="[]")
    time_reductions = models.TextField(db_column="timereductions", default="[]")

    class Meta(BotModel.Meta):
        db_table = "donation_channel_types"
        verbose_name = "Spendenart"
        verbose_name_plural = "Spendenarten"

    def __str__(self) -> str:
        return self.name


class Donation(BotModel):
    """Single donation record."""

    id = models.BigIntegerField(primary_key=True, db_column="id")
    guild = models.BigIntegerField(db_column="guild")
    channel = models.BigIntegerField(db_column="channel")
    member = models.BigIntegerField(db_column="member")
    member_name = models.TextField(db_column="membername")
    type_name = models.TextField(db_column="typename")
    amount = models.TextField(db_column="amount")
    unit = models.TextField(db_column="unit")
    time_reduction = models.TextField(db_column="timereduction", null=True)
    cycle = models.BigIntegerField(db_column="cycle", default=1)
    created_at = models.TextField(db_column="createdat")

    class Meta(BotModel.Meta):
        db_table = "donations"
        verbose_name = "Spende"
        verbose_name_plural = "Spenden"
        ordering = ("-id",)

    def __str__(self) -> str:
        return f"{self.member_name}: {self.amount} {self.unit}"


class QsEvent(BotModel):
    """QS event configuration for one channel."""

    pk = models.CompositePrimaryKey("guild", "channel")
    guild = models.BigIntegerField(db_column="guild")
    channel = models.BigIntegerField(db_column="channel")
    role = models.BigIntegerField(db_column="role")
    date = models.TextField(db_column="date")
    timezone = models.TextField(db_column="timezone")
    message = models.BigIntegerField(db_column="message", null=True)
    bases_message = models.BigIntegerField(db_column="basesmessage", null=True)
    eruption_start = models.BigIntegerField(db_column="eruptionstart", default=0)
    state = models.TextField(db_column="state", default="active")
    start_notified = models.BigIntegerField(db_column="startnotified", default=0)
    end_notified = models.BigIntegerField(db_column="endnotified", default=0)
    ping_start = models.BigIntegerField(db_column="pingstart", default=1)
    ping_end = models.BigIntegerField(db_column="pingend", default=1)
    ping_goal = models.BigIntegerField(db_column="pinggoal", default=1)
    ping_phase_start = models.BigIntegerField(db_column="pingphasestart", default=1)

    class Meta(BotModel.Meta):
        db_table = "hsqsevents"
        verbose_name = "QS-Ereignis"
        verbose_name_plural = "QS-Ereignisse"

    def __str__(self) -> str:
        return f"{self.date} ({self.guild})"


class QsPhase(BotModel):
    """QS phase attached to an event."""

    pk = models.CompositePrimaryKey("guild", "channel", "phase")
    guild = models.BigIntegerField(db_column="guild")
    channel = models.BigIntegerField(db_column="channel")
    phase = models.BigIntegerField(db_column="phase")
    starts_at = models.BigIntegerField(db_column="startsat")
    thread = models.BigIntegerField(db_column="thread", null=True)
    message = models.BigIntegerField(db_column="message", null=True)
    members_message = models.BigIntegerField(db_column="membersmessage", null=True)
    duration_hours = models.BigIntegerField(db_column="durationhours", default=2)
    goal_notified = models.BigIntegerField(db_column="goalnotified", default=0)
    start_notified = models.BigIntegerField(db_column="startnotified", default=0)

    class Meta(BotModel.Meta):
        db_table = "hsqsphases"
        verbose_name = "QS-Phase"
        verbose_name_plural = "QS-Phasen"

    def __str__(self) -> str:
        return f"Phase {self.phase}"


class QsBase(BotModel):
    """Reported QS base destruction."""

    pk = models.CompositePrimaryKey("guild", "channel", "report_key")
    guild = models.BigIntegerField(db_column="guild")
    channel = models.BigIntegerField(db_column="channel")
    phase = models.BigIntegerField(db_column="phase")
    member = models.BigIntegerField(db_column="member")
    report_key = models.TextField(db_column="reportkey")
    account = models.TextField(db_column="account", null=True)
    display_name = models.TextField(db_column="displayname")
    created_at = models.BigIntegerField(db_column="createdat")

    class Meta(BotModel.Meta):
        db_table = "hsqsbases"
        verbose_name = "QS-Basisbericht"
        verbose_name_plural = "QS-Basisberichte"

    def __str__(self) -> str:
        return self.report_key


class WzChannel(BotModel):
    """Channel managed by the independent WZ module."""

    pk = models.CompositePrimaryKey("guild", "channel")
    guild = models.BigIntegerField(db_column="guild")
    channel = models.BigIntegerField(db_column="channel")

    class Meta(BotModel.Meta):
        db_table = "hswzchannels"
        verbose_name = "WZ-Kanal"
        verbose_name_plural = "WZ-Kanäle"

    def __str__(self) -> str:
        return str(self.channel)


class WzRole(BotModel):
    """Role managed by the independent WZ module."""

    pk = models.CompositePrimaryKey("guild", "role")
    guild = models.BigIntegerField(db_column="guild")
    role = models.BigIntegerField(db_column="role")

    class Meta(BotModel.Meta):
        db_table = "hswzroles"
        verbose_name = "WZ-Rolle"
        verbose_name_plural = "WZ-Rollen"

    def __str__(self) -> str:
        return str(self.role)
