"""Dashboard views and controlled bot-service actions."""

from __future__ import annotations

import io
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.core.exceptions import PermissionDenied
from django.db import DatabaseError, IntegrityError
from django.http import FileResponse, HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .models import BackupJob, ServiceAction
from .service import (
    CommandResult,
    can_control_service,
    dashboard_payload,
    read_log_lines,
    run_service_action,
    service_status,
    update_bot_code,
)

_MAX_TEMP_SNAPSHOT_BYTES = 10 * 1024 * 1024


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


def _backup_summary(job: BackupJob | None) -> dict[str, Any] | None:
    if job is None:
        return None
    summary: dict[str, Any] = {
        "id": str(job.id),
        "kind": job.kind,
        "status": job.status,
        "created_at": job.created_at.isoformat(),
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        "error": job.error,
        "download_url": None,
    }
    if job.status == BackupJob.Status.COMPLETED:
        summary["download_url"] = reverse(
            "operations:download-backup-job",
            kwargs={"job_id": job.id},
        )
    return summary


def _latest_backup_summary() -> tuple[dict[str, dict[str, Any] | None], str | None]:
    try:
        exports = {
            kind: _backup_summary(BackupJob.objects.filter(kind=kind).first())
            for kind in BackupJob.Kind.values
        }
    except DatabaseError as error:
        return (
            {kind: None for kind in BackupJob.Kind.values},
            "Backup-Tabellen sind nicht verfügbar. Django-Migrationen müssen noch ausgeführt werden."
            f" ({error.__class__.__name__})",
        )
    return exports, None


@staff_member_required(login_url=settings.LOGIN_URL)
@require_GET
def dashboard(request: HttpRequest) -> HttpResponse:
    """Render the monitoring dashboard."""
    return render(
        request,
        "operations/dashboard.html",
        {
            "bot_service_name": settings.HMWZ_BOT_SERVICE,
            "adminer_url": (
                settings.HMWZ_ADMINER_URL
                if settings.HMWZ_ADMINER_ENABLED and request.user.is_superuser
                else ""
            ),
        },
    )


@staff_member_required(login_url=settings.LOGIN_URL)
def dashboard_api(request: HttpRequest) -> JsonResponse:
    """Return monitoring data or execute one dashboard action."""
    if request.method == "GET":
        payload = dashboard_payload()
        payload["service"]["can_control"] = bool(
            payload["service"]["can_control"] and _can_control(request)
        )
        payload["can_maintain"] = _can_control(request)
        payload["exports"], payload["export_error"] = _latest_backup_summary()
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
                "can_maintain": True,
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
            "can_maintain": True,
        }
    )


def _snapshot_event_type(path: Path) -> tuple[str | None, str | None]:
    try:
        with path.open("rb") as snapshot_file:
            content = snapshot_file.read(_MAX_TEMP_SNAPSHOT_BYTES + 1)
    except OSError:
        return None, "Datei konnte nicht gelesen werden."
    if len(content) > _MAX_TEMP_SNAPSHOT_BYTES:
        return None, "Snapshot ist größer als 10 MiB."
    try:
        payload = json.loads(content.decode("utf-8"))
    except (ValueError, RecursionError):
        return None, "Snapshot ist kein gültiges UTF-8-JSON."
    if not isinstance(payload, dict):
        return None, "Snapshot enthält kein JSON-Objekt."
    event_type = payload.get("EventType")
    if event_type is None or event_type == "":
        return None, None
    if not isinstance(event_type, str):
        return None, "EventType ist keine Zeichenfolge."
    return event_type, None


