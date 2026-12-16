#!/usr/bin/env bash

HMWZ_DEFAULT_SERVICE_NAME="hmwz"

hmwz_service_config_file() {
    local config_home="${XDG_CONFIG_HOME:-${HOME:-}}"
    local instance="${HMWZ_INSTANCE:-production}"
    if [[ -z "$config_home" ]]; then
        echo "Error: HOME or XDG_CONFIG_HOME must be set to store the service name." >&2
        return 1
    fi
    if [ "$instance" = production ]; then
        printf '%s/hmwz/service_name' "${config_home%/}"
    else
        printf '%s/hmwz/%s/service_name' "${config_home%/}" "$instance"
    fi
}

hmwz_legacy_service_config_file() {
    local config_home="${XDG_CONFIG_HOME:-${HOME:-}}"
    local instance="${HMWZ_INSTANCE:-production}"
    if [[ -z "$config_home" ]]; then
        return 1
    fi
    if [ "$instance" = production ]; then
        printf '%s/hsbot/service_name' "${config_home%/}"
    else
        printf '%s/hsbot/%s/service_name' "${config_home%/}" "$instance"
    fi
}

hmwz_normalize_service_name() {
    local name="${1%.service}"
    if [[ ! "$name" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]]; then
        echo "Error: Invalid service name '$1'. Use letters, numbers, dots, underscores, or hyphens." >&2
        return 1
    fi
    printf '%s.service' "$name"
}

hmwz_resolve_service_name() {
    local requested="${1:-${HMWZ_SERVICE_NAME:-}}"
    local config_file
    local legacy_config_file

    config_file="$(hmwz_service_config_file)" || return 1
    legacy_config_file="$(hmwz_legacy_service_config_file)" || return 1
    if [[ -z "$requested" && -f "$config_file" ]]; then
        IFS= read -r requested < "$config_file" || true
    elif [[ -z "$requested" && -f "$legacy_config_file" ]]; then
        IFS= read -r requested < "$legacy_config_file" || true
    fi
    if [[ -z "$requested" ]]; then
        if [ "${HMWZ_INSTANCE:-production}" = production ]; then
            requested="$HMWZ_DEFAULT_SERVICE_NAME"
        else
            requested="${HMWZ_INSTANCE}-bot"
        fi
    fi
    hmwz_normalize_service_name "$requested"
}

hmwz_save_service_name() {
    local service_name="$1"
    local config_file
    config_file="$(hmwz_service_config_file)" || return 1

    mkdir -p -- "$(dirname -- "$config_file")"
    printf '%s\n' "$service_name" > "$config_file"
}
