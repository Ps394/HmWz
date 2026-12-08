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

sudo touch "$environment_file"
hmwz_set_env_value "$environment_file" PGADMIN_SERVER_MODE True
hmwz_set_env_value "$environment_file" HMWZ_PGADMIN_PORT "$pgadmin_port"
hmwz_set_env_value "$environment_file" HMWZ_PGADMIN_URL "/pgadmin/"

unit_file="$(mktemp)"
trap 'rm -f "$unit_file"' EXIT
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
