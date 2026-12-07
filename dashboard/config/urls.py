"""URL configuration for the dashboard."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("operations.urls")),
]

admin.site.site_header = "HmWz Administration"
admin.site.site_title = "HmWz Dashboard"
admin.site.index_title = "Daten und Betrieb"
