#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
source "$SCRIPT_DIR/common.bash"

hmwz_require_non_root
hmwz_require_commands sudo

source_file="${HMWZ_SQLITE_DATABASE:-$PROJECT_DIR/data/data.db}"
environment_file="${HMWZ_DASHBOARD_ENV_FILE:-/etc/hmwz/dashboard.env}"
migration_file="${HMWZ_MIGRATION_ENV_FILE:-/etc/hmwz/migration.env}"
bot_environment_file="${HMWZ_DATABASE_ENV_FILE:-/etc/hmwz/bot.env}"
if [ ! -f "$source_file" ]; then
    echo "Error: SQLite source database not found: $source_file" >&2
    exit 1
fi
if [ ! -f "$environment_file" ]; then
    echo "Error: PostgreSQL installer environment is missing: $environment_file" >&2
    exit 1
fi
if [ ! -f "$migration_file" ]; then
    echo "Error: PostgreSQL migration environment is missing: $migration_file" >&2
    exit 1
fi
if [ ! -f "$bot_environment_file" ]; then
    echo "Error: Bot environment file is missing: $bot_environment_file" >&2
    exit 1
fi

set -a
# shellcheck disable=SC1090
source "$environment_file"
# shellcheck disable=SC1090
source "$migration_file"
# shellcheck disable=SC1090
source "$bot_environment_file"
set +a
if [[ -z "${HMWZ_MIGRATION_DATABASE_URL:-}" ]]; then
    echo "Error: HMWZ_MIGRATION_DATABASE_URL is missing from $migration_file." >&2
    exit 1
fi

db_name="${HMWZ_MIGRATION_DATABASE_URL##*/}"
db_name="${db_name%%\?*}"
db_name="$(hmwz_sql_identifier "$db_name")"
bot_role="$(hmwz_sql_identifier "${HMWZ_DB_BOT_ROLE:-hmwz_bot}")"
dashboard_role="$(hmwz_sql_identifier \
    "${HMWZ_DB_DASHBOARD_ROLE:-hmwz_dashboard}")"
if sudo -u postgres psql -Atq -d "$db_name" -c \
    "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'"; then
    table_count="$(sudo -u postgres psql -Atq -d "$db_name" -c \
        "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")"
else
    echo "Error: Cannot inspect PostgreSQL target database." >&2
    exit 1
fi
if [ "$table_count" -ne 0 ]; then
    echo "Error: Target PostgreSQL database is not empty ($table_count tables)." >&2
    echo "Run this only against a freshly created HmWz database." >&2
    exit 1
fi

if systemctl is-active --quiet "${HMWZ_SERVICE_NAME:-discordbot.service}"; then
    sudo systemctl stop "${HMWZ_SERVICE_NAME:-discordbot.service}"
fi

cd "$PROJECT_DIR"
cp "$source_file" \
    "${source_file}.pre-postgresql-$(date +%Y%m%d_%H%M%S)"
PYTHONPATH="$PROJECT_DIR/src" \
HMWZ_DATABASE_URL="$HMWZ_MIGRATION_DATABASE_URL" \
    venv/bin/python scripts/migrate_sqlite_to_postgres.py \
    --source "$source_file"

hmwz_set_env_value "$bot_environment_file" HMWZ_DATABASE_BACKEND postgresql
hmwz_set_env_value "$bot_environment_file" HMWZ_DATABASE_MANAGE_SCHEMA 0

sudo -u postgres psql -v ON_ERROR_STOP=1 -d "$db_name" <<SQL
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO $bot_role;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO $bot_role;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO $dashboard_role;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO $dashboard_role;
SQL

echo "SQLite data migrated and the bot environment switched to PostgreSQL."
