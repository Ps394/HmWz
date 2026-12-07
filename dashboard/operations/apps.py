"""Application configuration for dashboard operations."""

from django.apps import AppConfig


class OperationsConfig(AppConfig):
    """Configure bot service operations and audit logging."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "operations"
    verbose_name = "Betrieb"
