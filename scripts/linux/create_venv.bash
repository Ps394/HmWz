#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd -- "$SCRIPT_DIR/../.." && pwd)"
source "$SCRIPT_DIR/common.bash"
cd "$PROJECT_DIR"

hmwz_require_non_root

case "$PROJECT_DIR" in
    /mnt/[a-zA-Z]/*)
        echo "Error: HmWz cannot create a reliable Linux virtual environment on a Windows-mounted path: $PROJECT_DIR" >&2
        echo "Clone the repository into a native WSL filesystem, for example ~/HmWz, and run the installer there." >&2
        echo "The same limitation applies to /mnt/c, /mnt/d, and other DrvFS-mounted drives." >&2
        exit 1
        ;;
esac

python_ready() {
    command -v python3 >/dev/null 2>&1 \
        && python3 -c 'import sys; raise SystemExit(sys.version_info < (3, 12))' \
        && python3 -m venv --help >/dev/null 2>&1
}

if ! python_ready; then
    hmwz_require_commands sudo
    echo "Installing Python 3.12+ and virtual-environment support..."
    sudo apt-get update
    sudo apt-get install -y python3 python3-venv openssl
fi

if ! python3 -c 'import sys; print("Using Python {}.{}".format(*sys.version_info[:2])); raise SystemExit(sys.version_info < (3, 12))'; then
    echo "Error: Python 3.12 or newer is required." >&2
    exit 1
fi

if [ -x venv/bin/python ] \
    && venv/bin/python -c 'import sys; raise SystemExit(sys.version_info < (3, 12))' \
    && venv/bin/python -m pip --version >/dev/null 2>&1; then
    echo "Virtual environment already exists; skipping creation."
elif [ -e venv ]; then
    echo "Error: The existing venv is incomplete or uses an incompatible Python version." >&2
    echo "After confirming that it only contains this project's environment, remove it:" >&2
    echo "  rm -rf $PROJECT_DIR/venv" >&2
    exit 1
else
    python3 -m venv venv
fi

if [ ! -x venv/bin/python ]; then
    echo "Error: venv/bin/python was not created successfully." >&2
    exit 1
fi

echo "Virtual environment is ready at $PROJECT_DIR/venv."
