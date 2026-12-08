#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
source "$SCRIPT_DIR/common.bash"

hmwz_require_non_root
hmwz_require_commands sudo systemctl

if [ ! -x "$PROJECT_DIR/venv/bin/gunicorn" ]; then
    echo "Error: Gunicorn is missing. Run install_dependencies.bash first." >&2
    exit 1
fi

instance="$(hmwz_instance_name)"
env_dir="$(hmwz_instance_env_dir)"
environment_file="${HMWZ_DASHBOARD_ENV_FILE:-$env_dir/dashboard.env}"
migration_file="${HMWZ_MIGRATION_ENV_FILE:-$env_dir/migration.env}"
requested_allowed_hosts="${DJANGO_ALLOWED_HOSTS:-}"
requested_csrf_origins="${DJANGO_CSRF_TRUSTED_ORIGINS:-}"
requested_cookie_secure="${DJANGO_COOKIE_SECURE:-}"
requested_secret_key="${DJANGO_SECRET_KEY:-}"
requested_dashboard_port="${HMWZ_DASHBOARD_PORT:-}"
requested_tailscale_config="${HMWZ_CONFIGURE_TAILSCALE:-}"
if [ ! -f "$environment_file" ]; then
    echo "Error: Dashboard environment file is missing: $environment_file" >&2
    echo "Run install_postgresql.bash first." >&2
    exit 1
fi

if ! command -v apache2 >/dev/null 2>&1 || ! command -v a2enmod >/dev/null 2>&1; then
    sudo apt-get update
    sudo apt-get install -y apache2 curl
elif ! command -v curl >/dev/null 2>&1; then
    sudo apt-get update
    sudo apt-get install -y curl
fi

set -a
# shellcheck disable=SC1090
source "$environment_file"
if [ -f "$migration_file" ]; then
    # shellcheck disable=SC1090
    source "$migration_file"
fi
set +a

DJANGO_ALLOWED_HOSTS="${requested_allowed_hosts:-${DJANGO_ALLOWED_HOSTS:-}}"
DJANGO_CSRF_TRUSTED_ORIGINS="${requested_csrf_origins:-${DJANGO_CSRF_TRUSTED_ORIGINS:-}}"
DJANGO_COOKIE_SECURE="${requested_cookie_secure:-${DJANGO_COOKIE_SECURE:-}}"
DJANGO_SECRET_KEY="${requested_secret_key:-${DJANGO_SECRET_KEY:-}}"
HMWZ_DASHBOARD_PORT="${requested_dashboard_port:-${HMWZ_DASHBOARD_PORT:-}}"

dashboard_url="${DJANGO_DATABASE_URL:-}"
migration_url="${HMWZ_MIGRATION_DATABASE_URL:-}"
if [[ -z "$dashboard_url" ]]; then
    echo "Error: DJANGO_DATABASE_URL is required." >&2
    exit 1
fi
if [[ -z "$migration_url" && "${HMWZ_SKIP_DJANGO_MIGRATIONS:-0}" != 1 ]]; then
    echo "Error: PostgreSQL migration environment is missing: $migration_file" >&2
    echo "Set HMWZ_SKIP_DJANGO_MIGRATIONS=1 only for an already migrated deployment." >&2
    exit 1
fi

secret_key="${DJANGO_SECRET_KEY:-$(hmwz_random_secret 48)}"
allowed_hosts="$(hmwz_read_secret DJANGO_ALLOWED_HOSTS \
    "Dashboard hostnames separated by commas [localhost,127.0.0.1]: ")"
allowed_hosts="${allowed_hosts:-localhost,127.0.0.1}"
allowed_hosts="$(hmwz_normalize_host_list "$allowed_hosts")"
server_name="$(printf '%s' "${allowed_hosts%%,*}" | xargs)"
csrf_origins="$(hmwz_read_secret DJANGO_CSRF_TRUSTED_ORIGINS \
    "Trusted dashboard origins including scheme, separated by commas [auto]: ")"
if [[ -z "$csrf_origins" ]]; then
    csrf_origins="$(hmwz_url_origin_list "$allowed_hosts")"
else
    csrf_origins="$(hmwz_normalize_origin_list "$csrf_origins")"
