"""Asynchronous backup creation for application files and database data."""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import tarfile
import tempfile
from contextlib import closing
from pathlib import Path
from typing import Any
from uuid import UUID

from django.conf import settings
from django.utils import timezone
from sqlalchemy.engine import make_url

from .models import BackupJob

EXCLUDED_NAMES = frozenset(
    {
        ".git",
        ".mypy_cache",
        ".pytest_cache",
        ".ruff_cache",
        ".venv",
        "backups",
        "dashboard-static",
        "data",
        "logs",
        "node_modules",
        "pgadmin4-venv",
        "venv",
        "__pycache__",
    }
)
EXCLUDED_SUFFIXES = (".log", ".pyc", ".pyo")


def _archive_filter(member: tarfile.TarInfo) -> tarfile.TarInfo | None:
    name = Path(member.name).name
    if name in EXCLUDED_NAMES or member.name.endswith(EXCLUDED_SUFFIXES):
        return None
    if name.startswith(".env"):
        return None
    return member


def _git_commit(project: Path) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(project), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    return result.stdout.strip() if result.returncode == 0 else "unknown"


def _create_sqlite_dump(destination: Path) -> dict[str, Any]:
    if settings.HMWZ_BOT_DATABASE_URL:
        source_path = Path(make_url(settings.HMWZ_BOT_DATABASE_URL).database or "")
    else:
        source_path = Path(settings.HMWZ_BOT_DATABASE)
    if not source_path.is_file():
        raise FileNotFoundError("SQLite-Datenbank wurde nicht gefunden.")
    with closing(sqlite3.connect(source_path)) as source:
        with closing(sqlite3.connect(destination)) as target:
            source.backup(target)
    return {
        "engine": "sqlite",
        "file": destination.name,
        "format": "sqlite3",
    }


def _create_postgres_dump(destination: Path) -> dict[str, Any]:
    url = make_url(settings.HMWZ_BOT_DATABASE_URL)
    environment = os.environ.copy()
    if url.password:
        environment["PGPASSWORD"] = url.password
    if url.query.get("sslmode"):
        environment["PGSSLMODE"] = str(url.query["sslmode"])
    command = [
        "pg_dump",
        "--format=custom",
        "--no-owner",
        "--no-privileges",
        f"--file={destination}",
    ]
    for option, key in (
        ("--host", url.host),
        ("--port", url.port),
        ("--username", url.username),
        ("--dbname", url.database),
    ):
        if key:
            command.extend((option, str(key)))
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        env=environment,
        timeout=1800,
        check=False,
    )
    if result.returncode != 0:
        error = (result.stderr or result.stdout).strip()
        raise RuntimeError(
            f"PostgreSQL-Dump fehlgeschlagen: {error or result.returncode}"
        )
    return {
        "engine": "postgresql",
        "file": destination.name,
        "format": "pg_dump-custom",
    }


def _create_database_dump(destination: Path) -> dict[str, Any]:
    backend = _bot_database_backend()
    if backend == "postgresql":
        return _create_postgres_dump(destination)
    if backend == "sqlite":
        return _create_sqlite_dump(destination)
    raise RuntimeError(f"Datenbanktyp {backend!r} wird nicht unterstützt.")


def _bot_database_backend() -> str:
    if settings.HMWZ_BOT_DATABASE_URL:
        return make_url(settings.HMWZ_BOT_DATABASE_URL).get_backend_name()
    return "sqlite"


def _ensure_free_space(path: Path) -> None:
    required = settings.HMWZ_BACKUP_MIN_FREE_MIB * 1024 * 1024
    if shutil.disk_usage(path).free < required:
        raise OSError(
            f"Nicht genügend freier Speicher für ein Backup ({settings.HMWZ_BACKUP_MIN_FREE_MIB} MiB erforderlich)."
        )


