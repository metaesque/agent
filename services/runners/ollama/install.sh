#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
FRAMEWORK_ROOT="$(cd "$SCRIPT_DIR/../../.." && pwd)"
DEFAULT_STATE_DIR="$(cd "$FRAMEWORK_ROOT/../../../.." 2>/dev/null && pwd)/state/agent"

if [ -n "${AGENT_STATE_DIR:-}" ] && [ -f "$AGENT_STATE_DIR/.env" ]; then
    set -a && . "$AGENT_STATE_DIR/.env" && set +a
elif [ -f "$DEFAULT_STATE_DIR/.env" ]; then
    set -a && . "$DEFAULT_STATE_DIR/.env" && set +a
elif [ -f "$FRAMEWORK_ROOT/.env" ]; then
    set -a && . "$FRAMEWORK_ROOT/.env" && set +a
fi

if [ -n "${SERVICE_ENV_FILE:-}" ] && [ -f "$SERVICE_ENV_FILE" ]; then
    set -a && . "$SERVICE_ENV_FILE" && set +a
elif [ -n "${AGENT_STATE_DIR:-}" ] && [ -f "$AGENT_STATE_DIR/services/runners/ollama/.env" ]; then
    set -a && . "$AGENT_STATE_DIR/services/runners/ollama/.env" && set +a
elif [ -f "$DEFAULT_STATE_DIR/services/runners/ollama/.env" ]; then
    set -a && . "$DEFAULT_STATE_DIR/services/runners/ollama/.env" && set +a
elif [ -f "$SCRIPT_DIR/.env" ]; then
    set -a && . "$SCRIPT_DIR/.env" && set +a
fi

OS_NAME="$(uname -s)"
ARCH="$(uname -m)"

ensure_linux_vulkan_prereqs() {
    if [ "$OS_NAME" != "Linux" ]; then
        return 0
    fi
    case "${OLLAMA_VULKAN:-}" in
        1|true|TRUE|yes|YES) ;;
        *) return 0 ;;
    esac

    if command -v dpkg >/dev/null 2>&1 && command -v apt-get >/dev/null 2>&1; then
        if ! dpkg -s libvulkan1 mesa-vulkan-drivers >/dev/null 2>&1; then
            echo "Installing Linux Vulkan loader and Mesa RADV drivers (libvulkan1, mesa-vulkan-drivers)..."
            sudo DEBIAN_FRONTEND=noninteractive apt-get update -qq
            sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq libvulkan1 mesa-vulkan-drivers
        fi
    fi

    CURRENT_USER="${USER:-$(id -un)}"
    if [ -d "/dev/dri" ] && command -v getent >/dev/null 2>&1 && command -v usermod >/dev/null 2>&1; then
        USER_GROUPS=" $(id -nG "$CURRENT_USER" 2>/dev/null || true) "
        for grp in render video; do
            if getent group "$grp" >/dev/null 2>&1; then
                case "$USER_GROUPS" in
                    *" $grp "*) ;;
                    *)
                        echo "Adding user '$CURRENT_USER' to GPU device group '$grp'..."
                        sudo usermod -aG "$grp" "$CURRENT_USER"
                        ;;
                esac
            fi
        done
    fi
}

case "$OS_NAME" in
    Linux)
        if [ "$ARCH" = "x86_64" ]; then
            OLLAMA_ARCH="amd64"
        elif [ "$ARCH" = "aarch64" ] || [ "$ARCH" = "arm64" ]; then
            OLLAMA_ARCH="arm64"
        else
            echo "Unsupported Linux architecture: $ARCH"
            exit 1
        fi
        ;;
    Darwin)
        if [ "$ARCH" = "arm64" ] || [ "$ARCH" = "x86_64" ]; then
            OLLAMA_ARCH="$ARCH"
        else
            echo "Unsupported Darwin architecture: $ARCH"
            exit 1
        fi
        ;;
    *)
        echo "Unsupported operating system: $OS_NAME"
        exit 1
        ;;
esac

ensure_linux_vulkan_prereqs

mkdir -p "$SCRIPT_DIR/bin"
cd "$SCRIPT_DIR/bin"

