#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
source "$SCRIPT_DIR/common.bash"

hmwz_require_non_root
hmwz_require_commands sudo

db_name="$(hmwz_sql_identifier "${HMWZ_DB_NAME:-hmwz}")"
migrate_role="$(hmwz_sql_identifier "${HMWZ_DB_MIGRATE_ROLE:-hmwz_migrate}")"
bot_role="$(hmwz_sql_identifier "${HMWZ_DB_BOT_ROLE:-hmwz_bot}")"
dashboard_role="$(hmwz_sql_identifier "${HMWZ_DB_DASHBOARD_ROLE:-hmwz_dashboard}")"
db_host="${HMWZ_DB_HOST:-127.0.0.1}"
db_port="${HMWZ_DB_PORT:-5432}"

if ! command -v psql >/dev/null 2>&1; then
    echo "Installing PostgreSQL..."
    sudo apt-get update
    sudo apt-get install -y postgresql postgresql-client
fi

sudo systemctl enable --now postgresql
sudo -u postgres pg_isready

bot_env=/etc/hmwz/bot.env
dashboard_env=/etc/hmwz/dashboard.env
migration_env=/etc/hmwz/migration.env
HMWZ_DB_MIGRATE_PASSWORD="${HMWZ_DB_MIGRATE_PASSWORD:-$(
    hmwz_password_from_env_file "$migration_env" HMWZ_MIGRATION_DATABASE_URL
)}"
HMWZ_DB_BOT_PASSWORD="${HMWZ_DB_BOT_PASSWORD:-$(
    hmwz_password_from_env_file "$bot_env" HMWZ_DATABASE_URL
)}"
HMWZ_DB_DASHBOARD_PASSWORD="${HMWZ_DB_DASHBOARD_PASSWORD:-$(
    hmwz_password_from_env_file "$dashboard_env" DJANGO_DATABASE_URL
)}"

migrate_password="$(hmwz_read_secret HMWZ_DB_MIGRATE_PASSWORD \
    "Password for ${migrate_role} (empty generates one): ")"
bot_password="$(hmwz_read_secret HMWZ_DB_BOT_PASSWORD \
    "Password for ${bot_role} (empty generates one): ")"
dashboard_password="$(hmwz_read_secret HMWZ_DB_DASHBOARD_PASSWORD \
    "Password for ${dashboard_role} (empty generates one): ")"
migrate_password="${migrate_password:-$(hmwz_random_secret)}"
bot_password="${bot_password:-$(hmwz_random_secret)}"
dashboard_password="${dashboard_password:-$(hmwz_random_secret)}"

sql_quote() {
    printf '%s' "${1//\'/\'\'}"
}

for role_password in \
    "$migrate_role|$migrate_password" \
    "$bot_role|$bot_password" \
    "$dashboard_role|$dashboard_password"; do
    role="${role_password%%|*}"
    password="${role_password#*|}"
    escaped_password="$(sql_quote "$password")"
    sudo -u postgres psql -v ON_ERROR_STOP=1 -d postgres <<SQL
SELECT 'CREATE ROLE $role LOGIN'
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '$role')\gexec
ALTER ROLE $role WITH LOGIN PASSWORD '$escaped_password';
SQL
done

if ! sudo -u postgres psql -Atq -d postgres -c \
    "SELECT 1 FROM pg_database WHERE datname = '$db_name'" | grep -qx 1; then
    sudo -u postgres createdb --owner="$migrate_role" "$db_name"
fi
sudo -u postgres psql -v ON_ERROR_STOP=1 -d "$db_name" \
    -c 'CREATE EXTENSION IF NOT EXISTS citext'

sudo -u postgres psql -v ON_ERROR_STOP=1 -d "$db_name" <<SQL
GRANT CONNECT ON DATABASE $db_name TO $bot_role, $dashboard_role;
GRANT USAGE ON SCHEMA public TO $migrate_role, $bot_role, $dashboard_role;
ALTER SCHEMA public OWNER TO $migrate_role;
SQL

sudo mkdir -p /etc/hmwz
sudo touch "$bot_env" "$dashboard_env" "$migration_env"
sudo chown "$USER":"$(id -gn)" "$bot_env" "$dashboard_env" "$migration_env"
sudo chmod 600 "$bot_env" "$dashboard_env" "$migration_env"

hmwz_set_env_value "$bot_env" HMWZ_DATABASE_URL \
    "postgresql://${bot_role}:$(hmwz_urlencode "$bot_password")@${db_host}:${db_port}/${db_name}"
hmwz_set_env_value "$dashboard_env" DJANGO_DATABASE_URL \
    "postgresql://${dashboard_role}:$(hmwz_urlencode "$dashboard_password")@${db_host}:${db_port}/${db_name}"

sudo chown "$USER":"$(id -gn)" "$bot_env" "$dashboard_env" "$migration_env"
sudo chmod 600 "$bot_env" "$dashboard_env" "$migration_env"

hmwz_set_env_value "$migration_env" HMWZ_MIGRATION_DATABASE_URL \
    "postgresql://${migrate_role}:$(hmwz_urlencode "$migrate_password")@${db_host}:${db_port}/${db_name}"
hmwz_set_env_value "$bot_env" HMWZ_DB_BOT_ROLE "$bot_role"
hmwz_set_env_value "$dashboard_env" HMWZ_DB_DASHBOARD_ROLE "$dashboard_role"
hmwz_set_env_value "$dashboard_env" HMWZ_DB_MIGRATE_ROLE "$migrate_role"

echo
echo "PostgreSQL is ready."
echo "Database: $db_name"
echo "Environment files:"
echo "  $bot_env"
echo "  $dashboard_env"
echo "The schema-owner URL is stored separately in $migration_env."
echo "Remove $migration_env after deployment if no further migrations are planned."