def _prune_artifacts(backup_root: Path) -> None:
    artifacts = sorted(
        (
            path
            for pattern in (
                "HmWz_backup_*.tar.gz",
                "HmWz_database_*.dump",
                "HmWz_database_*.sqlite3",
                "HmDcBot_backup_*.tar.gz",
                "HmDcBot_database_*.dump",
                "HmDcBot_database_*.sqlite3",
            )
            for path in backup_root.glob(pattern)
        ),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    for artifact in artifacts[settings.HMWZ_BACKUP_RETENTION :]:
        artifact.unlink(missing_ok=True)


def _create_database_export(job: BackupJob, backup_root: Path) -> Path:
    stamp = timezone.localtime().strftime("%Y%m%d_%H%M%S")
    suffix = "dump" if _bot_database_backend() == "postgresql" else "sqlite3"
    destination = backup_root / (f"HmWz_database_{stamp}_{job.id.hex[:8]}.{suffix}")
    temporary = destination.with_suffix(f"{destination.suffix}.tmp")
    try:
        _create_database_dump(temporary)
        temporary.replace(destination)
    except (OSError, RuntimeError, subprocess.SubprocessError):
        temporary.unlink(missing_ok=True)
        raise
    return destination


def _create_full_backup(job: BackupJob, backup_root: Path) -> Path:
    project: Path = settings.HMWZ_BOT_PROJECT
    if not project.is_dir():
        raise FileNotFoundError("Konfiguriertes Bot-Projekt ist nicht verfügbar.")

    stamp = timezone.localtime().strftime("%Y%m%d_%H%M%S")
    archive_path = backup_root / f"HmWz_backup_{stamp}_{job.id.hex[:8]}.tar.gz"
    temporary_path = archive_path.with_suffix(f"{archive_path.suffix}.tmp")
    with tempfile.TemporaryDirectory(prefix="hmwz-backup-", dir=backup_root) as temp:
        staging = Path(temp)
        database_dir = staging / "database"
        database_dir.mkdir()
        dump_name = (
            "hmwz.dump"
            if _bot_database_backend() == "postgresql"
            else "hmwz.sqlite3"
        )
        database_details = _create_database_dump(database_dir / dump_name)
        dashboard_database = Path(settings.HMWZ_DASHBOARD_DATABASE)
        dashboard_details: dict[str, Any] | None = None
        if dashboard_database.is_file():
            dashboard_copy = database_dir / "dashboard.sqlite3"
            with closing(sqlite3.connect(dashboard_database)) as source:
                with closing(sqlite3.connect(dashboard_copy)) as target:
                    source.backup(target)
            dashboard_details = {
                "engine": "sqlite",
                "file": dashboard_copy.name,
                "format": "sqlite3",
            }
        manifest = {
            "created_at": timezone.localtime().isoformat(),
            "project": project.name,
            "git_commit": _git_commit(project),
            "database": database_details,
            "dashboard_database": dashboard_details,
            "application_excludes": sorted(EXCLUDED_NAMES),
            "logs_included": False,
        }
        manifest_path = staging / "manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        try:
            with tarfile.open(temporary_path, mode="w:gz") as archive:
                for entry in sorted(project.iterdir(), key=lambda path: path.name):
                    if entry.name in EXCLUDED_NAMES:
                        continue
                    archive.add(
                        entry,
                        arcname=f"application/{entry.name}",
                        filter=_archive_filter,
                    )
                archive.add(database_dir, arcname="database")
                archive.add(manifest_path, arcname="manifest.json")
            temporary_path.replace(archive_path)
        except (OSError, tarfile.TarError):
            temporary_path.unlink(missing_ok=True)
            raise

    return archive_path


def create_backup(job_id: UUID) -> Path:
    """Create one complete backup artifact for a persisted job."""
    job = BackupJob.objects.get(pk=job_id)
    backup_root: Path = settings.HMWZ_BACKUP_ROOT
    backup_root.mkdir(parents=True, exist_ok=True)
    _ensure_free_space(backup_root)
    if job.kind == BackupJob.Kind.DATABASE:
        result = _create_database_export(job, backup_root)
    elif job.kind == BackupJob.Kind.FULL:
        result = _create_full_backup(job, backup_root)
    else:
        raise RuntimeError(f"Unbekannter Backup-Typ: {job.kind}")
    _prune_artifacts(backup_root)
    return result
