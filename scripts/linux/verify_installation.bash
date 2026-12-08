#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
source "$SCRIPT_DIR/common.bash"

instance="$(hmwz_instance_name)"
env_dir="$(hmwz_instance_env_dir)"
dashboard_service=
bot_service=
host=

while [ "$#" -gt 0 ]; do
    case "$1" in
        --instance)
            instance="$2"
            HMWZ_INSTANCE="$2"
            env_dir="$(hmwz_instance_env_dir)"
            shift 2
            ;;
        --dashboard-service)
            dashboard_service="$2"
            shift 2
            ;;
        --bot-service)
            bot_service="$2"
            shift 2
            ;;
        --host)
            host="$2"
            shift 2
            ;;
        *)
            echo "Unknown argument: $1" >&2
            exit 2
            ;;
    esac
done

if [[ -z "$dashboard_service" ]]; then
    dashboard_service=hmwz-dashboard
    if [ "$instance" != production ]; then
        dashboard_service="${instance}-dashboard"
    fi
fi
if [[ -z "$bot_service" ]]; then
    bot_service=discordbot.service
    if [ "$instance" != production ]; then
        bot_service="${instance}-bot.service"
    fi
fi

bot_env="${HMWZ_DATABASE_ENV_FILE:-$env_dir/bot.env}"
dashboard_env="${HMWZ_DASHBOARD_ENV_FILE:-$env_dir/dashboard.env}"
for file in "$bot_env" "$dashboard_env"; do
    if [ ! -r "$file" ]; then
        echo "Verification failed: environment file is not readable: $file" >&2
        exit 1
    fi
    mode="$(stat -c '%a' "$file")"
    if [ "$mode" != 600 ]; then
        echo "Verification failed: environment permissions must be 600: $file" >&2
        exit 1
    fi
done

set -a
# shellcheck disable=SC1090
source "$dashboard_env"
set +a

if [[ -z "$host" ]]; then
    host="$(printf '%s' "${DJANGO_ALLOWED_HOSTS:-localhost}" | cut -d, -f1)"
fi

if [[ -z "${DJANGO_DATABASE_URL:-}" ]]; then
    echo "Verification failed: DJANGO_DATABASE_URL is missing." >&2
    exit 1
fi
if [[ -z "${DJANGO_SECRET_KEY:-}" ]]; then
    echo "Verification failed: DJANGO_SECRET_KEY is missing." >&2
    exit 1
fi
allowed_hosts="$(hmwz_normalize_host_list "${DJANGO_ALLOWED_HOSTS:-}")"
case ",$allowed_hosts," in
    *",$host,"*) ;;
    *)
        echo "Verification failed: host '$host' is missing from DJANGO_ALLOWED_HOSTS." >&2
        exit 1
        ;;
esac

if ! pg_isready >/dev/null 2>&1; then
    echo "Verification failed: PostgreSQL is not accepting connections." >&2
    exit 1
fi

for service in "$bot_service" "$dashboard_service"; do
    if ! sudo systemctl is-active --quiet "$service"; then
        echo "Verification failed: systemd service is not active: $service" >&2
        sudo systemctl status "$service" --no-pager >&2 || true
        exit 1
    fi
done

dashboard_port="${HMWZ_DASHBOARD_PORT:-8000}"
if ! curl --fail --silent --show-error --output /dev/null \
    -H "Host: $host" \
    "http://127.0.0.1:$dashboard_port/admin/login/"; then
    echo "Verification failed: Gunicorn does not serve the Django login." >&2
    sudo journalctl -u "$dashboard_service" -n 50 --no-pager >&2 || true
    exit 1
fi

if ! curl --fail --silent --show-error --output /dev/null \
    -H "Host: $host" \
    http://127.0.0.1/admin/login/; then
    echo "Verification failed: Apache does not proxy the Django login." >&2
    sudo journalctl -u apache2 -n 50 --no-pager >&2 || true
    exit 1
fi

cd "$PROJECT_DIR"
DJANGO_DATABASE_URL="${DJANGO_DATABASE_URL}" \
DJANGO_SECRET_KEY="${DJANGO_SECRET_KEY}" \
DJANGO_ALLOWED_HOSTS="${DJANGO_ALLOWED_HOSTS}" \
DJANGO_DEBUG=0 \
    venv/bin/python dashboard/manage.py check --deploy >/dev/null
DJANGO_DATABASE_URL="${DJANGO_DATABASE_URL}" \
DJANGO_SECRET_KEY="${DJANGO_SECRET_KEY}" \
DJANGO_ALLOWED_HOSTS="${DJANGO_ALLOWED_HOSTS}" \
DJANGO_DEBUG=0 \
    venv/bin/python dashboard/manage.py shell -c \
    "from django.db import connection; connection.cursor().execute('SELECT 1')" \
    >/dev/null

log_path="${HMWZ_BOT_LOG:-$PROJECT_DIR/bot.log}"
if [ ! -f "$log_path" ] || [ ! -r "$log_path" ]; then
    echo "Verification failed: dashboard bot log is not readable: $log_path" >&2
    exit 1
fi

echo "Verification successful for instance '$instance'."
echo "Bot service: $bot_service"
echo "Dashboard service: $dashboard_service"
echo "Dashboard URL: http://$host/"
echo "Gunicorn backend: 127.0.0.1:$dashboard_port"
