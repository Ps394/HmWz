#!/usr/bin/env bash

hmwz_require_non_root() {
    if [ "$(id -u)" -eq 0 ]; then
        echo "Error: Run this script as the project user, not as root." >&2
        return 1
    fi
}

hmwz_require_commands() {
    local command
    for command in "$@"; do
        if ! command -v "$command" >/dev/null 2>&1; then
            echo "Error: Required command '$command' is not available." >&2
            return 1
        fi
    done
}

hmwz_sql_identifier() {
    local identifier="$1"
    if [[ ! "$identifier" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]]; then
        echo "Error: Unsafe PostgreSQL identifier '$identifier'." >&2
        return 1
    fi
    printf '%s' "$identifier"
}

hmwz_normalize_dashboard_service_name() {
    local name="${1%.service}"
    if [[ ! "$name" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]]; then
        echo "Error: Invalid service name '$1'." >&2
        return 1
    fi
    printf '%s' "$name"
}

hmwz_random_secret() {
    openssl rand -hex "${1:-32}"
}

hmwz_urlencode() {
    python3 -c \
        'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1], safe=""))' \
        "$1"
}

hmwz_password_from_env_file() {
    local file="$1"
    local key="$2"
    local url
    [ -f "$file" ] || return 0
    url="$(grep "^${key}=" "$file" | tail -n 1 | cut -d= -f2- || true)"
    if [[ -z "$url" ]]; then
        return 0
    fi
    python3 - "$url" <<'PY'
from urllib.parse import unquote, urlparse
import sys

print(unquote(urlparse(sys.argv[1]).password or ""))
PY
}

hmwz_read_secret() {
    local variable="$1"
    local prompt="$2"
    local value="${!variable:-}"
    if [[ -z "$value" && -t 0 ]]; then
        read -r -s -p "$prompt" value
        echo >&2
    fi
    printf '%s' "$value"
}

hmwz_set_env_value() {
    local file="$1"
    local key="$2"
    local value="$3"
    local temporary
    temporary="$(mktemp)"
    if [ -f "$file" ]; then
        grep -v "^${key}=" "$file" > "$temporary" || true
    fi
    printf '%s=%s\n' "$key" "$value" >> "$temporary"
    install -m 0600 "$temporary" "$file"
    rm -f "$temporary"
}
