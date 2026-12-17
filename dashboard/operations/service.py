"""System monitoring and controlled operations for the dashboard."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import psutil
from django.conf import settings
from django.utils import timezone

ALLOWED_ACTIONS = frozenset({"start", "stop", "restart"})


@dataclass(frozen=True, slots=True)
class CommandResult:
    """Outcome of a fixed system command."""

    succeeded: bool
    output: str


def _run_command(
    arguments: list[str], timeout: int = 30
) -> subprocess.CompletedProcess[str]:
    """Execute a fixed command without invoking a shell."""
    return subprocess.run(
        arguments,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def _command_output(result: subprocess.CompletedProcess[str]) -> str:
    return (result.stdout + result.stderr).strip()


def service_status() -> str:
    """Return the bot service's systemd status."""
    result = _run_command(
        ["systemctl", "is-active", settings.HMWZ_BOT_SERVICE],
        timeout=10,
    )
    return result.stdout.strip() or result.stderr.strip() or "unknown"


def can_control_service() -> bool:
    """Return whether the dashboard can control the configured service."""
    try:
        result = _run_command(
            ["sudo", "-n", "systemctl", "is-active", settings.HMWZ_BOT_SERVICE],
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return result.returncode in {0, 3}


def run_service_action(action: str) -> CommandResult:
    """Run one allow-listed systemd action without exposing a shell."""
    if action not in ALLOWED_ACTIONS:
        return CommandResult(False, "Die angeforderte Aktion ist nicht erlaubt.")
    result = _run_command(
        ["sudo", "-n", "systemctl", action, settings.HMWZ_BOT_SERVICE]
    )
    output = _command_output(result)
    if result.returncode == 0:
        return CommandResult(True, f"{action.upper()} erfolgreich.")
    return CommandResult(False, output or "Befehl fehlgeschlagen.")


def update_bot_code() -> CommandResult:
    """Pull the repository, migrate the bot database and publish assets."""
    project = Path(settings.HMWZ_BOT_PROJECT)
    if not project.is_dir() or not (project / ".git").is_dir():
        return CommandResult(
            False,
            "Bot-Verzeichnis ist nicht als Git-Repo verfügbar.",
        )

    try:
        branch_result = _run_command(
            ["git", "-C", str(project), "rev-parse", "--abbrev-ref", "HEAD"]
        )
        pull_result = _run_command(
            ["git", "-C", str(project), "pull", "--ff-only"],
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as error:
        return CommandResult(False, f"Git-Update fehlgeschlagen: {error}")

    branch = (
        branch_result.stdout.strip()
        if branch_result.returncode == 0 and branch_result.stdout.strip()
        else "unknown"
    )
    output = _command_output(pull_result)
    if pull_result.returncode != 0:
        return CommandResult(False, output or "Git-Update fehlgeschlagen.")

    try:
        migration_result = _run_command(
            [
                "bash",
                str(project / "scripts" / "linux" / "migrate_dashboard_update.bash"),
                sys.executable,
            ],
            timeout=300,
        )
    except (OSError, subprocess.SubprocessError) as error:
        return CommandResult(
            False,
            f"Git-Update erfolgreich, aber Datenbankmigration fehlgeschlagen: {error}",
        )
    if migration_result.returncode != 0:
        return CommandResult(
            False,
            "Git-Update erfolgreich, aber Datenbankmigration fehlgeschlagen: "
            + (_command_output(migration_result) or "Unbekannter Fehler."),
        )

    try:
        static_result = _run_command(
            [
                sys.executable,
                str(project / "dashboard" / "manage.py"),
                "collectstatic",
                "--noinput",
            ],
            timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as error:
        return CommandResult(
            False,
            f"Bot-Update erfolgreich, aber Static-Dateien konnten nicht "
            f"veröffentlicht werden: {error}",
        )
    if static_result.returncode != 0:
        static_output = _command_output(static_result)
        return CommandResult(
            False,
            static_output or "Static-Dateien konnten nicht veröffentlicht werden.",
        )

    return CommandResult(
        True,
        f"Bot-Update auf Branch {branch}: "
        f"{output or 'Update erfolgreich durchgeführt.'} "
        "Datenbank auf aktuellem Alembic-Stand. Dashboard-Assets aktualisiert.",
    )


def read_log_lines(limit: int = 500) -> tuple[str, str, list[str]]:
    """Read the bot log with journalctl as the fallback source."""
    path: Path = settings.HMWZ_BOT_LOG
    try:
        if path.is_file():
            with path.open("r", encoding="utf-8", errors="replace") as log_file:
                return (
                    str(path),
                    "fallback-file",
                    [line.rstrip("\r\n") for line in log_file.readlines()[-limit:]],
                )
    except OSError:
        pass

    try:
        result = _run_command(
            [
                "journalctl",
                "-u",
                settings.HMWZ_BOT_SERVICE,
                "-n",
                str(limit),
                "--no-pager",
                "-o",
                "short-iso",
            ],
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        result = None
    if result is not None:
        output = _command_output(result)
        if output and "insufficient permissions" not in output.lower():
            return "journalctl", "ok", output.splitlines()[-limit:]

    return "unavailable", "denied", ["Logs konnten nicht gelesen werden."]


def _clamp_percent(value: float) -> float:
    return max(0.0, min(100.0, value))


def _format_bytes(value: int) -> str:
    units = ("B", "KB", "MB", "GB", "TB")
    amount = float(value)
    unit_index = 0
    while amount >= 1024.0 and unit_index < len(units) - 1:
        amount /= 1024.0
        unit_index += 1
    return f"{amount:.2f} {units[unit_index]}"


def _read_pi_temperature() -> dict[str, Any]:
    sysfs_path = Path("/sys/class/thermal/thermal_zone0/temp")
    try:
        raw = sysfs_path.read_text(encoding="ascii").strip()
        if raw:
            return {"celsius": round(float(raw) / 1000.0, 1), "source": str(sysfs_path)}
    except (OSError, ValueError):
        pass

    try:
        result = _run_command(["vcgencmd", "measure_temp"], timeout=5)
    except (OSError, subprocess.SubprocessError):
        result = None
    if result is not None and result.returncode == 0:
        match = re.search(r"temp=([0-9]+(?:\.[0-9]+)?)'C", result.stdout)
        if match:
            return {
                "celsius": round(float(match.group(1)), 1),
                "source": "vcgencmd",
            }
    return {"celsius": None, "source": "unavailable"}


def _read_ssd_temperature() -> dict[str, Any]:
    device = "/dev/sda"
    try:
        result = _run_command(
            ["sudo", "-n", "/usr/sbin/smartctl", "-d", "sat", "-A", device],
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        result = None
    if result is not None and result.returncode == 0:
        match = re.search(
            r"^\s*194\s+\S+.*?\s+(\d+)\s+\(",
            result.stdout,
            flags=re.MULTILINE,
        )
        if match:
            celsius = round(float(match.group(1)), 1)
            if celsius >= 65.0:
                state = "hot"
            elif celsius >= 50.0:
                state = "warm"
            else:
                state = "normal"
            return {
                "celsius": celsius,
                "state": state,
                "device": device,
                "available": True,
            }
    return {
        "celsius": None,
        "state": "unknown",
        "device": device,
        "available": False,
    }


def _read_process_ram(pid: int) -> dict[str, Any]:
    try:
        rss_bytes = int(psutil.Process(pid).memory_info().rss)
    except (psutil.Error, OSError):
        return {
            "pid": pid,
            "rss_bytes": None,
            "rss_human": None,
            "available": False,
        }
    return {
        "pid": pid,
        "rss_bytes": rss_bytes,
        "rss_human": _format_bytes(rss_bytes),
        "available": True,
    }


def _read_service_ram() -> dict[str, Any]:
    pid: int | None = None
    try:
        result = _run_command(
            [
                "systemctl",
                "show",
                settings.HMWZ_BOT_SERVICE,
                "--property=MainPID",
            ],
            timeout=10,
        )
        match = re.search(r"MainPID=(\d+)", result.stdout)
        if match:
            pid = int(match.group(1))
    except (OSError, subprocess.SubprocessError):
        pass

    if pid and pid > 0:
        return _read_process_ram(pid)
    return {
        "pid": pid,
        "rss_bytes": None,
        "rss_human": None,
        "available": False,
    }


def _safe_service_status() -> str:
    try:
        return service_status()
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def dashboard_payload() -> dict[str, Any]:
    """Collect the monitoring payload consumed by the dashboard."""
    cpu_percent = _clamp_percent(psutil.cpu_percent(interval=0.2))
    cores = psutil.cpu_count() or 1
    try:
        load_1m = float(psutil.getloadavg()[0])
    except (AttributeError, OSError):
        load_1m = 0.0
    load_percent = _clamp_percent((load_1m / max(cores, 1)) * 100.0)

    memory = psutil.virtual_memory()
    memory_used = max(0, int(memory.total) - int(memory.available))
    disk_path = "/"
    disk = psutil.disk_usage(disk_path)

    temperature = _read_pi_temperature()
    temp_value = temperature["celsius"]
    temp_percent = _clamp_percent(float(temp_value)) if temp_value is not None else 0.0
    if temp_value is None:
        temp_state = "unknown"
    elif temp_value >= 80.0:
        temp_state = "hot"
    elif temp_value >= 65.0:
        temp_state = "warm"
    else:
        temp_state = "normal"

    log_source, log_permission, log_lines = read_log_lines()
    return {
        "timestamp": timezone.localtime().isoformat(),
        "cpu": {
            "percent": round(cpu_percent, 1),
            "total": "1 CPU = 100%",
            "details": (
                f"Load 1m: {load_1m:.2f} (ca. {load_percent:.1f}% von {cores} Core(s))"
            ),
        },
        "ram": {
            "percent": round(
                _clamp_percent((memory_used / int(memory.total)) * 100.0)
                if memory.total
                else 0.0,
                1,
            ),
            "used_bytes": memory_used,
            "total_bytes": int(memory.total),
            "used_human": _format_bytes(memory_used),
            "total_human": _format_bytes(int(memory.total)),
            "available_bytes": int(memory.available),
            "available_human": _format_bytes(int(memory.available)),
        },
        "disk": {
            "percent": round(_clamp_percent(disk.percent), 1),
            "used_bytes": int(disk.used),
            "total_bytes": int(disk.total),
            "used_human": _format_bytes(int(disk.used)),
            "total_human": _format_bytes(int(disk.total)),
            "path": disk_path,
        },
        "temperature": {
            "celsius": temp_value,
            "percent": round(temp_percent, 1),
            "state": temp_state,
            "source": temperature["source"],
        },
        "service": {
            "name": settings.HMWZ_BOT_SERVICE,
            "status": _safe_service_status(),
            "can_control": can_control_service(),
        },
        "ssd_temperature": _read_ssd_temperature(),
        "service_ram": _read_service_ram(),
        "dashboard_ram": _read_process_ram(os.getpid()),
        "logs": {
            "source": log_source,
            "permission": log_permission,
            "lines": log_lines,
        },
    }
