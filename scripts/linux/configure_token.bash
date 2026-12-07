#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/common.bash"

if [ ! -t 0 ]; then
    echo "No interactive terminal; skipping optional bot-token configuration."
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

instance="$(hmwz_instance_name)"
if [ "$instance" = production ]; then
    config_dir="$HOME/.config/hsbot"
else
    config_dir="$HOME/.config/hsbot/$instance"
fi
mkdir -p "$config_dir"
chmod 700 "$config_dir"
umask 077
touch "$config_dir/config"
chmod 600 "$config_dir/config"
hmwz_set_env_value "$config_dir/config" WZ_BOT_TOKEN "$token"
chmod 600 "$config_dir/config"
unset token

echo "Bot token stored with user-only permissions in $config_dir/config."
