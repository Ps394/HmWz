#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.bash"

hmwz_require_non_root
hmwz_require_commands sudo systemctl

instance="$(hmwz_instance_name)"
environment_file="${HMWZ_ADMINER_ENV_FILE:-$(hmwz_instance_env_dir)/adminer.env}"
service_name="${HMWZ_ADMINER_SERVICE:-hmwz-adminer}"
port="${HMWZ_ADMINER_PORT:-5050}"
if [ "$instance" != production ]; then
    service_name="${HMWZ_ADMINER_SERVICE:-${instance}-adminer}"
    if [[ -z "${HMWZ_ADMINER_PORT:-}" ]]; then
        port="$(
            python3 - "$instance" <<'PY'
import hashlib
import sys

print(5200 + int(hashlib.sha256(sys.argv[1].encode()).hexdigest()[:8], 16) % 800)
PY
        )"
    fi
fi

if [[ ! "$port" =~ ^[0-9]+$ ]] || [ "$port" -lt 1024 ] || [ "$port" -gt 65535 ]; then
    echo "Error: HMWZ_ADMINER_PORT must be between 1024 and 65535." >&2
    exit 1
fi

sudo apt-get update
sudo apt-get install -y adminer php-cli php-pgsql php-sqlite3
if command -v a2disconf >/dev/null 2>&1; then
    sudo a2disconf adminer >/dev/null 2>&1 || true
fi

adminer_entry=
for candidate in /usr/share/adminer/adminer.php /usr/share/adminer/index.php; do
    if [ -f "$candidate" ]; then
        adminer_entry="$candidate"
        break
    fi
done
if [[ -z "$adminer_entry" ]]; then
    echo "Error: The Adminer PHP entry point was not installed." >&2
    exit 1
fi
adminer_root="$(dirname "$adminer_entry")"

legacy_service="${HMWZ_PGADMIN_SERVICE:-hmwz-pgadmin}"
if [ "$instance" != production ]; then
    legacy_service="${HMWZ_PGADMIN_SERVICE:-${instance}-pgadmin}"
fi
if sudo systemctl list-unit-files "$legacy_service.service" >/dev/null 2>&1; then
    sudo systemctl disable --now "$legacy_service.service" || true
    sudo rm -f "/etc/systemd/system/$legacy_service.service"
fi

sudo mkdir -p "$(dirname "$environment_file")"
sudo touch "$environment_file"
hmwz_set_env_value "$environment_file" HMWZ_ADMINER_PORT "$port"
hmwz_set_env_value "$environment_file" HMWZ_ADMINER_URL "/adminer/"
sudo chown "$USER":"$(id -gn)" "$environment_file"
sudo chmod 600 "$environment_file"

unit_file="$(mktemp)"
trap 'rm -f "$unit_file"' EXIT
cat > "$unit_file" <<EOF
[Unit]
Description=HmWz Adminer
After=network-online.target postgresql.service
Wants=network-online.target

[Service]
Type=simple
User=$(id -un)
Group=$(id -gn)
EnvironmentFile=$environment_file
WorkingDirectory=$adminer_root
ExecStart=/usr/bin/php -S 127.0.0.1:$port -t $adminer_root $adminer_entry
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
EOF

sudo install -m 0644 "$unit_file" "/etc/systemd/system/$service_name.service"
sudo systemctl daemon-reload
sudo systemctl enable --now "$service_name"
sudo systemctl restart "$service_name"
sudo systemctl is-active --quiet "$service_name"

echo "Adminer is active as $service_name on 127.0.0.1:$port."
echo "Adminer stores no database credentials; log in explicitly."
