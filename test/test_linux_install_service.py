from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


@pytest.mark.parametrize("instance", ["production", "test"])
@pytest.mark.skipif(
    os.name == "nt" or shutil.which("bash") is None, reason="Requires native Bash"
)
def test_token_installer_creates_api_token_placeholder(
    tmp_path: Path, instance: str
) -> None:
    script = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "linux"
        / "configure_token.bash"
    )
    home = tmp_path / "home"
    env = os.environ.copy()
    env.update(HOME=str(home), HMWZ_INSTANCE=instance)

    installation = subprocess.run(
        ["bash", str(script)],
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
    )

    assert installation.returncode == 0, installation.stderr
    config_dir = home / ".config" / "hmwz"
    if instance != "production":
        config_dir /= instance
    config = (config_dir / "config").read_text()
    assert "HMWZ_API_TOKEN=HmWz-Token\n" in config
    assert (config_dir / "config").stat().st_mode & 0o777 == 0o600


@pytest.mark.skipif(
    os.name == "nt" or shutil.which("bash") is None, reason="Requires native Bash"
)
def test_service_config_reads_legacy_hsbot_location(tmp_path: Path) -> None:
    script = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "linux"
        / "service_config.bash"
    )
    config_dir = tmp_path / "hsbot"
    config_dir.mkdir()
    (config_dir / "service_name").write_text("discordbot.service\n")
    env = os.environ.copy()
    env.update(
        HOME=str(tmp_path),
        XDG_CONFIG_HOME=str(tmp_path),
        HMWZ_INSTANCE="production",
    )
    env.pop("HMWZ_SERVICE_NAME", None)

    result = subprocess.run(
        [
            "bash",
            "-c",
            'source "$1"; hmwz_resolve_service_name',
            "bash",
            str(script),
        ],
        env=env,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == "discordbot.service\n"


def test_dashboard_installer_uses_adminer_and_isolated_database() -> None:
    installer = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "linux"
        / "install_dashboard.bash"
    ).read_text(encoding="utf-8")
    postgresql = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "linux"
        / "install_postgresql.bash"
    ).read_text(encoding="utf-8")

    assert "install_adminer.bash" in installer
    assert "HMWZ_DASHBOARD_DATABASE" in installer
    assert "EnvironmentFile=$backup_environment_file" in installer
    assert "ProxyPass /api/ http://127.0.0.1:$api_port/" in installer
    assert "ProxyPassReverse /api/ http://127.0.0.1:$api_port/" in installer
    assert "install_pgadmin" not in installer
    assert "HMWZ_DB_DASHBOARD_ROLE" not in postgresql
    assert "ON ALL TABLES IN SCHEMA public TO $backup_role" in postgresql


def test_postgresql_installer_applies_schema_with_migration_role() -> None:
    installer = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "linux"
        / "install_postgresql.bash"
    ).read_text(encoding="utf-8")
    orchestrator = (
        Path(__file__).resolve().parents[1] / "scripts" / "linux" / "install.bash"
    ).read_text(encoding="utf-8")

    assert "venv/bin/python -m alembic upgrade head" in installer
    assert 'HMWZ_DATABASE_URL="postgresql://${migrate_role}:' in installer
    assert "GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES" in installer
    assert 'HMWZ_SKIP_INITIAL_SCHEMA="$migrate_after_install"' in orchestrator


def test_adminer_requires_web_login_for_sqlite() -> None:
    installer = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "linux"
        / "install_adminer.bash"
    ).read_text(encoding="utf-8")

    assert '$_POST["auth"]["driver"]' in installer
    assert 'if (\\$driver !== "sqlite")' in installer
    assert 'hash("sha256", (string) \\$password)' in installer
    assert "HMWZ_ADMINER_PASSWORD_HASH" in installer
    assert r"extends \\Adminer\\Adminer" in installer
    assert "HMWZ_ADMINER_PG_SERVER" in installer
    assert "parent::credentials()" in installer


def test_dashboard_installer_creates_noninteractive_superuser() -> None:
    installer = (
        Path(__file__).resolve().parents[1]
        / "scripts"
        / "linux"
        / "install_dashboard.bash"
    ).read_text(encoding="utf-8")

    assert (
        "HMWZ_DASHBOARD_ADMIN_USER:-${DJANGO_SUPERUSER_USERNAME:-admin}"
        in installer
    )
    assert "createsuperuser --noinput" in installer
    assert 'DJANGO_SUPERUSER_PASSWORD="$dashboard_admin_password"' in installer
    assert "dashboard_admin_generated_password=1" in installer
    assert 'HMWZ_ADMINER_USERNAME="$dashboard_admin_user"' in installer
    assert 'HMWZ_ADMINER_PASSWORD="$dashboard_admin_password"' in installer


