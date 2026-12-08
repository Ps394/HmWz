"""Process queued dashboard backup jobs."""

from __future__ import annotations

import sqlite3
import subprocess
import tarfile
import time
from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from django.db import transaction
from django.utils import timezone

from operations.backups import create_backup
from operations.models import BackupJob


class Command(BaseCommand):
    """Continuously create queued backups outside the web worker."""

    help = "Verarbeitet wartende asynchrone Dashboard-Backups."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--once",
            action="store_true",
            help="Nur einen vorhandenen Job verarbeiten.",
        )
        parser.add_argument(
            "--poll-interval",
            type=float,
            default=2.0,
            help="Wartezeit zwischen leeren Abfragen in Sekunden.",
        )

    def _claim_job(self) -> BackupJob | None:
        with transaction.atomic():
            job = (
                BackupJob.objects.select_for_update(skip_locked=True)
                .filter(status=BackupJob.Status.QUEUED)
                .order_by("created_at")
                .first()
            )
            if job is None:
                return None
            job.status = BackupJob.Status.RUNNING
            job.started_at = timezone.now()
            job.error = ""
            job.save(update_fields=("status", "started_at", "error"))
            return job

    def _process_job(self, job: BackupJob) -> None:
        self.stdout.write(f"Verarbeite Backup {job.id}.")
        try:
            archive_path = create_backup(job.uuid)
        except (
            OSError,
            RuntimeError,
            sqlite3.Error,
            subprocess.SubprocessError,
            tarfile.TarError,
        ) as error:
            job.status = BackupJob.Status.FAILED
            job.error = str(error)
            job.completed_at = timezone.now()
            job.save(update_fields=("status", "error", "completed_at"))
            self.stderr.write(f"Backup {job.id} fehlgeschlagen: {error}")
        else:
            job.status = BackupJob.Status.COMPLETED
            job.archive_path = str(archive_path)
            job.error = ""
            job.completed_at = timezone.now()
            job.save(
                update_fields=(
                    "status",
                    "archive_path",
                    "error",
                    "completed_at",
                )
            )
            self.stdout.write(self.style.SUCCESS(f"Backup {job.id} abgeschlossen."))

    def handle(self, *args: Any, **options: Any) -> None:
        once = bool(options["once"])
        poll_interval = float(options["poll_interval"])
        while True:
            job = self._claim_job()
            if job is not None:
                self._process_job(job)
                if once:
                    return
                continue
            if once:
                return
            time.sleep(poll_interval)
