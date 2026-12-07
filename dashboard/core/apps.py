"""Application configuration for managed bot data."""

from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Configure the dashboard's bot-data application."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "HmWz-Daten"