@staff_member_required(login_url=settings.LOGIN_URL)
@require_GET
def temp_snapshots_api(request: HttpRequest) -> JsonResponse:
    """List temporary JSON snapshots or return one selected snapshot."""
    root = settings.HMWZ_SNAPSHOT_TEMP_ROOT.resolve()
    guild_id = request.GET.get("guild_id")
    filename = request.GET.get("filename")
    if guild_id is None and filename is None:
        snapshots: list[dict[str, Any]] = []
        if not root.is_dir():
            return _json_response({"snapshots": snapshots})
        for guild_directory in root.iterdir():
            if not guild_directory.name.isdecimal() or not guild_directory.is_dir():
                continue
            resolved_guild_directory = guild_directory.resolve()
            if not resolved_guild_directory.is_relative_to(root):
                continue
            for path in guild_directory.iterdir():
                if path.suffix.casefold() != ".json" or not path.is_file():
                    continue
                resolved_path = path.resolve()
                if not resolved_path.is_relative_to(resolved_guild_directory):
                    continue
                stat = resolved_path.stat()
                event_type, event_type_error = _snapshot_event_type(resolved_path)
                snapshots.append(
                    {
                        "guild_id": guild_directory.name,
                        "filename": path.name,
                        "event_type": event_type,
                        "event_type_error": event_type_error,
                        "size": stat.st_size,
                        "modified_at": datetime.fromtimestamp(
                            stat.st_mtime,
                            tz=UTC,
                        ).isoformat(),
                    }
                )
        snapshots.sort(key=lambda snapshot: snapshot["modified_at"], reverse=True)
        return _json_response({"snapshots": snapshots})

    if (
        guild_id is None
        or filename is None
        or not guild_id.isascii()
        or not guild_id.isdecimal()
        or not filename
        or Path(filename).name != filename
        or "/" in filename
        or "\\" in filename
        or "\x00" in filename
        or Path(filename).suffix.casefold() != ".json"
    ):
        return _json_response(
            {"message": "Ungültige Snapshot-Auswahl."},
            status=400,
        )

    guild_directory = root / guild_id
    try:
        resolved_guild_directory = guild_directory.resolve(strict=True)
        snapshot_path = (guild_directory / filename).resolve(strict=True)
    except (FileNotFoundError, NotADirectoryError):
        return _json_response({"message": "Snapshot nicht gefunden."}, status=404)
    if (
        not resolved_guild_directory.is_relative_to(root)
        or not snapshot_path.is_relative_to(resolved_guild_directory)
        or not snapshot_path.is_file()
    ):
        return _json_response({"message": "Snapshot nicht gefunden."}, status=404)

    with snapshot_path.open("rb") as snapshot_file:
        content = snapshot_file.read(_MAX_TEMP_SNAPSHOT_BYTES + 1)
    if len(content) > _MAX_TEMP_SNAPSHOT_BYTES:
        return _json_response(
            {"message": "Snapshot ist größer als 10 MiB."},
            status=413,
        )
    try:
        payload = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return _json_response(
            {"message": "Snapshot ist kein gültiges UTF-8-JSON."},
            status=422,
        )
    if not isinstance(payload, dict):
        return _json_response(
            {"message": "Snapshot enthält kein JSON-Objekt."},
            status=422,
        )
    return _json_response({"content": payload})


@staff_member_required(login_url=settings.LOGIN_URL)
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


@staff_member_required(login_url=settings.LOGIN_URL)
@require_POST
def start_backup(request: HttpRequest, kind: str) -> JsonResponse:
    """Queue one full or database backup without blocking a web worker."""
    if not _can_control(request):
        return _json_response(
            {"ok": False, "message": "Keine Berechtigung für diese Aktion."},
            status=403,
        )
    if kind not in BackupJob.Kind.values:
        return _json_response(
            {"ok": False, "message": "Unbekannter Exporttyp."},
            status=400,
        )
    try:
        active_job = (
            BackupJob.objects.filter(
                kind=kind,
                status__in=(BackupJob.Status.QUEUED, BackupJob.Status.RUNNING),
            )
            .order_by("-created_at")
            .first()
        )
    except DatabaseError:
        return _json_response(
            {
                "ok": False,
                "message": "Backup ist nicht verfügbar. Bitte Django-Migrationen ausführen.",
            },
            status=503,
        )
    if active_job is not None:
        return _json_response(
            {
                "ok": True,
                "message": "Ein Export dieses Typs läuft bereits.",
                "job": _backup_summary(active_job),
            }
        )
    try:
        job = BackupJob.objects.create(
            kind=kind,
            user=request.user,
            source_ip=_source_ip(request),
        )
    except IntegrityError:
        active_job = BackupJob.objects.get(
            kind=kind,
            status__in=(BackupJob.Status.QUEUED, BackupJob.Status.RUNNING),
        )
        return _json_response(
            {
                "ok": True,
                "message": "Ein Export dieses Typs läuft bereits.",
                "job": _backup_summary(active_job),
            }
        )
    except DatabaseError:
        return _json_response(
            {
                "ok": False,
                "message": "Backup ist nicht verfügbar. Bitte Django-Migrationen ausführen.",
            },
            status=503,
        )
    return _json_response(
        {
            "ok": True,
            "message": "Export wurde in die Warteschlange gestellt.",
            "job": _backup_summary(job),
        },
        status=202,
    )


