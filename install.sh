#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

require_lxc() {
    if ! command -v lxc >/dev/null 2>&1; then
        echo "LXD and its lxc client are required. Install and initialize LXD first." >&2
        return 1
    fi
}

install_bot() {
    if ! command -v python3 >/dev/null 2>&1; then
        echo "Python 3 and its venv package are required." >&2
        return 1
    fi
    require_lxc || return 1
    python3 -m venv .venv || return 1
    .venv/bin/python -m pip install --upgrade pip || return 1
    .venv/bin/python -m pip install -r requirements.txt || return 1
    echo "TigerCloud installed. Set DISCORD_TOKEN in .env, then run .venv/bin/python bot.py"
    echo "Ensure this user can run lxc and LXD is initialized."
}

deploy_vps() {
    local choice image name
    require_lxc || return 1
    echo "Select VPS OS:"
    echo "1) Ubuntu 24.04"
    echo "2) Debian 12"
    echo "3) Back"
    read -r -p "Choice: " choice || return 1
    case "$choice" in
        1) image="images:ubuntu/24.04" ;;
        2) image="images:debian/12" ;;
        3) return 0 ;;
        *) echo "Invalid choice."; return 0 ;;
    esac
    read -r -p "Instance name (lowercase letters, digits and hyphens): " name || return 1
    if [[ ! $name =~ ^[a-z][a-z0-9-]{0,30}$ || $name == *- ]]; then
        echo "Invalid name: use 1–31 characters, start with a letter and do not end with a hyphen." >&2
        return 1
    fi
    lxc launch "$image" "tigercloud-$name" || return 1
    echo "Created tigercloud-$name. Manage it with /instances and /instance in Discord."
}

while true; do
    echo
    echo "TigerCloud VPS Manager • Made by Tiger_God947"
    echo "1) Install TigerCloud VPS Manager bot"
    echo "2) Deploy a VPS (select OS)"
    echo "3) Exit"
    read -r -p "Choice: " choice || exit 0
    case "$choice" in
        1) install_bot || echo "Bot installation failed." >&2 ;;
        2) deploy_vps || echo "VPS deployment failed." >&2 ;;
        3) exit 0 ;;
        *) echo "Invalid choice." ;;
    esac
done