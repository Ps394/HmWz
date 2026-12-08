"""URLs for operational dashboard views."""

from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "operations"

urlpatterns = [
    path(
        "login/",
        auth_views.LoginView.as_view(template_name="operations/login.html"),
        name="login",
    ),
    path(
        "logout/",
        auth_views.LogoutView.as_view(),
        name="logout",
    ),
    path("", views.dashboard, name="dashboard"),
    path("data/<str:dataset>/", views.data_list, name="data-list"),
    path("service/<str:action>/", views.service_action, name="service-action"),
    path("dashboard_api.php", views.dashboard_api, name="dashboard-api"),
    path(
        "exports/<str:kind>/start/",
        views.start_backup,
        name="start-backup",
    ),
    path(
        "exports/<uuid:job_id>/download/",
        views.download_backup_job,
        name="download-backup-job",
    ),
    path("download_db.php", views.download_database, name="download-database"),
    path(
        "download_service_backup.php",
        views.download_service_backup,
        name="download-service-backup",
    ),
    path("download_logs.php", views.download_logs, name="download-logs"),
]
