"""Focused tests for controlled dashboard operations."""

from __future__ import annotations

import io
import tarfile
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth.models import Permission
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.test.utils import override_settings

from .models import ServiceAction
from .service import CommandResult, run_service_action


class ServiceActionTests(TestCase):
    """Validate authorization and audit behavior."""

    def setUp(self) -> None:
        """Create a staff user without service-control permission."""
        self.user = get_user_model().objects.create_user(
            username="operator",
            password="temporary-test-password",
            is_staff=True,
        )
        self.client.force_login(self.user)

    def test_non_allowlisted_action_does_not_invoke_systemctl(self) -> None:
        with patch("operations.service.subprocess.run") as command:
            result = run_service_action("remove-all")

        self.assertFalse(result.succeeded)
        command.assert_not_called()

    def test_service_action_requires_explicit_permission(self) -> None:
        response = self.client.post(
            "/service/restart/",
            {},
        )

        self.assertEqual(response.status_code, 403)
        self.assertFalse(ServiceAction.objects.exists())

    @patch("operations.views.dashboard_payload")
    def test_dashboard_api_disables_controls_without_permission(
        self,
        payload_mock,
    ) -> None:
        payload_mock.return_value = {
            "timestamp": "2026-01-01T12:00:00+00:00",
            "service": {
                "name": "discordbot.service",
                "status": "active",
                "can_control": True,
            },
        }

        response = self.client.get("/dashboard_api.php")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["service"]["can_control"])

    @patch("operations.views._service_summary")
    @patch("operations.views.run_service_action")
    def test_dashboard_api_executes_and_audits_permitted_action(
        self,
        action_mock,
        summary_mock,
    ) -> None:
        permission = Permission.objects.get(codename="can_control_bot_service")
        self.user.user_permissions.add(permission)
        action_mock.return_value = CommandResult(True, "START erfolgreich.")
        summary_mock.return_value = {
            "name": "discordbot.service",
            "status": "active",
            "can_control": True,
        }

        response = self.client.post(
            "/dashboard_api.php",
            {"service_action": "start"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ok"])
        action_mock.assert_called_once_with("start")
        audit = ServiceAction.objects.get()
        self.assertEqual((audit.action, audit.succeeded), ("start", True))

    def test_dashboard_omits_adminer(self) -> None:
        response = self.client.get("/")

        self.assertContains(response, "System Dashboard")
        self.assertNotContains(response, "Adminer")
        self.assertContains(response, "Jetzt aktualisieren")


class DownloadTests(TestCase):
    """Validate dashboard download compatibility."""

    def setUp(self) -> None:
        self.user = get_user_model().objects.create_user(
            username="download-operator",
            password="temporary-test-password",
            is_staff=True,
        )
        self.client.force_login(self.user)

    def test_database_download_streams_configured_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "data.db"
            database.write_bytes(b"database-content")

            with override_settings(HMWZ_BOT_DATABASE=database):
                response = self.client.get("/download_db.php")

            content = b"".join(response.streaming_content)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(content, b"database-content")
            self.assertIn("attachment;", response["Content-Disposition"])

    def test_service_backup_contains_project_contents(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / "HmDcBot"
            project.mkdir()
            (project / "marker.txt").write_text("backup", encoding="utf-8")

            with override_settings(HMWZ_BOT_PROJECT=project):
                response = self.client.get("/download_service_backup.php")

            archive_content = b"".join(response.streaming_content)
            with tarfile.open(
                fileobj=io.BytesIO(archive_content), mode="r:gz"
            ) as archive:
                marker = archive.extractfile("./marker.txt")
                self.assertIsNotNone(marker)
                if marker is not None:
                    self.assertEqual(marker.read(), b"backup")
            self.assertEqual(response.status_code, 200)
            self.assertIn("application/gzip", response["Content-Type"])
