#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
source "$SCRIPT_DIR/common.bash"

hmwz_require_non_root
hmwz_require_commands sudo systemctl

instance="$(hmwz_instance_name)"
env_dir="$(hmwz_instance_env_dir)"
environment_file="${HMWZ_PGADMIN_ENV_FILE:-$env_dir/pgadmin.env}"
venv_dir="$PROJECT_DIR/pgadmin4-venv"
pgadmin_service="${HMWZ_PGADMIN_SERVICE:-hmwz-pgadmin}"
pgadmin_port="${HMWZ_PGADMIN_PORT:-5050}"
database_url="${PGADMIN_SETUP_DATABASE_URL:-${HMWZ_MIGRATION_DATABASE_URL:-}}"
if [ "$instance" != production ]; then
    pgadmin_service="${HMWZ_PGADMIN_SERVICE:-${instance}-pgadmin}"
    if [[ -z "${HMWZ_PGADMIN_PORT:-}" ]]; then
        pgadmin_port="$(
            python3 - "$instance" <<'PY'
import hashlib
import sys

print(5200 + int(hashlib.sha256(sys.argv[1].encode()).hexdigest()[:8], 16) % 800)
PY
        )"
    fi
fi
if [[ ! "$pgadmin_port" =~ ^[0-9]+$ ]] \
    || [ "$pgadmin_port" -lt 1024 ] \
    || [ "$pgadmin_port" -gt 65535 ]; then
    echo "Error: HMWZ_PGADMIN_PORT must be between 1024 and 65535." >&2
    exit 1
fi

if [ ! -x "$venv_dir/bin/python" ]; then
    "$PROJECT_DIR/venv/bin/python" -m venv "$venv_dir"
fi
"$venv_dir/bin/python" -m pip install --upgrade \
    'pgadmin4==9.18' \
    'gunicorn>=23,<24'

"$venv_dir/bin/python" - <<'PY'
from importlib.util import find_spec
from pathlib import Path

spec = find_spec("pgadmin4.pgadmin")
if spec is None or not spec.submodule_search_locations:
    raise SystemExit("pgAdmin package path is unavailable")
static = Path(next(iter(spec.submodule_search_locations))) / "static"
required = (
    static / "js" / "generated" / "style.css",
    static / "js" / "generated" / "vendor.main.js",
)
missing = [str(path) for path in required if not path.is_file()]
if missing:
    raise SystemExit("pgAdmin frontend assets are incomplete: " + ", ".join(missing))
PY

sudo install -d -o "$(id -un)" -g "$(id -gn)" -m 0700 /var/lib/pgadmin
sudo install -d -o "$(id -un)" -g "$(id -gn)" -m 0750 /var/log/pgadmin

export PGADMIN_SERVER_MODE=True
"$venv_dir/bin/pgadmin4-cli" setup-db

pgadmin_database="/var/lib/pgadmin/pgadmin4.db"
if [ ! -s "$pgadmin_database" ]; then
    echo "Error: pgAdmin configuration database was not created." >&2
    exit 1
fi

if ! "$venv_dir/bin/pgadmin4-cli" get-users --json 2>/dev/null \
    | grep -q '"email"'; then
    email="${PGADMIN_SETUP_EMAIL:-}"
    if [[ -z "$email" && -t 0 ]]; then
        read -r -p "pgAdmin administrator email: " email
    fi
    if [[ -z "$email" || "$email" != *@*.* ]]; then
        echo "Error: PGADMIN_SETUP_EMAIL must be a valid email address." >&2
        exit 1
    fi
    password="$(hmwz_read_secret PGADMIN_SETUP_PASSWORD \
        "pgAdmin administrator password: ")"
    if [[ -z "$password" ]]; then
        echo "Error: PGADMIN_SETUP_PASSWORD is required on the first installation." >&2
        exit 1
    fi
    "$venv_dir/bin/pgadmin4-cli" add-user \
        "$email" "$password" --admin --active
fi

users_file="$(mktemp)"
servers_file="$(mktemp)"
existing_servers_file="$(mktemp)"
pgpass_file="/var/lib/pgadmin/hmwz.pgpass"
trap 'rm -f "$users_file" "$servers_file" "$existing_servers_file"' EXIT
"$venv_dir/bin/pgadmin4-cli" get-users --json > "$users_file"
pgadmin_user="$(
    "$venv_dir/bin/python" - "$users_file" <<'PY'
import json
import sys