@pytest.mark.skipif(
    os.name == "nt" or shutil.which("bash") is None, reason="Requires native Bash"
)
@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("localhost,127.0.0.1", "localhost,127.0.0.1"),
        (
            " https://dashboard.example/ , http://localhost:8080 ",
            "dashboard.example,localhost",
        ),
    ],
)
def test_normalize_host_list(source: str, expected: str) -> None:
    script = (
        Path(__file__).resolve().parents[1] / "scripts" / "linux" / "common.bash"
    )
    result = subprocess.run(
        [
            "bash",
            "-c",
            'source "$1"; hmwz_normalize_host_list "$2"',
            "bash",
            str(script),
            source,
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == expected


@pytest.mark.skipif(
    os.name == "nt" or shutil.which("bash") is None, reason="Requires native Bash"
)
def test_http_origins_are_generated_from_hosts() -> None:
    script = (
        Path(__file__).resolve().parents[1] / "scripts" / "linux" / "common.bash"
    )
    result = subprocess.run(
        [
            "bash",
            "-c",
            'source "$1"; hmwz_url_origin_list "localhost,dashboard.local"',
            "bash",
            str(script),
        ],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == "http://localhost,http://dashboard.local"


@pytest.mark.skipif(
    shutil.which("bash") is None or shutil.which("systemd-analyze") is None,
    reason="Requires Bash and systemd-analyze",
)
@pytest.mark.parametrize(
    "directory", ["bot", "bot with spaces", "bot%specifier", "bot\npath", "bot\rpath"]
)
@pytest.mark.parametrize("with_token_file", [False, True])
@pytest.mark.parametrize("with_database_file", [False, True])
@pytest.mark.parametrize("instance", ["production", "test"])
def test_generated_systemd_unit(
    tmp_path: Path,
    directory: str,
    with_token_file: bool,
    with_database_file: bool,
    instance: str,
) -> None:
    project = tmp_path / directory
    scripts = project / "scripts" / "linux"
    scripts.mkdir(parents=True)
    source = Path(__file__).resolve().parents[1] / "scripts" / "linux"
    for name in ("common.bash", "install_service.bash", "service_config.bash"):
        shutil.copy2(source / name, scripts / name)
    python = project / "venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.symlink_to(sys.executable)
    (project / "src").mkdir()
    (project / "src" / "bot.py").touch()

    commands = tmp_path / "commands"
    commands.mkdir()
    unit_file = tmp_path / "hmwz.service"
    for name, content in {
        "id": (
            '#!/bin/bash\ncase "$1" in\n'
            "  -u) echo 1000;;\n"
            "  -un|-gn) echo nobody;;\n"
            "  *) exit 1;;\nesac\n"
        ),
        "systemctl": "#!/bin/bash\nexit 0\n",
        "sudo": (
            '#!/bin/bash\nif [[ "$1" == install ]]; then\n'
            '  exec /usr/bin/install -m 0644 "$4" "$TEST_UNIT_FILE"\n'
            "fi\n"
            'exec "$@"\n'
        ),
    }.items():
        command = commands / name
        command.write_text(content)
        command.chmod(0o755)

    env = os.environ.copy()
    env.update(
        PATH=f"{commands}:{env['PATH']}",
        HOME=str(tmp_path / "home"),
        XDG_CONFIG_HOME=str(tmp_path / "config"),
        HMWZ_INSTANCE=instance,
        TEST_UNIT_FILE=str(unit_file),
    )
    env.pop("HMWZ_TOKEN_FILE", None)
    env.pop("HMWZ_DATABASE_ENV_FILE", None)
    env["HMWZ_SERVICE_NAME"] = "hmwz" if instance == "production" else "test-bot"
    token_file = project / "token file.env"
    if with_token_file:
        token_file.write_text("WZ_BOT_TOKEN=test\n")
        env["HMWZ_TOKEN_FILE"] = str(token_file)
    database_file = project / "database file.env"
    if with_database_file:
        database_file.write_text("HMWZ_DATABASE_URL=postgresql://test\n")
        env["HMWZ_DATABASE_ENV_FILE"] = str(database_file)

    installation = subprocess.run(
        ["bash", str(scripts / "install_service.bash")],
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
    )
    if "\n" in directory or "\r" in directory:
        assert installation.returncode != 0
        assert "must not contain line breaks" in installation.stderr
        assert not unit_file.exists()
        return
    assert installation.returncode == 0, installation.stderr
    unit = unit_file.read_text()
    assert f"WorkingDirectory={str(project).replace('%', '%%')}\n" in unit
    if with_token_file:
        assert f"EnvironmentFile={str(token_file).replace('%', '%%')}\n" in unit
    elif not with_database_file:
        assert "EnvironmentFile=" not in unit
    if with_database_file:
        assert f"EnvironmentFile={str(database_file).replace('%', '%%')}\n" in unit
    result = subprocess.run(
        ["systemd-analyze", "verify", str(unit_file)],
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "not absolute" not in result.stderr
