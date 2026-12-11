#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "$SCRIPT_DIR/../.." && pwd)"

echo "=== HmWz installation ==="
instance_name="${HMWZ_INSTANCE:-production}"
export HMWZ_INSTANCE="$instance_name"
bash "$SCRIPT_DIR/create_venv.bash"
bash "$SCRIPT_DIR/install_dependencies.bash"
bash "$SCRIPT_DIR/configure_token.bash"

install_postgresql="${HMWZ_INSTALL_POSTGRESQL:-}"
install_dashboard="${HMWZ_INSTALL_DASHBOARD:-}"
if [ -t 0 ]; then
    if [[ -z "$install_postgresql" ]]; then
        read -r -p "Install and configure PostgreSQL? (y/N): " postgres_response
        [[ "$postgres_response" =~ ^[Yy]$ ]] && install_postgresql=1 || install_postgresql=0
    fi
    if [[ -z "$install_dashboard" ]]; then
        read -r -p "Install Django/Gunicorn/Apache dashboard? (y/N): " dashboard_response
        [[ "$dashboard_response" =~ ^[Yy]$ ]] && install_dashboard=1 || install_dashboard=0
    fi
else
    install_postgresql="${install_postgresql:-0}"
    install_dashboard="${install_dashboard:-0}"
fi

if [ "$install_postgresql" = 1 ]; then
    migrate_after_install=0
    if [ -t 0 ] \
        && [ -f "$SCRIPT_DIR/migrate_database.bash" ] \
        && [ -f "$PROJECT_DIR/data/data.db" ]; then
        read -r -p "Migrate existing data/data.db now? (y/N): " migrate_response
        if [[ "$migrate_response" =~ ^[Yy]$ ]]; then
            migrate_after_install=1
        fi
    elif [ "${HMWZ_MIGRATE_SQLITE:-0}" = 1 ]; then
        migrate_after_install=1
    fi
    HMWZ_SKIP_INITIAL_SCHEMA="$migrate_after_install" \
        bash "$SCRIPT_DIR/install_postgresql.bash"
    if [ "$migrate_after_install" = 1 ]; then
        bash "$SCRIPT_DIR/migrate_database.bash"
    fi
fi

bash "$SCRIPT_DIR/install_service.bash"
if [ "$install_dashboard" = 1 ]; then
    bash "$SCRIPT_DIR/install_dashboard.bash"
fi

echo
echo "HmWz installation for instance '$instance_name' complete."