fi
if [[ "$csrf_origins" =~ ^https:// ]]; then
    cookie_secure_default=1
else
    cookie_secure_default=0
fi
cookie_secure="${DJANGO_COOKIE_SECURE:-$cookie_secure_default}"
dashboard_service_default=hmwz-dashboard
bot_service_default=discordbot.service
dashboard_port_default=8000
pgadmin_port_default=5050
if [ "$instance" != production ]; then
    dashboard_service_default="${instance}-dashboard"
    bot_service_default="${instance}-bot.service"
    dashboard_port_default="$(
        python3 - "$instance" <<'PY'
import hashlib
import sys

print(8100 + int(hashlib.sha256(sys.argv[1].encode()).hexdigest()[:8], 16) % 900)
PY
    )"
    pgadmin_port_default="$(
python3 - "$instance" <<'PY'
import hashlib
import sys

print(5200 + int(hashlib.sha256(sys.argv[1].encode()).hexdigest()[:8], 16) % 800)
PY
    )"
fi
service_name="$(hmwz_normalize_dashboard_service_name \
    "${HMWZ_DASHBOARD_SERVICE:-$dashboard_service_default}")"
dashboard_port="${HMWZ_DASHBOARD_PORT:-$dashboard_port_default}"
pgadmin_port="${HMWZ_PGADMIN_PORT:-$pgadmin_port_default}"
if [[ ! "$dashboard_port" =~ ^[0-9]+$ ]] \
    || [ "$dashboard_port" -lt 1024 ] \
    || [ "$dashboard_port" -gt 65535 ]; then
    echo "Error: HMWZ_DASHBOARD_PORT must be between 1024 and 65535." >&2
    exit 1
fi
bot_service_input="${HMWZ_SERVICE_NAME:-$bot_service_default}"
bot_service="$(hmwz_normalize_dashboard_service_name "${bot_service_input%.service}")"
bot_service="$bot_service.service"
install_pgadmin="${HMWZ_INSTALL_PGADMIN:-${HMWZ_PGADMIN_ENABLED:-}}"
if [[ -z "$install_pgadmin" && -t 0 ]]; then
    read -r -p "Install official pgAdmin 4 web interface? (y/N): " pgadmin_response
    [[ "$pgadmin_response" =~ ^[Yy]$ ]] && install_pgadmin=1 || install_pgadmin=0
fi
install_pgadmin="${install_pgadmin:-0}"
static_root="/var/www/hmwz-dashboard/static"
if [ "$instance" != production ]; then
    static_root="/var/www/hmwz-${instance}/static"
fi

hmwz_set_env_value "$environment_file" DJANGO_SECRET_KEY "$secret_key"
hmwz_set_env_value "$environment_file" DJANGO_ALLOWED_HOSTS "$allowed_hosts"
hmwz_set_env_value "$environment_file" DJANGO_CSRF_TRUSTED_ORIGINS "$csrf_origins"
hmwz_set_env_value "$environment_file" DJANGO_COOKIE_SECURE "$cookie_secure"
hmwz_set_env_value "$environment_file" DJANGO_DEBUG "0"
hmwz_set_env_value "$environment_file" HMWZ_BOT_SERVICE "$bot_service"
hmwz_set_env_value "$environment_file" HMWZ_BOT_PROJECT "$PROJECT_DIR"
hmwz_set_env_value "$environment_file" HMWZ_BOT_LOG "$PROJECT_DIR/logs/bot.log"
hmwz_set_env_value "$environment_file" HMWZ_DASHBOARD_PORT "$dashboard_port"
hmwz_set_env_value "$environment_file" HMWZ_PGADMIN_PORT "$pgadmin_port"
hmwz_set_env_value "$environment_file" HMWZ_PGADMIN_URL "/pgadmin/"
hmwz_set_env_value "$environment_file" HMWZ_PGADMIN_ENABLED "0"
hmwz_set_env_value "$environment_file" HMWZ_STATIC_ROOT \
    "$static_root"

set -a
# shellcheck disable=SC1090
source "$environment_file"
set +a

if [ "$install_pgadmin" = 1 ]; then
    HMWZ_PGADMIN_PORT="$pgadmin_port" \
        PGADMIN_SETUP_DATABASE_URL="${migration_url:-$dashboard_url}" \
        bash "$SCRIPT_DIR/install_pgadmin.bash"
    hmwz_set_env_value "$environment_file" HMWZ_PGADMIN_ENABLED "1"
