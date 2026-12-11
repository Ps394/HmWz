"""Application configuration for managed bot data."""

from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Configure dashboard-owned shared application behavior."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "HmWz-Dashboard"