users = json.load(open(sys.argv[1], encoding="utf-8"))
if isinstance(users, dict):
    users = users.get("users", users.get("data", []))
for user in users:
    if user.get("active") and user.get("role") == "Administrator":
        print(user["email"])
        break
PY
)"
if [[ -z "$pgadmin_user" ]]; then
    echo "Error: No active pgAdmin administrator account was found." >&2
    exit 1
fi

if [[ -z "$database_url" ]]; then
    echo "Warning: No database URL supplied; pgAdmin will have no preconfigured HmWz server." >&2
else
    DATABASE_URL="$database_url" \
        "$venv_dir/bin/python" - "$servers_file" "$pgpass_file" <<'PY'
import json
import os
import sys
from pathlib import Path
from urllib.parse import unquote, urlparse

parsed = urlparse(os.environ["DATABASE_URL"])
if parsed.scheme not in {"postgres", "postgresql"}:
    raise SystemExit("Unsupported pgAdmin database URL")
username = unquote(parsed.username or "")
password = unquote(parsed.password or "")
database = unquote(parsed.path.lstrip("/"))
host = parsed.hostname or "127.0.0.1"
port = parsed.port or 5432
if not all((username, password, database)):
    raise SystemExit("pgAdmin database URL is incomplete")

server = {
    "Servers": {
        "1": {
            "Name": "HmWz PostgreSQL",
            "Group": "HmWz",
            "Host": host,
            "Port": port,
            "MaintenanceDB": database,
            "Username": username,
            "SSLMode": "prefer",
            "Comment": "Automatically registered HmWz bot database",
            "ConnectionParameters": {
                "sslmode": "prefer",
                "connect_timeout": 10,
            },
        }
    }
}
Path(sys.argv[1]).write_text(
    json.dumps(server, ensure_ascii=False, indent=2),
    encoding="utf-8",
)


def escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace(":", "\\:")


pgpass = Path(sys.argv[2])
pgpass.write_text(
    f"{escape(host)}:{port}:{escape(database)}:{escape(username)}:{escape(password)}\n",
    encoding="utf-8",
)
pgpass.chmod(0o600)
PY
fi

if [ -s "$servers_file" ]; then
    "$venv_dir/bin/pgadmin4-cli" dump-servers \
        "$existing_servers_file" --user "$pgadmin_user" >/dev/null 2>&1 || true
    if ! "$venv_dir/bin/python" - "$existing_servers_file" <<'PY'
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
if not path.is_file() or path.stat().st_size == 0:
    raise SystemExit(1)
data = json.loads(path.read_text(encoding="utf-8"))
servers = data.get("Servers", {})
raise SystemExit(
    0 if any(server.get("Name") == "HmWz PostgreSQL" for server in servers.values()) else 1
)
PY
    then
        "$venv_dir/bin/pgadmin4-cli" load-servers \
            "$servers_file" --user "$pgadmin_user"
    fi
fi

sudo touch "$environment_file"
hmwz_set_env_value "$environment_file" PGADMIN_SERVER_MODE True
hmwz_set_env_value "$environment_file" HMWZ_PGADMIN_PORT "$pgadmin_port"
hmwz_set_env_value "$environment_file" HMWZ_PGADMIN_URL "/pgadmin/"
if [ -f "$pgpass_file" ]; then
    hmwz_set_env_value "$environment_file" PGPASSFILE "$pgpass_file"
fi

unit_file="$(mktemp)"
trap 'rm -f "$unit_file" "$users_file" "$servers_file" "$existing_servers_file"' EXIT
cat > "$unit_file" <<EOF
[Unit]
Description=HmWz pgAdmin 4
After=network-online.target postgresql.service
Wants=network-online.target

[Service]
Type=simple
User=$(id -un)
Group=$(id -gn)
Environment=HOME=$HOME
EnvironmentFile=$environment_file
WorkingDirectory=$PROJECT_DIR/dashboard
ExecStart=$venv_dir/bin/gunicorn --bind 127.0.0.1:$pgadmin_port --workers 1 --threads 8 --timeout 120 pgadmin_wsgi:application
UMask=0077
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo install -m 0644 "$unit_file" \
    "/etc/systemd/system/$pgadmin_service.service"
sudo systemctl daemon-reload
sudo systemctl enable --now "$pgadmin_service"
sudo systemctl restart "$pgadmin_service"
sudo systemctl is-active --quiet "$pgadmin_service"

echo "pgAdmin 4 is active as $pgadmin_service on 127.0.0.1:$pgadmin_port."