def _backup_file_response(job: BackupJob) -> HttpResponse:
    archive = job.archive
    if job.status != BackupJob.Status.COMPLETED or archive is None:
        return HttpResponse(
            "Export ist noch nicht verfügbar.",
            status=409,
            content_type="text/plain; charset=utf-8",
        )
    backup_root = settings.HMWZ_BACKUP_ROOT.resolve()
    try:
        resolved_archive = archive.resolve(strict=True)
    except FileNotFoundError:
        return HttpResponse(
            "Exportdatei ist nicht mehr verfügbar.",
            status=404,
            content_type="text/plain; charset=utf-8",
        )
    if not resolved_archive.is_relative_to(backup_root):
        return HttpResponse(
            "Exportpfad ist nicht erlaubt.",
            status=403,
            content_type="text/plain; charset=utf-8",
        )
    content_type = (
        "application/gzip"
        if resolved_archive.name.endswith(".tar.gz")
        else "application/octet-stream"
    )
    response = FileResponse(
        resolved_archive.open("rb"),
        as_attachment=True,
        filename=resolved_archive.name,
        content_type=content_type,
    )
    response["Content-Length"] = str(resolved_archive.stat().st_size)
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response


@staff_member_required(login_url=settings.LOGIN_URL)
@require_GET
def download_backup_job(request: HttpRequest, job_id: object) -> HttpResponse:
    """Download one completed asynchronous export."""
    return _backup_file_response(get_object_or_404(BackupJob, pk=job_id))


@staff_member_required(login_url=settings.LOGIN_URL)
@require_GET
def download_database(request: HttpRequest) -> HttpResponse:
    """Compatibility route for the latest completed database export."""
    job = BackupJob.objects.filter(
        kind=BackupJob.Kind.DATABASE,
        status=BackupJob.Status.COMPLETED,
    ).first()
    if job is None:
        return HttpResponse(
            "Noch kein Datenbank-Export verfügbar.",
            status=404,
            content_type="text/plain; charset=utf-8",
        )
    return _backup_file_response(job)


@staff_member_required(login_url=settings.LOGIN_URL)
@require_GET
def download_service_backup(request: HttpRequest) -> HttpResponse:
    """Compatibility route for the latest completed full backup."""
    job = BackupJob.objects.filter(
        kind=BackupJob.Kind.FULL,
        status=BackupJob.Status.COMPLETED,
    ).first()
    if job is None:
        return HttpResponse(
            "Noch kein Bot-Backup verfügbar.",
            status=404,
            content_type="text/plain; charset=utf-8",
        )
    return _backup_file_response(job)


@staff_member_required(login_url=settings.LOGIN_URL)
@require_GET
def download_logs(request: HttpRequest) -> HttpResponse:
    """Download the current bot log without blocking on an archive job."""
    log_path: Path = settings.HMWZ_BOT_LOG
    timestamp = timezone.localtime().strftime("%Y%m%d_%H%M%S")
    try:
        if log_path.is_file():
            log_file: Any = log_path.open("rb")
        else:
            _, permission, lines = read_log_lines()
            if permission == "denied":
                return HttpResponse(
                    "Logs sind nicht verfügbar.",
                    status=404,
                    content_type="text/plain; charset=utf-8",
                )
            log_file = io.BytesIO(
                ("\n".join(lines) + "\n").encode("utf-8", errors="replace")
            )
    except OSError as error:
        return HttpResponse(
            f"Logs konnten nicht exportiert werden: {error}",
            status=503,
            content_type="text/plain; charset=utf-8",
        )
    response = FileResponse(
        log_file,
        as_attachment=True,
        filename=f"HmWz_logs_{timestamp}.log",
        content_type="text/plain; charset=utf-8",
    )
    response["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response
