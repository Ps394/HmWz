"""Focused tests for the operational dashboard."""

from __future__ import annotations

import os
import sqlite3
import subprocess
import tarfile
import tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.db import ProgrammingError
from django.test import TestCase
from django.test.utils import override_settings

from .backups import create_backup
from .models import BackupJob, ServiceAction
from .service import CommandResult, run_service_action, update_bot_code


class ServiceActionTests(TestCase):
    """Validate dashboard controls and authorization."""

    def setUp(self) -> None:
        self.user = get_user_model().objects.create_user(
            username="operator",
            password="temporary-test-password",
            is_staff=True,
        )
        self.client.force_login(self.user)

    def _allow_service_control(self) -> None:
        permission = Permission.objects.get(codename="can_control_bot_service")
        self.user.user_permissions.add(permission)

    def test_non_allowlisted_action_does_not_invoke_systemctl(self) -> None:
        with patch("operations.service.subprocess.run") as command:
            result = run_service_action("remove-all")

        self.assertFalse(result.succeeded)
        command.assert_not_called()

    @override_settings(HMWZ_BOT_PROJECT="/tmp/hmwz-test")
    @patch("operations.service.Path.is_dir", return_value=True)
    @patch("operations.service._run_command")
    def test_update_bot_code_publishes_static_assets(
        self,
        command_mock,
        _is_dir_mock,
    ) -> None:
        command_mock.side_effect = [
            subprocess.CompletedProcess([], 0, stdout="main\n", stderr=""),
            subprocess.CompletedProcess(
                [],
                0,
                stdout="Already up to date.\n",
                stderr="",
            ),
            subprocess.CompletedProcess(
                [],
                0,
                stdout="Database upgraded.\n",
                stderr="",
            ),
            subprocess.CompletedProcess(
                [],
                0,
                stdout="3 static files copied.\n",
                stderr="",
            ),
        ]

        result = update_bot_code()

        self.assertTrue(result.succeeded)
        self.assertIn("Datenbank", result.output)
        self.assertIn("Dashboard-Assets aktualisiert", result.output)
        migration_command = command_mock.call_args_list[2].args[0]
        self.assertIn("migrate_dashboard_update.bash", migration_command[1])
        static_command = command_mock.call_args_list[3].args[0]
        self.assertIn("collectstatic", static_command)
        self.assertIn("--noinput", static_command)

    @override_settings(HMWZ_BOT_PROJECT="/tmp/hmwz-test")
    @patch("operations.service.Path.is_dir", return_value=True)
    @patch("operations.service._run_command")
    def test_update_bot_code_reports_static_publish_failure(
        self,
        command_mock,
        _is_dir_mock,
    ) -> None:
        command_mock.side_effect = [
            subprocess.CompletedProcess([], 0, stdout="main\n", stderr=""),
            subprocess.CompletedProcess([], 0, stdout="Updated.\n", stderr=""),
            subprocess.CompletedProcess([], 0, stdout="", stderr=""),
            subprocess.CompletedProcess(
                [],
                1,
                stdout="",
                stderr="Permission denied.",
            ),
        ]

        result = update_bot_code()

        self.assertFalse(result.succeeded)
        self.assertIn("Permission denied", result.output)

    @override_settings(HMWZ_BOT_PROJECT="/tmp/hmwz-test")
    @patch("operations.service.Path.is_dir", return_value=True)
    @patch("operations.service._run_command")
    def test_update_bot_code_stops_when_migration_fails(
        self,
        command_mock,
        _is_dir_mock,
    ) -> None:
        command_mock.side_effect = [
            subprocess.CompletedProcess([], 0, stdout="main\n", stderr=""),
            subprocess.CompletedProcess([], 0, stdout="Updated.\n", stderr=""),
            subprocess.CompletedProcess([], 1, stdout="", stderr="Migration failed"),
        ]

        result = update_bot_code()

        self.assertFalse(result.succeeded)
        self.assertIn("Migration failed", result.output)
        self.assertIn("Git", result.output)
        self.assertEqual(command_mock.call_count, 3)

    @override_settings(HMWZ_BOT_PROJECT="/tmp/hmwz-test")
    @patch("operations.service.Path.is_dir", return_value=True)
    @patch("operations.service._run_command")
    def test_update_bot_code_skips_migration_after_pull_failure(
        self,
        command_mock,
        _is_dir_mock,
    ) -> None:
        command_mock.side_effect = [
            subprocess.CompletedProcess([], 0, stdout="main\n", stderr=""),
            subprocess.CompletedProcess([], 1, stdout="", stderr="Pull failed"),
        ]

        result = update_bot_code()

        self.assertFalse(result.succeeded)
        self.assertEqual(command_mock.call_count, 2)

    def test_service_action_requires_explicit_permission(self) -> None:
        response = self.client.post("/service/restart/", {})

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
                "name": "hmwz.service",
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
        self._allow_service_control()
        action_mock.return_value = CommandResult(True, "RESTART erfolgreich.")
        summary_mock.return_value = {
            "name": "hmwz.service",
            "status": "active",
            "can_control": True,
        }

        response = self.client.post(
            "/dashboard_api.php",
            {"service_action": "restart"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ok"])
        action_mock.assert_called_once_with("restart")
        audit = ServiceAction.objects.get()
        self.assertEqual((audit.action, audit.succeeded), ("restart", True))

    def test_dashboard_contains_restructured_controls_and_metrics(self) -> None:
        response = self.client.get("/")

        self.assertContains(response, "<h1>HmWz</h1>", html=True)
        self.assertNotContains(response, "Adminer")
        self.assertContains(response, "Service neustarten")
        self.assertContains(response, "Bot Backup")
        self.assertContains(response, "DB Export")
        self.assertContains(response, "Log Export")
        self.assertContains(response, "Abmelden")
        self.assertContains(response, 'id="backupProgress"')
        self.assertContains(response, "/static/hmwz.png")
        self.assertContains(response, "<style>")
        self.assertContains(response, "--accent: #6eeeff;")
        self.assertContains(response, "Dashboard")
        self.assertContains(response, "SSD Temperatur")
        self.assertContains(response, "TempSnapshots")
        self.assertContains(response, 'id="snapshotJson"')

    def test_dashboard_includes_full_width_snapshot_styles(self) -> None:
        response = self.client.get("/")

        self.assertContains(response, ".snapshots {\n  grid-column: span 12;\n}")
        self.assertContains(response, ".snapshot-gallery {")
        self.assertContains(response, ".json-key {")

    def test_temp_snapshots_api_lists_and_reads_json_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            guild_directory = root / "123456"
            guild_directory.mkdir()
            (guild_directory / "snapshot.json").write_text(
                '{"members": [{"id": 1}]}',
                encoding="utf-8",
            )
            (guild_directory / "notes.txt").write_text("not JSON", encoding="utf-8")
            (root / "root.json").write_text("{}", encoding="utf-8")
            with override_settings(HMWZ_SNAPSHOT_TEMP_ROOT=root):
                listing = self.client.get("/temp_snapshots_api.php")
                content = self.client.get(
                    "/temp_snapshots_api.php",
                    {"guild_id": "123456", "filename": "snapshot.json"},
                )

        self.assertEqual(listing.status_code, 200)
        self.assertEqual(
            [item["filename"] for item in listing.json()["snapshots"]],
            ["snapshot.json"],
        )
        self.assertEqual(content.status_code, 200)
        self.assertEqual(content.json()["content"], {"members": [{"id": 1}]})

    def test_temp_snapshots_api_rejects_path_traversal(self) -> None:
        response = self.client.get(
            "/temp_snapshots_api.php",
            {"guild_id": "123456", "filename": "../snapshot.json"},
        )

        self.assertEqual(response.status_code, 400)

    def test_temp_snapshots_api_reports_event_types_and_unreadable_json(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            guild_directory = root / "123456"
            guild_directory.mkdir()
            files = {
                "event.json": '{"EventType": "QuantumStarBaseDestroyed"}',
                "other.json": '{"EventType": "QuantumStarFlareupSchedule"}',
                "missing.json": '{"type": "registration"}',
                "invalid.json": "{invalid",
                "wrong_type.json": '{"EventType": 42}',
            }
            for name, content in files.items():
                (guild_directory / name).write_text(content, encoding="utf-8")
            (guild_directory / "large.json").write_bytes(b" " * (10 * 1024 * 1024 + 1))
            with override_settings(HMWZ_SNAPSHOT_TEMP_ROOT=root):
                response = self.client.get("/temp_snapshots_api.php")

        self.assertEqual(response.status_code, 200)
        snapshots = {item["filename"]: item for item in response.json()["snapshots"]}
        self.assertEqual(
            snapshots["event.json"]["event_type"], "QuantumStarBaseDestroyed"
        )
        self.assertEqual(
            snapshots["other.json"]["event_type"], "QuantumStarFlareupSchedule"
        )
        self.assertIsNone(snapshots["missing.json"]["event_type"])
        self.assertIsNone(snapshots["missing.json"]["event_type_error"])
        self.assertIsNone(snapshots["invalid.json"]["event_type"])
        self.assertIn("gültiges", snapshots["invalid.json"]["event_type_error"])
        self.assertIn("10 MiB", snapshots["large.json"]["event_type_error"])
        self.assertIn("Zeichenfolge", snapshots["wrong_type.json"]["event_type_error"])

    def test_temp_snapshots_api_reports_invalid_json(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            guild_directory = root / "123456"
            guild_directory.mkdir()
            (guild_directory / "broken.json").write_text(
                "{not json",
                encoding="utf-8",
            )
            with override_settings(HMWZ_SNAPSHOT_TEMP_ROOT=root):
                response = self.client.get(
                    "/temp_snapshots_api.php",
                    {"guild_id": "123456", "filename": "broken.json"},
                )

        self.assertEqual(response.status_code, 422)
        self.assertIn("gültiges", response.json()["message"])

    def test_temp_snapshots_api_requires_staff_login(self) -> None:
        self.client.logout()

        response = self.client.get("/temp_snapshots_api.php")

        self.assertRedirects(
            response,
            "/login/?next=/temp_snapshots_api.php",
        )

    @patch("operations.views.dashboard_payload")
    def test_dashboard_keeps_exports_enabled_without_systemd_control(
        self,
        payload_mock,
    ) -> None:
        self._allow_service_control()
        payload_mock.return_value = {
            "timestamp": "2026-01-01T12:00:00+00:00",
            "service": {
                "name": "hmwz.service",
                "status": "unknown",
                "can_control": False,
            },
        }

        response = self.client.get("/dashboard_api.php")

        self.assertFalse(response.json()["service"]["can_control"])
        self.assertTrue(response.json()["can_maintain"])

    def test_dashboard_logout_ends_session(self) -> None:
        response = self.client.post("/logout/")

        self.assertRedirects(response, "/login/")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_anonymous_dashboard_redirects_to_styled_login(self) -> None:
        self.client.logout()

        redirect_response = self.client.get("/")
        login_response = self.client.get("/login/")

        self.assertRedirects(redirect_response, "/login/?next=/")
        self.assertContains(login_response, "Dashboard Anmeldung")
        self.assertContains(login_response, 'class="login-card"')
        self.assertContains(login_response, "/static/hmwz.png")
        self.assertContains(login_response, "<style>")
        self.assertContains(login_response, "--accent: #6eeeff;")

    def test_dashboard_has_no_bot_database_data_endpoint(self) -> None:
        response = self.client.get("/data/registrations/")

        self.assertEqual(response.status_code, 404)

    @override_settings(HMWZ_ADMINER_ENABLED=True, HMWZ_ADMINER_URL="/adminer/")
    def test_superuser_dashboard_links_adminer(self) -> None:
        self.user.is_superuser = True
        self.user.save(update_fields=("is_superuser",))

        response = self.client.get("/")

        self.assertContains(response, 'href="/adminer/"')
        self.assertContains(response, "Adminer")

    @override_settings(HMWZ_ADMINER_ENABLED=True, HMWZ_ADMINER_URL="/adminer/")
    def test_adminer_link_is_hidden_from_regular_staff(self) -> None:
        response = self.client.get("/")

        self.assertNotContains(response, 'href="/adminer/"')

    @patch(
        "operations.views.BackupJob.objects.filter",
        side_effect=ProgrammingError('relation "operations_backupjob" does not exist'),
    )
    @patch("operations.views.dashboard_payload")
    def test_dashboard_api_survives_missing_backup_migration(
        self,
        payload_mock,
        _filter_mock,
    ) -> None:
        payload_mock.return_value = {
            "timestamp": "2026-01-01T12:00:00+00:00",
            "service": {
                "name": "hmwz.service",
                "status": "active",
                "can_control": True,
            },
        }

        response = self.client.get("/dashboard_api.php")

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.json()["exports"]["full"])
        self.assertIn("nicht verfügbar", response.json()["export_error"])


class BackupTests(TestCase):
    """Validate asynchronous backup creation and downloads."""

    def setUp(self) -> None:
        self.user = get_user_model().objects.create_user(
            username="backup-operator",
            password="temporary-test-password",
            is_staff=True,
        )
        self.client.force_login(self.user)
        permission = Permission.objects.get(codename="can_control_bot_service")
        self.user.user_permissions.add(permission)

    def test_start_backup_queues_job_and_prevents_duplicates(self) -> None:
        response = self.client.post("/exports/full/start/")
        duplicate = self.client.post("/exports/full/start/")

        self.assertEqual(response.status_code, 202)
        self.assertEqual(duplicate.status_code, 200)
        self.assertEqual(BackupJob.objects.filter(kind=BackupJob.Kind.FULL).count(), 1)
        self.assertEqual(BackupJob.objects.get().status, BackupJob.Status.QUEUED)

    def test_start_backup_requires_control_permission(self) -> None:
        self.user.user_permissions.clear()

        response = self.client.post("/exports/full/start/")

        self.assertEqual(response.status_code, 403)
        self.assertFalse(BackupJob.objects.exists())

    @patch(
        "operations.views.BackupJob.objects.filter",
        side_effect=ProgrammingError('relation "operations_backupjob" does not exist'),
    )
    def test_start_backup_reports_missing_migration(
        self,
        _filter_mock,
    ) -> None:
        response = self.client.post("/exports/full/start/")

        self.assertEqual(response.status_code, 503)
        self.assertIn("Migrationen", response.json()["message"])

    def test_completed_backup_is_streamed_as_attachment(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / "HmWz_backup.tar.gz"
            archive.write_bytes(b"backup-content")
            job = BackupJob.objects.create(
                kind=BackupJob.Kind.FULL,
                status=BackupJob.Status.COMPLETED,
                archive_path=str(archive),
                user=self.user,
            )

            with override_settings(HMWZ_BACKUP_ROOT=root):
                response = self.client.get(f"/exports/{job.id}/download/")

            content = b"".join(response.streaming_content)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(content, b"backup-content")
            self.assertIn("attachment;", response["Content-Disposition"])

    @patch("operations.backups._create_database_dump")
    def test_full_backup_separates_database_and_excludes_runtime_files(
        self,
        dump_mock,
    ) -> None:
        def write_dump(destination: Path) -> dict[str, str]:
            destination.write_bytes(b"database")
            return {
                "engine": "sqlite",
                "file": destination.name,
                "format": "sqlite3",
            }

        dump_mock.side_effect = write_dump
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "project"
            backup_root = root / "backups"
            project.mkdir()
            (project / "src").mkdir()
            (project / "src" / "bot.py").write_text("bot", encoding="utf-8")
            (project / ".git").mkdir()
            (project / "venv").mkdir()
            (project / "pgadmin4-venv").mkdir()
            (project / "logs").mkdir()
            (project / "logs" / "bot.log").write_text("secret", encoding="utf-8")
            dashboard_database = root / "dashboard.sqlite3"
            with closing(sqlite3.connect(dashboard_database)) as database:
                database.execute("CREATE TABLE example (value TEXT)")
            job = BackupJob.objects.create(
                kind=BackupJob.Kind.FULL,
                user=self.user,
            )

            with override_settings(
                HMWZ_BOT_PROJECT=project,
                HMWZ_DASHBOARD_DATABASE=dashboard_database,
                HMWZ_BACKUP_ROOT=backup_root,
                HMWZ_BACKUP_MIN_FREE_MIB=0,
            ):
                archive_path = create_backup(job.uuid)

            with tarfile.open(archive_path, mode="r:gz") as archive:
                names = archive.getnames()
            self.assertIn("application/src/bot.py", names)
            self.assertIn("database/hmwz.sqlite3", names)
            self.assertIn("database/dashboard.sqlite3", names)
            self.assertIn("manifest.json", names)
            self.assertFalse(any("/.git/" in name for name in names))
            self.assertFalse(any("/venv/" in name for name in names))
            self.assertFalse(any("pgadmin4-venv" in name for name in names))
            self.assertFalse(any("/logs/" in name for name in names))

    def test_database_export_contains_sqlite_schema_and_data(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "source.sqlite3"
            with closing(sqlite3.connect(source)) as database:
                database.execute("CREATE TABLE example (value TEXT NOT NULL)")
                database.execute("INSERT INTO example VALUES (?)", ("content",))
                database.commit()
            job = BackupJob.objects.create(
                kind=BackupJob.Kind.DATABASE,
                user=self.user,
            )

            with override_settings(
                HMWZ_BOT_DATABASE=source,
                HMWZ_BACKUP_ROOT=root / "backups",
                HMWZ_BACKUP_MIN_FREE_MIB=0,
            ):
                export_path = create_backup(job.uuid)

            with closing(sqlite3.connect(export_path)) as database:
                values = database.execute("SELECT value FROM example").fetchall()
            self.assertEqual(values, [("content",)])

    @patch("operations.backups.subprocess.run")
    def test_postgres_backup_uses_bot_url_not_django_database(
        self, run_mock
    ) -> None:
        run_mock.return_value = type(
            "Result",
            (),
            {"returncode": 0, "stderr": "", "stdout": ""},
        )()
        destination = Path(tempfile.gettempdir()) / "hmwz-test-postgres.dump"

        from .backups import _create_postgres_dump

        with override_settings(
            HMWZ_BOT_DATABASE_URL=(
                "postgresql+psycopg://backup:test@db.example:5433/hmwz"
            )
        ):
            details = _create_postgres_dump(destination)

        self.assertEqual(details["engine"], "postgresql")
        command = run_mock.call_args.args[0]
        self.assertIn("--host", command)
        self.assertIn("db.example", command)
        self.assertIn("--username", command)
        self.assertIn("backup", command)
        self.assertEqual(run_mock.call_args.kwargs["env"]["PGPASSWORD"], "test")

    def test_dashboard_database_ignores_bot_database_url(self) -> None:
        from config.settings import database_settings

        with patch.dict(
            os.environ,
            {
                "HMWZ_DATABASE_URL": (
                    "postgresql+psycopg://bot:secret@db.example/hmwz"
                ),
                "HMWZ_DASHBOARD_DATABASE": "/tmp/hmwz-dashboard.sqlite3",
            },
            clear=True,
        ):
            database = database_settings()

        self.assertEqual(database["ENGINE"], "django.db.backends.sqlite3")
        self.assertEqual(
            database["NAME"], Path("/tmp/hmwz-dashboard.sqlite3").resolve()
        )

    def test_worker_marks_job_completed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            artifact = Path(directory) / "backup.dump"
            artifact.write_bytes(b"backup")
            job = BackupJob.objects.create(
                kind=BackupJob.Kind.DATABASE,
                user=self.user,
            )

            with patch(
                "operations.management.commands.process_backups.create_backup",
                return_value=artifact,
            ):
                call_command("process_backups", once=True)

            job.refresh_from_db()
            self.assertEqual(job.status, BackupJob.Status.COMPLETED)
            self.assertEqual(Path(job.archive_path), artifact)


class LogDownloadTests(TestCase):
    """Validate the separate operational log export."""

    def setUp(self) -> None:
        self.user = get_user_model().objects.create_user(
            username="log-operator",
            password="temporary-test-password",
            is_staff=True,
        )
        self.client.force_login(self.user)

    def test_log_download_streams_current_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory) / "bot.log"
            log_path.write_bytes(b"log-content")

            with override_settings(HMWZ_BOT_LOG=log_path):
                response = self.client.get("/download_logs.php")

            content = b"".join(response.streaming_content)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(content, b"log-content")
            self.assertIn("HmWz_logs_", response["Content-Disposition"])