fi

pgadmin_static_dir=
pgadmin_static_rules=
if [ "$install_pgadmin" = 1 ]; then
    pgadmin_static_dir="$(
        "$PROJECT_DIR/pgadmin4-venv/bin/python" - <<'PY'
from importlib.util import find_spec
from pathlib import Path

spec = find_spec("pgadmin4.pgadmin")
if spec is None or not spec.submodule_search_locations:
    raise SystemExit("pgAdmin package path is unavailable")
print(Path(next(iter(spec.submodule_search_locations))) / "static")
PY
    )"
    if [ ! -d "$pgadmin_static_dir" ]; then
        echo "Error: pgAdmin static directory is unavailable: $pgadmin_static_dir" >&2
        exit 1
    fi
    pgadmin_static_rules="    ProxyPass /pgadmin/static/ !
    Alias /pgadmin/static/ $pgadmin_static_dir/

    <Directory $pgadmin_static_dir>
        Options -Indexes
        Require all granted
    </Directory>"
fi

cd "$PROJECT_DIR"
sudo install -d -m 0750 -o "$(id -un)" -g www-data \
    "$static_root"
if [[ -n "$migration_url" ]]; then
    DJANGO_DATABASE_URL="$migration_url" \
        venv/bin/python dashboard/manage.py migrate --noinput
fi
DJANGO_DATABASE_URL="$dashboard_url" \
    venv/bin/python dashboard/manage.py collectstatic --noinput
DJANGO_DATABASE_URL="$dashboard_url" \
    venv/bin/python dashboard/manage.py check --deploy

mapfile -t database_identity < <(
    venv/bin/python - "$dashboard_url" <<'PY'
from urllib.parse import urlparse
import sys

parsed = urlparse(sys.argv[1])
print(parsed.username or "")
print(parsed.path.lstrip("/"))
PY
)
dashboard_role="${database_identity[0]}"
db_name="${database_identity[1]}"
dashboard_role="$(hmwz_sql_identifier "$dashboard_role")"
db_name="$(hmwz_sql_identifier "$db_name")"
migrate_role="$(hmwz_sql_identifier \
    "${HMWZ_DB_MIGRATE_ROLE:-hmwz_migrate}")"
sudo -u postgres psql -v ON_ERROR_STOP=1 -d "$db_name" <<SQL
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO $dashboard_role;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO $dashboard_role;
ALTER DEFAULT PRIVILEGES FOR ROLE $migrate_role IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO $dashboard_role;
ALTER DEFAULT PRIVILEGES FOR ROLE $migrate_role IN SCHEMA public
    GRANT USAGE, SELECT, UPDATE ON SEQUENCES TO $dashboard_role;
SQL

unit_file="$(mktemp)"
backup_unit_file="$(mktemp)"
apache_file="$(mktemp)"
trap 'rm -f "$unit_file" "$backup_unit_file" "$apache_file"' EXIT

cat > "$unit_file" <<EOF
[Unit]
Description=HmWz Django Dashboard
After=network-online.target postgresql.service
Wants=network-online.target

[Service]
Type=simple
User=$(id -un)
Group=$(id -gn)
Environment=HOME=$HOME
EnvironmentFile=$environment_file
WorkingDirectory=$PROJECT_DIR/dashboard
ExecStart=$PROJECT_DIR/venv/bin/gunicorn --workers 2 --bind 127.0.0.1:$dashboard_port config.wsgi:application
ExecReload=/bin/kill -s HUP \$MAINPID
TimeoutStopSec=30
UMask=0007
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

backup_service_name="${service_name}-backup"
cat > "$backup_unit_file" <<EOF
[Unit]
Description=HmWz Dashboard Backup Worker
After=network-online.target postgresql.service
Wants=network-online.target

[Service]
Type=simple
User=$(id -un)
Group=$(id -gn)
Environment=HOME=$HOME
EnvironmentFile=$environment_file
WorkingDirectory=$PROJECT_DIR/dashboard
ExecStart=$PROJECT_DIR/venv/bin/python manage.py process_backups
UMask=0007
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

