"""Managed dashboard operation records."""

from __future__ import annotations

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
