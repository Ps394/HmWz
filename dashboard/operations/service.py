"""Controlled systemd access for the dashboard."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings

ALLOWED_ACTIONS = frozenset({"start", "stop", "restart"})


@dataclass(frozen=True, slots=True)
class CommandResult:
    """Outcome of a fixed system command."""

    succeeded: bool
    output: str


def service_status() -> str:
    """Return the bot service's systemd status."""
    result = subprocess.run(
        ["systemctl", "is-active", settings.HMWZ_BOT_SERVICE],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    return result.stdout.strip() or result.stderr.strip() or "unknown"


def run_service_action(action: str) -> CommandResult:
    """Run one allow-listed systemd action without exposing a shell."""
    if action not in ALLOWED_ACTIONS:
        return CommandResult(False, "Die angeforderte Aktion ist nicht erlaubt.")
    result = subprocess.run(
        [
            "sudo",
            "-n",
            "systemctl",
            action,
            settings.HMWZ_BOT_SERVICE,
        ],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    output = (result.stdout + result.stderr).strip()
    return CommandResult(result.returncode == 0, output or action)


def read_log_lines(limit: int = 300) -> tuple[str, list[str]]:
    """Read bounded bot logs from the configured file."""
    path: Path = settings.HMWZ_BOT_LOG
    if not path.exists():
        return str(path), ["Die konfigurierte Logdatei ist nicht verfügbar."]
    if not path.is_file():
        return str(path), ["Der konfigurierte Logpfad ist keine Datei."]
    try:
        with path.open("r", encoding="utf-8", errors="replace") as log_file:
            return str(path), list(log_file.readlines()[-limit:])
    except OSError as error:
        return str(path), [f"Logdatei kann nicht gelesen werden: {error}"]