server_aliases=()
IFS=',' read -ra allowed_host_values <<< "$allowed_hosts"
for allowed_host in "${allowed_host_values[@]}"; do
    allowed_host="$(printf '%s' "$allowed_host" | xargs)"
    if [[ -n "$allowed_host" && "$allowed_host" != "$server_name" ]]; then
        server_aliases+=("$allowed_host")
    fi
done
server_alias_line=
if [ "${#server_aliases[@]}" -gt 0 ]; then
    server_alias_line="ServerAlias ${server_aliases[*]}"
fi

cat > "$apache_file" <<EOF
<VirtualHost *:80>
    ServerName $server_name
$server_alias_line
    ProxyPreserveHost On
    RewriteEngine On
    RewriteCond %{HTTP:Upgrade} =websocket [NC]
    RewriteCond %{HTTP:Connection} upgrade [NC]
    RewriteRule ^/?pgadmin/(.*) ws://127.0.0.1:$pgadmin_port/\$1 [P,L]
    RewriteCond %{HTTP_REFERER} /pgadmin(?:/|$) [NC]
    RewriteCond %{REQUEST_URI} !^/pgadmin(?:/|$) [NC]
    RewriteRule ^/?(.*)$ http://127.0.0.1:$pgadmin_port/\$1 [P,L]
    ProxyPass /static/ !
$pgadmin_static_rules
    ProxyPass /pgadmin/ http://127.0.0.1:$pgadmin_port/ retry=0
    ProxyPassReverse /pgadmin/ http://127.0.0.1:$pgadmin_port/
    <Location /pgadmin/>
        RequestHeader set X-Script-Name "/pgadmin"
    </Location>
    ProxyPass / http://127.0.0.1:$dashboard_port/
    ProxyPassReverse / http://127.0.0.1:$dashboard_port/
    RequestHeader setifempty X-Forwarded-Proto "expr=%{REQUEST_SCHEME}"
    Alias /static/ $static_root/

    <Directory $static_root>
        Require all granted
    </Directory>
    ErrorLog \${APACHE_LOG_DIR}/${service_name}-error.log
    CustomLog \${APACHE_LOG_DIR}/${service_name}-access.log combined
</VirtualHost>
EOF

sudo install -m 0644 "$unit_file" "/etc/systemd/system/$service_name.service"
sudo install -m 0644 "$backup_unit_file" \
    "/etc/systemd/system/$backup_service_name.service"
apache_site="$service_name"
sudo install -m 0644 "$apache_file" "/etc/apache2/sites-available/$apache_site.conf"
sudoers_file="$(mktemp)"
cat > "$sudoers_file" <<EOF
$(id -un) ALL=(root) NOPASSWD: /usr/bin/systemctl start $bot_service
$(id -un) ALL=(root) NOPASSWD: /usr/bin/systemctl stop $bot_service
$(id -un) ALL=(root) NOPASSWD: /usr/bin/systemctl restart $bot_service
$(id -un) ALL=(root) NOPASSWD: /usr/bin/systemctl is-active $bot_service
EOF
sudoers_name="hmwz-${instance}-dashboard"
sudo install -m 0440 "$sudoers_file" "/etc/sudoers.d/$sudoers_name"
rm -f "$sudoers_file"
sudo visudo -cf "/etc/sudoers.d/$sudoers_name"
sudo a2enmod proxy proxy_http proxy_wstunnel headers rewrite
sudo a2ensite "$apache_site"
if [ "${HMWZ_APACHE_DISABLE_DEFAULT:-1}" = 1 ]; then
    sudo a2dissite 000-default || true
fi
sudo apache2ctl configtest
sudo systemctl daemon-reload
sudo systemctl enable "$service_name" "$backup_service_name"
sudo systemctl restart "$service_name" "$backup_service_name"
sudo systemctl reload apache2 || sudo systemctl restart apache2
sudo systemctl is-active --quiet "$service_name"
sudo systemctl is-active --quiet "$backup_service_name"

