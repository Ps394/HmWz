"""Dashboard views and controlled bot-service actions."""

from __future__ import annotations

import subprocess
import tarfile
import tempfile
from typing import Any

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError
from django.http import FileResponse, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from core.models import (
    DonationChannel,
    DonationType,
    GameAccount,
    QsBase,
    QsEvent,
    QsPhase,
    RegistrationMember,
    RegistrationRole,
    RegistrationSettings,
    WzChannel,
    WzRole,
)

from .models import ServiceAction
from .service import (
    CommandResult,
    can_control_service,
    dashboard_payload,
    run_service_action,
    service_status,
    update_bot_code,
)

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


def _can_control(request: HttpRequest) -> bool:
    return request.user.has_perm("operations.can_control_bot_service")


def _audit_action(
    request: HttpRequest,
    action: str,
    result: CommandResult,
) -> None:
    ServiceAction.objects.create(
        user=request.user,
        action=action,
        service=settings.HMWZ_BOT_SERVICE,
        succeeded=result.succeeded,
        output=result.output,
        source_ip=_source_ip(request),
    )


def _service_summary(can_control: bool) -> dict[str, Any]:
    try:
        status = service_status()
    except (OSError, subprocess.SubprocessError):
        status = "unknown"
    return {
        "name": settings.HMWZ_BOT_SERVICE,
        "status": status,
        "can_control": can_control and can_control_service(),
    }


def _json_response(
    payload: dict[str, Any],
    *,
    status: int = 200,
) -> JsonResponse:
    response = JsonResponse(
        payload,
        status=status,
        json_dumps_params={"ensure_ascii": False},
    )
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


@staff_member_required
@require_GET
def dashboard(request: HttpRequest) -> HttpResponse:
    """Render the monitoring dashboard."""
    return render(
        request,
        "operations/dashboard.html",
        {"bot_service_name": settings.HMWZ_BOT_SERVICE},
    )


@staff_member_required
def dashboard_api(request: HttpRequest) -> JsonResponse:
    """Return monitoring data or execute one dashboard action."""
    if request.method == "GET":
        payload = dashboard_payload()
        payload["service"]["can_control"] = bool(
            payload["service"]["can_control"] and _can_control(request)
        )
        return _json_response(payload)
    if request.method != "POST":
        return _json_response(
            {"ok": False, "message": "Methode nicht erlaubt."},
            status=405,
        )
    if not _can_control(request):
        return _json_response(
            {"ok": False, "message": "Keine Berechtigung für diese Aktion."},
            status=403,
        )

    maintenance_action = request.POST.get("maintenance_action")
    if maintenance_action:
        if maintenance_action != "update_bot":
            result = CommandResult(False, "Ungültige Wartungsaktion.")
        else:
            result = update_bot_code()
        _audit_action(request, maintenance_action, result)
        return _json_response(
            {
                "ok": result.succeeded,
                "message": result.output,
                "service": _service_summary(can_control=True),
            }
        )

    action = request.POST.get("service_action")
    try:
        result = run_service_action(action or "")
    except (OSError, subprocess.SubprocessError) as error:
        result = CommandResult(False, str(error))
    _audit_action(request, action or "", result)
    return _json_response(
        {
            "ok": result.succeeded,
            "message": result.output,
            "service": _service_summary(can_control=True),
        }
    )


@staff_member_required
def data_list(request: HttpRequest, dataset: str) -> HttpResponse:
    """Render bounded read-only records for a composite-key bot table."""
    configuration = DATASETS.get(dataset)
    if configuration is None:
        return redirect("operations:dashboard")
    model = configuration["model"]
    fields = configuration["fields"]
    try:
        rendered_rows = list(model.objects.values_list(*fields)[:500])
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
    if not _can_control(request):
        raise PermissionDenied
    try:
        result = run_service_action(action)
    except (OSError, subprocess.SubprocessError) as error:
        result = CommandResult(False, str(error))
    _audit_action(request, action, result)
    if result.succeeded:
        messages.success(request, f"Serviceaktion {action!r} erfolgreich.")
    else:
        messages.error(request, result.output or "Serviceaktion fehlgeschlagen.")
    return redirect("operations:dashboard")


@staff_member_required
@require_GET
def download_database(request: HttpRequest) -> HttpResponse:
    """Download the configured bot database."""
    database_path = settings.HMWZ_BOT_DATABASE
    if not database_path.is_file():
        return HttpResponse(
            "Datenbankdatei nicht verfügbar.",
            status=404,
            content_type="text/plain; charset=utf-8",
        )
    try:
        database = database_path.open("rb")
    except OSError:
        return HttpResponse(
            "Datenbankdatei nicht verfügbar.",
            status=404,
            content_type="text/plain; charset=utf-8",
        )
    timestamp = timezone.localtime().strftime("%Y%m%d_%H%M%S")
    response = FileResponse(
        database,
        as_attachment=True,
        filename=f"data_{timestamp}.db",
        content_type="application/octet-stream",
    )
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


@staff_member_required
@require_GET
def download_service_backup(request: HttpRequest) -> HttpResponse:
    """Create and download a gzip archive of the configured bot project."""
    project = settings.HMWZ_BOT_PROJECT
    if not project.is_dir():
        return HttpResponse(
            "Service-Ordner nicht verfügbar.",
            status=404,
            content_type="text/plain; charset=utf-8",
        )

    archive_file = tempfile.TemporaryFile()
    try:
        with tarfile.open(fileobj=archive_file, mode="w:gz") as archive:
            archive.add(project, arcname=".")
    except (OSError, tarfile.TarError) as error:
        archive_file.close()
        return HttpResponse(
            f"Backup konnte nicht erstellt werden.\n{error}",
            status=500,
            content_type="text/plain; charset=utf-8",
        )
    archive_file.seek(0, 2)
    archive_size = archive_file.tell()
    archive_file.seek(0)
    if archive_size <= 20:
        archive_file.close()
        return HttpResponse(
            "Backup konnte nicht erstellt werden.",
            status=500,
            content_type="text/plain; charset=utf-8",
        )

    timestamp = timezone.localtime().strftime("%Y%m%d_%H%M%S")
    response = FileResponse(
        archive_file,
        as_attachment=True,
        filename=f"{project.name}_backup_{timestamp}.tar.gz",
        content_type="application/gzip",
    )
    response["Content-Length"] = str(archive_size)
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response
