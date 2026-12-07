"""Staff dashboard views and controlled bot-service actions."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError, connection
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from core.models import (
    Donation,
    DonationChannel,
    DonationType,
    GameAccount,
    QsBase,
    QsEvent,
    QsPhase,
    RegistrationMember,
    RegistrationRole,
    RegistrationSettings,
    Server,
    WzChannel,
    WzRole,
)

from .models import ServiceAction
from .service import read_log_lines, run_service_action, service_status

DATASETS = {
    "registrations": {
        "title": "Anmeldungen",
        "model": RegistrationMember,
        "fields": (
            "guild",
            "channel",
            "member",
            "member_display_name",
            "alias",
            "role",
            "role_name",
            "timestamp",
        ),
    },
    "registration-settings": {
        "title": "Anmeldekonfigurationen",
        "model": RegistrationSettings,
        "fields": ("guild", "channel", "title", "description", "show_lock_emojis"),
    },
    "registration-roles": {
        "title": "Anmelderollen",
        "model": RegistrationRole,
        "fields": ("guild", "channel", "role", "permanent", "score"),
    },
    "game-accounts": {
        "title": "Spielaccounts",
        "model": GameAccount,
        "fields": ("guild", "member", "account"),
    },
    "donation-channels": {
        "title": "Spendenkanäle",
        "model": DonationChannel,
        "fields": (
            "guild",
            "channel",
            "title",
            "current_cycle",
            "donations_enabled",
        ),
    },
    "donation-types": {
        "title": "Spendenarten",
        "model": DonationType,
        "fields": ("guild", "channel", "name", "kind", "unit"),
    },
    "qs-events": {
        "title": "QS-Ereignisse",
        "model": QsEvent,
        "fields": ("guild", "channel", "date", "timezone", "role", "state"),
    },
    "qs-phases": {
        "title": "QS-Phasen",
        "model": QsPhase,
        "fields": ("guild", "channel", "phase", "starts_at", "duration_hours"),
    },
    "qs-bases": {
        "title": "QS-Basisberichte",
        "model": QsBase,
        "fields": (
            "guild",
            "channel",
            "phase",
            "member",
            "account",
            "display_name",
        ),
    },
    "wz-channels": {
        "title": "WZ-Kanäle",
        "model": WzChannel,
        "fields": ("guild", "channel"),
    },
    "wz-roles": {
        "title": "WZ-Rollen",
        "model": WzRole,
        "fields": ("guild", "role"),
    },
}


def _source_ip(request: HttpRequest) -> str | None:
    """Return the immediate client address for audit records."""
    return request.META.get("REMOTE_ADDR")


def _database_counts() -> tuple[dict[str, int], str | None]:
    """Read compact dashboard counts from the bot schema."""
    try:
        return (
            {
                "servers": Server.objects.count(),
                "registrations": RegistrationMember.objects.count(),
                "donations": Donation.objects.count(),
            },
            None,
        )
    except DatabaseError as error:
        return {}, str(error)


@staff_member_required
def dashboard(request: HttpRequest) -> HttpResponse:
    """Render operational status and links to administrative data."""
    counts, database_error = _database_counts()
    try:
        status = service_status()
    except (OSError, TimeoutError) as error:
        status = f"unbekannt: {error}"
    log_source, log_lines = read_log_lines()
    context: dict[str, Any] = {
        "counts": counts,
        "database_error": database_error,
        "database_vendor": connection.vendor,
        "service_status": status,
        "can_control_service": request.user.has_perm(
            "operations.can_control_bot_service"
        ),
        "log_source": log_source,
        "log_lines": log_lines,
        "recent_actions": ServiceAction.objects.select_related("user")[:20],
    }
    return render(request, "operations/dashboard.html", context)


@staff_member_required
def data_list(request: HttpRequest, dataset: str) -> HttpResponse:
    """Render bounded read-only records for a composite-key bot table."""
    configuration = DATASETS.get(dataset)
    if configuration is None:
        return redirect("operations:dashboard")
    model = configuration["model"]
    fields = configuration["fields"]
    rows = model.objects.values_list(*fields)[:500]
    try:
        rendered_rows = list(rows)
    except DatabaseError as error:
        return render(
            request,
            "operations/data_list.html",
            {
                "title": configuration["title"],
                "fields": fields,
                "rows": [],
                "database_error": str(error),
            },
        )
    return render(
        request,
        "operations/data_list.html",
        {
            "title": configuration["title"],
            "fields": fields,
            "rows": rendered_rows,
            "database_error": None,
        },
    )


@staff_member_required
@require_POST
def service_action(request: HttpRequest, action: str) -> HttpResponse:
    """Execute and audit one permitted bot-service action."""
    if not request.user.has_perm("operations.can_control_bot_service"):
        raise PermissionDenied
    try:
        result = run_service_action(action)
    except (OSError, TimeoutError) as error:
        result_message = str(error)
        succeeded = False
    else:
        result_message = result.output
        succeeded = result.succeeded
    ServiceAction.objects.create(
        user=request.user,
        action=action,
        service=settings.HMWZ_BOT_SERVICE,
        succeeded=succeeded,
        output=result_message,
        source_ip=_source_ip(request),
    )
    if succeeded:
        messages.success(request, f"Serviceaktion {action!r} erfolgreich.")
    else:
        messages.error(request, result_message or "Serviceaktion fehlgeschlagen.")
    return redirect("operations:dashboard")