tailscale_configuration="$requested_tailscale_config"
if command -v tailscale >/dev/null 2>&1; then
    tailscale_status="$(sudo tailscale serve status 2>/dev/null || true)"
    if [[ -z "$tailscale_configuration" ]] \
        && grep -Eq '127\.0\.0\.1|localhost' <<< "$tailscale_status" \
        && grep -q ":$dashboard_port" <<< "$tailscale_status" \
        && [ -t 0 ]; then
        read -r -p \
            "Tailscale currently exposes Gunicorn directly. Route Tailscale through Apache so /pgadmin/ works? (Y/n): " \
            tailscale_response
        if [[ -z "$tailscale_response" || "$tailscale_response" =~ ^[Yy]$ ]]; then
            tailscale_configuration=1
        else
            tailscale_configuration=0
        fi
    fi
    if [ "${tailscale_configuration:-0}" = 1 ]; then
        sudo tailscale serve --bg --yes --https=443 \
            http://127.0.0.1:80
        echo "Tailscale HTTPS is routed through Apache on local port 80."
    fi
elif [ "${tailscale_configuration:-0}" = 1 ]; then
    echo "Error: HMWZ_CONFIGURE_TAILSCALE=1 requires the tailscale CLI." >&2
    exit 1
fi

wait_for_http() {
    local url="$1"
    local label="$2"
    local systemd_service="$3"
    local attempt
    for attempt in {1..30}; do
        if curl --fail --silent --show-error --output /dev/null \
            -H "Host: $server_name" "$url"; then
            return 0
        fi
        if ! sudo systemctl is-active --quiet "$systemd_service"; then
            echo "Error: $systemd_service is not active while waiting for $label." >&2
            sudo systemctl status "$systemd_service" --no-pager >&2 || true
            sudo journalctl -u "$systemd_service" -n 80 --no-pager >&2 || true
            return 1
        fi
        sleep 1
    done
    echo "Error: Timed out waiting for $label at $url." >&2
    sudo journalctl -u "$systemd_service" -n 80 --no-pager >&2 || true
    return 1
}

wait_for_http \
    "http://127.0.0.1:$dashboard_port/login/" \
    "Django Gunicorn" \
    "$service_name"
wait_for_http \
    "http://127.0.0.1/login/" \
    "Apache Dashboard proxy" \
    apache2
if [ "$install_pgadmin" = 1 ]; then
    pgadmin_backend_status="$(
        curl --silent --output /dev/null --write-out '%{http_code}' \
            "http://127.0.0.1:$pgadmin_port/" || true
    )"
    if [[ "$pgadmin_backend_status" != 200 \
        && "$pgadmin_backend_status" != 302 ]]; then
        echo "Error: pgAdmin backend on port $pgadmin_port returned HTTP $pgadmin_backend_status." >&2
        exit 1
    fi
    pgadmin_status="$(
        curl --silent --output /dev/null --write-out '%{http_code}' \
            -H "Host: $server_name" \
            -H "X-Script-Name: /pgadmin" \
            http://127.0.0.1/pgadmin/ || true
    )"
    if [[ "$pgadmin_status" != 200 && "$pgadmin_status" != 302 ]]; then
        echo "Error: pgAdmin Apache proxy verification returned HTTP $pgadmin_status." >&2
        curl --silent --show-error -I \
            -H "Host: $server_name" \
            -H "X-Script-Name: /pgadmin" \
            http://127.0.0.1/pgadmin/ >&2 || true
        exit 1
    fi
    pgadmin_redirect="$(
        curl --silent --output /dev/null --write-out '%{redirect_url}' \
            -H "Host: $server_name" \
            http://127.0.0.1/pgadmin/ || true
    )"
    if [[ -n "$pgadmin_redirect" && "$pgadmin_redirect" != */pgadmin/* ]]; then
        echo "Error: pgAdmin redirects outside /pgadmin/: $pgadmin_redirect" >&2
        exit 1
    fi
fi

has_superuser="$(
    DJANGO_DATABASE_URL="$dashboard_url" \
        venv/bin/python dashboard/manage.py shell -c \
        "from django.contrib.auth import get_user_model; print(get_user_model().objects.filter(is_superuser=True).exists())"
)"
if [ -t 0 ] && [ "$has_superuser" != "True" ]; then
    DJANGO_DATABASE_URL="$dashboard_url" \
        venv/bin/python dashboard/manage.py createsuperuser
fi

echo
echo "Django dashboard service $service_name is installed."
echo "Apache site $apache_site is enabled on backend port $dashboard_port."
echo "The dashboard environment must remain chmod 600; the port is local-only."

bash "$SCRIPT_DIR/verify_installation.bash" \
    --instance "$instance" \
    --dashboard-service "$service_name" \
    --bot-service "$bot_service" \
    --host "$server_name"
