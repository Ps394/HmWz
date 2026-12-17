#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
source "$SCRIPT_DIR/common.bash"

: "${HMWZ_INSTANCE:?HMWZ_INSTANCE muss fuer das Dashboard konfiguriert sein.}"
env_dir="$(hmwz_instance_env_dir)"
bot_environment_file="${HMWZ_DATABASE_ENV_FILE:-$env_dir/bot.env}"
migration_file="${HMWZ_MIGRATION_ENV_FILE:-$env_dir/migration.env}"

if [[ -n "${HMWZ_DATABASE_ENV_FILE:-}" && ! -f "$bot_environment_file" ]]; then
    echo "Bot-Datenbankumgebung nicht gefunden: $bot_environment_file" >&2
    exit 1
fi
if [[ -n "${HMWZ_MIGRATION_ENV_FILE:-}" && ! -f "$migration_file" ]]; then
    echo "Migrationsumgebung nicht gefunden: $migration_file" >&2
    exit 1
fi

set -a
if [ -e "$bot_environment_file" ]; then
    source "$bot_environment_file"
fi
if [ -e "$migration_file" ]; then
    source "$migration_file"
fi
set +a

cd "$PROJECT_DIR"
export PYTHONPATH="$PROJECT_DIR/src${PYTHONPATH:+:$PYTHONPATH}"
exec "$1" -m alembic -x dashboard_update=1 upgrade head
