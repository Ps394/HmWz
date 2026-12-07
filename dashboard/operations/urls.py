"""URLs for operational dashboard views."""

from django.urls import path

from . import views

app_name = "operations"

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("data/<str:dataset>/", views.data_list, name="data-list"),
    path("service/<str:action>/", views.service_action, name="service-action"),
]
