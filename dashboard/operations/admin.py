"""Admin views for operational audit records."""

from django.contrib import admin

from .models import ServiceAction


@admin.register(ServiceAction)
class ServiceActionAdmin(admin.ModelAdmin):
    """Expose immutable service audit records."""

    list_display = (
        "created_at",
        "user",
        "action",
        "service",
        "succeeded",
        "source_ip",
    )
    list_filter = ("succeeded", "action", "service")
    search_fields = ("user__username", "service", "output")
    readonly_fields = (
        "user",
        "action",
        "service",
        "succeeded",
        "output",
        "source_ip",
        "created_at",
    )

    def has_add_permission(self, request) -> bool:
        """Prevent manually creating audit records."""
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        """Keep audit records immutable."""
        return False

    def has_delete_permission(self, request, obj=None) -> bool:
        """Keep audit records append-only."""
        return False
