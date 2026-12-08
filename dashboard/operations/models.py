"""Managed dashboard operation records."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID, uuid4

from django.conf import settings
from django.db import models


class ServiceAction(models.Model):
    """Auditable operation performed against the bot service."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="hmwz_service_actions",
    )
    action = models.CharField(max_length=32)
    service = models.CharField(max_length=128)
    succeeded = models.BooleanField()
    output = models.TextField(blank=True)
    source_ip = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at",)
        permissions = [
            (
                "can_control_bot_service",
                "Kann den HmWz-Botdienst starten, stoppen oder neustarten",
            )
        ]

    def __str__(self) -> str:
        return f"{self.created_at}: {self.action} {self.service}"


class BackupJob(models.Model):
    """Persisted asynchronous backup request and result."""

    class Status(models.TextChoices):
        QUEUED = "queued", "Wartend"
        RUNNING = "running", "Läuft"
        COMPLETED = "completed", "Abgeschlossen"
        FAILED = "failed", "Fehlgeschlagen"

    class Kind(models.TextChoices):
        FULL = "full", "Bot-Backup"
        DATABASE = "database", "Datenbank-Export"

    id = models.UUIDField(primary_key=True, editable=False, default=uuid4)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="hmwz_backup_jobs",
    )
    status = models.CharField(
        max_length=16,
        choices=Status.choices,
        default=Status.QUEUED,
    )
    kind = models.CharField(
        max_length=16,
        choices=Kind.choices,
        default=Kind.FULL,
    )
    archive_path = models.TextField(blank=True)
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    source_ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ("-created_at",)
        constraints = [
            models.UniqueConstraint(
                fields=("kind",),
                condition=models.Q(status__in=("queued", "running")),
                name="one_active_backup_per_kind",
            )
        ]

    def __str__(self) -> str:
        return f"{self.id}: {self.status}"

    @property
    def archive(self) -> Path | None:
        """Return the completed archive path when one is configured."""
        if not self.archive_path:
            return None
        return Path(self.archive_path)

    @property
    def uuid(self) -> UUID:
        """Return the UUID-typed identifier for callers and serializers."""
        return self.id
