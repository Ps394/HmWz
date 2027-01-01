#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.bash"

instance="$(hmwz_instance_name)"
if [ "$instance" = production ]; then
    config_dir="$HOME/.config/hmwz"
    legacy_config="$HOME/.config/hsbot/config"
else
    config_dir="$HOME/.config/hmwz/$instance"
    legacy_config="$HOME/.config/hsbot/$instance/config"
fi
mkdir -p "$config_dir"
chmod 700 "$config_dir"
if [ ! -f "$config_dir/config" ] && [ -f "$legacy_config" ]; then
    cp "$legacy_config" "$config_dir/config"
fi
umask 077
touch "$config_dir/config"
chmod 600 "$config_dir/config"
if ! grep -q "^HMWZ_API_TOKEN=" "$config_dir/config"; then
    hmwz_set_env_value "$config_dir/config" HMWZ_API_TOKEN "HmWz-Token"
fi
chmod 600 "$config_dir/config"

if [ ! -t 0 ]; then
    echo "No interactive terminal; skipping optional Discord bot-token configuration."
    echo "Created or preserved HMWZ_API_TOKEN in $config_dir/config."
    exit 0
fi

read -r -p "Configure a bot token now? (y/N): " response
if [[ ! "$response" =~ ^[Yy]$ ]]; then
    echo "Skipping bot-token configuration."
    exit 0
fi

read -r -s -p "Discord bot token: " token
echo
if [ -z "$token" ]; then
    echo "No token entered; skipping token configuration."
    exit 0
fi

hmwz_set_env_value "$config_dir/config" HMWZ_BOT_TOKEN "$token"
echo "Legacy WZ_BOT_TOKEN entries remain readable but are no longer written."
chmod 600 "$config_dir/config"
unset token

echo "Bot token stored with user-only permissions in $config_dir/config."
echo "API token is stored alongside it; replace the HmWz-Token placeholder before enabling the API."