if [ -z "${OLLAMA_VERSION:-}" ]; then
    echo "Fetching latest Ollama release version from GitHub API..."
    LATEST_RELEASE="$(curl -fsSL https://api.github.com/repos/ollama/ollama/releases/latest | grep '"tag_name":' | sed -E 's/.*"v([^"]+)".*/\1/')"
    if [ -z "$LATEST_RELEASE" ]; then
        echo "Failed to fetch latest Ollama version."
        exit 1
    fi
    OLLAMA_VERSION="$LATEST_RELEASE"
fi

if [ -x "./ollama" ]; then
    CURRENT_VERSION="$(./ollama --version 2>/dev/null | grep -i "version" | tail -n 1 | awk '{print $NF}' | sed 's/^v//' || true)"
    if [ "$CURRENT_VERSION" = "$OLLAMA_VERSION" ]; then
        echo "Ollama v$OLLAMA_VERSION is already installed in $SCRIPT_DIR/bin."
        exit 0
    fi
    echo "Updating Ollama from v${CURRENT_VERSION:-unknown} to v$OLLAMA_VERSION..."
else
    echo "Downloading Ollama v$OLLAMA_VERSION for $OS_NAME ($OLLAMA_ARCH)..."
fi

rm -rf tmp_extract ollama.archive
mkdir -p tmp_extract

BASE_URL="https://github.com/ollama/ollama/releases/download/v${OLLAMA_VERSION}"
if [ "$OS_NAME" = "Darwin" ]; then
    if curl -fsSL -o ollama.archive "${BASE_URL}/ollama-darwin.tgz"; then
        tar xzf ollama.archive -C tmp_extract
    elif curl -fsSL -o ollama.archive "${BASE_URL}/Ollama-darwin.zip"; then
        unzip -q ollama.archive -d tmp_extract
    else
        echo "Failed to download Darwin Ollama v${OLLAMA_VERSION} release archive."
        rm -rf tmp_extract ollama.archive
        exit 1
    fi

    if [ -f "tmp_extract/ollama" ]; then
        mv tmp_extract/ollama ./ollama
    elif [ -f "tmp_extract/bin/ollama" ]; then
        mv tmp_extract/bin/ollama ./ollama
    elif [ -f "tmp_extract/Ollama.app/Contents/Resources/ollama" ]; then
        mv "tmp_extract/Ollama.app/Contents/Resources/ollama" ./ollama
    else
        echo "Darwin archive extracted without expected ollama binary."
        rm -rf tmp_extract ollama.archive
        exit 1
    fi
else
    if curl -fsSL -o ollama.archive "${BASE_URL}/ollama-linux-${OLLAMA_ARCH}.tar.zst"; then
        tar xf ollama.archive -C tmp_extract
    elif curl -fsSL -o ollama.archive "${BASE_URL}/ollama-linux-${OLLAMA_ARCH}.tgz"; then
        tar xzf ollama.archive -C tmp_extract
    else
        echo "Failed to download Linux Ollama v${OLLAMA_VERSION} binary archive."
        rm -rf tmp_extract ollama.archive
        exit 1
    fi

    if [ -f "/usr/local/bin/ollama" ]; then
        echo "WARNING: Removing global /usr/local/bin/ollama daemon to prevent port conflicts..."
        sudo rm -f /usr/local/bin/ollama
        sudo systemctl stop ollama 2>/dev/null || true
        sudo systemctl disable ollama 2>/dev/null || true
    fi
    if [ -d "/usr/local/lib/ollama" ]; then
        sudo rm -rf /usr/local/lib/ollama
    fi
    if command -v getent >/dev/null 2>&1 && getent group ollama >/dev/null 2>&1; then
        sudo userdel -r ollama 2>/dev/null || true
        sudo groupdel ollama 2>/dev/null || true
    fi

    if [ -f "tmp_extract/bin/ollama" ]; then
        mv tmp_extract/bin/ollama ./ollama
    elif [ -f "tmp_extract/ollama" ]; then
        mv tmp_extract/ollama ./ollama
    else
        echo "Linux archive extracted without expected ollama binary."
        rm -rf tmp_extract ollama.archive
        exit 1
    fi

    mkdir -p "$SCRIPT_DIR/lib"
    if [ -d "tmp_extract/lib/ollama" ]; then
        rm -rf "$SCRIPT_DIR/lib/ollama"
        mv tmp_extract/lib/ollama "$SCRIPT_DIR/lib/"
    fi
fi

rm -rf tmp_extract ollama.archive
chmod +x ./ollama
echo "Ollama v$OLLAMA_VERSION installation complete ($OS_NAME/$OLLAMA_ARCH)."
