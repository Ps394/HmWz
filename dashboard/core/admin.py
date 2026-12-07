"""Django admin registrations supported by the legacy table keys."""

from __future__ import annotations

from django.contrib import admin

from .models import Donation, Server


@admin.register(Server)
class ServerAdmin(admin.ModelAdmin):
    """Administer registered Discord servers."""

    list_display = ("guild", "name", "timezone")
    search_fields = ("name", "guild")
    save_on_top = True


@admin.register(Donation)
class DonationAdmin(admin.ModelAdmin):
    """Administer donation records with their native identity column."""

    list_display = (
        "id",
        "member_name",
        "amount",
        "unit",
        "type_name",
        "cycle",
        "created_at",
    )
    search_fields = ("member", "member_name", "type_name", "guild", "channel")
    list_filter = ("guild", "channel", "type_name", "cycle")
    save_on_top = True
    list_per_page = 50
