"""URLs for operational dashboard views."""

from django.urls import path

from . import views

app_name = "operations"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("data/<str:dataset>/", views.data_list, name="data-list"),
    path("service/<str:action>/", views.service_action, name="service-action"),
    path("dashboard_api.php", views.dashboard_api, name="dashboard-api"),
    path("download_db.php", views.download_database, name="download-database"),
    path(
        "download_service_backup.php",
        views.download_service_backup,
        name="download-service-backup",
    ),
]
