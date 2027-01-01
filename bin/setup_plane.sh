#!/bin/bash
# ==============================================================================
# Meta(Agent): Headless Node Bootstrapper
# ==============================================================================
# Initializes a clean Ubuntu Server node: sets hostname, installs core packages,
# provisions GitHub deployment keys, clones uniform metaxy + agent worktrees,
# configures swap and DGX Spark overrides, installs Docker, and joins Tailscale.

set -e

SCRIPT_PATH=$(readlink -f "$0")
SSH_HOST_ALIAS="metaesque.ssh"

# ==============================================================================
# MODE 1: LOCAL DEPLOYMENT ORCHESTRATOR
# Executed from laptop: ./bin/setup_plane.sh --deploy user@192.168.1.50 spark2
# ==============================================================================
if [ "$1" = "--deploy" ]; then
    if [ -z "$2" ] || [ -z "$3" ]; then
        echo "Usage: ./bin/setup_plane.sh --deploy [ssh-user]@[lan-ip] [new-hostname]"
        echo "Example: ./bin/setup_plane.sh --deploy operator@192.168.0.105 spark2"
        exit 1
    fi
    TARGET="$2"
    NEW_HOSTNAME="$3"

    echo "################################################################################"
    echo "# META(AGENT) REMOTE DEPLOYMENT ORCHESTRATOR"
    echo "################################################################################"
    echo "[1/4] Copying bootstrap script to $TARGET..."
    if ! scp -o StrictHostKeyChecking=accept-new "$SCRIPT_PATH" "$TARGET:/tmp/setup_plane.sh"; then
        echo "FATAL ERROR: Failed to copy setup script to $TARGET."
        exit 1
    fi

    echo "[2/4] Executing Phase 1 (System, Git Worktrees, Docker) on $TARGET..."
    if ! ssh -o StrictHostKeyChecking=accept-new -t "$TARGET" "bash /tmp/setup_plane.sh --phase1 $NEW_HOSTNAME"; then
        echo "FATAL ERROR: Phase 1 execution failed on $TARGET."
        exit 1
    fi

    echo "[3/4] Reconnecting with refreshed group memberships for Phase 2 (Tailscale)..."
    if ! ssh -o StrictHostKeyChecking=accept-new -t "$TARGET" "bash /tmp/setup_plane.sh --phase2"; then
        echo "FATAL ERROR: Phase 2 (Tailscale) failed on $TARGET."
        exit 1
    fi

    echo "################################################################################"
    echo "# DEPLOYMENT TO $NEW_HOSTNAME COMPLETE"
    echo "################################################################################"
    read -r -p "SSH into Control Node now to run 'make setup'? [y/N]: " ssh_choice
    if [[ "$ssh_choice" =~ ^[Yy]$ ]]; then
        read -r -p "Enter Control Node SSH target (e.g., operator@control): " control_target
        ssh -o StrictHostKeyChecking=accept-new -t "$control_target" "cd ~/workspace/src/projects/agent && make setup"
    else
        echo "Run 'make setup' on your Control Node to register $NEW_HOSTNAME."
    fi
    exit 0
fi

# ==============================================================================
# MODE 2: REMOTE PHASE 1 (Host Config, Uniform Worktrees, Docker)
# ==============================================================================
if [ "$1" = "--phase1" ]; then
    NEW_HOSTNAME="$2"
    if [ -z "$NEW_HOSTNAME" ]; then
        echo "Error: Hostname must be provided for Phase 1."
        exit 1
    fi

    echo "################################################################################"
    echo "# PHASE 1: SYSTEM INITIALIZATION ($NEW_HOSTNAME)"
    echo "################################################################################"

    sudo hostnamectl set-hostname "$NEW_HOSTNAME"
    if grep -q "127.0.1.1" /etc/hosts; then
        sudo sed -i "s/^127.0.1.1.*/127.0.1.1       $NEW_HOSTNAME/g" /etc/hosts
    else
        echo "127.0.1.1       $NEW_HOSTNAME" | sudo tee -a /etc/hosts >/dev/null
    fi

    sudo apt-get update
    sudo apt-get install -y make python3-venv python3-pip git curl netcat-openbsd jq

    KEY_PATH="$HOME/.ssh/id_ed25519_metaesque"
    if [ ! -f "$KEY_PATH" ]; then
        echo "[*] Generating SSH deployment key..."
        ssh-keygen -t ed25519 -C "headless-node@example.com" -f "$KEY_PATH" -N ""
        echo "================================================================================"
        echo "ACTION REQUIRED: Register this public key on GitHub before continuing:"
        cat "${KEY_PATH}.pub"
        echo "================================================================================"
        read -r -p "Press Enter AFTER adding the key to GitHub..."
    fi

    SSH_CONFIG="$HOME/.ssh/config"
    if ! grep -q "Host ${SSH_HOST_ALIAS}" "$SSH_CONFIG" 2>/dev/null; then
        mkdir -p "$HOME/.ssh"
        cat <<EOF >> "$SSH_CONFIG"

# Meta(Agent) Public Repository Routing
Host ${SSH_HOST_ALIAS}
    HostName github.com
    User git
    IdentityFile $KEY_PATH
    IdentitiesOnly yes
EOF
        chmod 600 "$SSH_CONFIG"
    fi

    PROJECTS_DIR="$HOME/workspace/src/projects"
    AGENT_DIR="$PROJECTS_DIR/agent"
    ssh-keyscan -t ed25519 github.com >> "$HOME/.ssh/known_hosts" 2>/dev/null || true
    if [ ! -d "$PROJECTS_DIR/.git" ]; then
        mkdir -p "$(dirname "$PROJECTS_DIR")"
        git clone "git@${SSH_HOST_ALIAS}:metaesque/metaxy.git" "$PROJECTS_DIR"
    fi
    if [ ! -d "$AGENT_DIR/.git" ]; then
        git clone "git@${SSH_HOST_ALIAS}:metaesque/agent.git" "$AGENT_DIR"
    fi
    if [ ! -e "$HOME/repo" ]; then
        ln -s workspace/src/projects/agent "$HOME/repo"
    fi

    SWAP_FILE="/swapfile"
    if ! swapon --show | grep -q "^${SWAP_FILE}"; then
        echo "[*] Provisioning 32GB swapfile..."
        sudo fallocate -l 32G "${SWAP_FILE}" 2>/dev/null || \
            sudo dd if=/dev/zero of="${SWAP_FILE}" bs=1G count=32 status=progress
        sudo chmod 600 "${SWAP_FILE}"
        sudo mkswap "${SWAP_FILE}"
        sudo swapon "${SWAP_FILE}"
        if ! grep -q "${SWAP_FILE}" /etc/fstab; then
            echo "${SWAP_FILE} none swap sw 0 0" | sudo tee -a /etc/fstab >/dev/null
        fi
    fi

    if [ -f /etc/os-release ] && grep -qi "dgx" /etc/os-release; then
        echo "[*] NVIDIA DGX OS detected. Applying Superchip overrides..."
        sudo systemctl mask sleep.target suspend.target hibernate.target hybrid-sleep.target
        sudo apt-get install -y iptables
        sudo update-alternatives --set iptables /usr/sbin/iptables-legacy
        sudo update-alternatives --set ip6tables /usr/sbin/ip6tables-legacy
        if command -v nvidia-ctk >/dev/null 2>&1; then
            sudo nvidia-ctk runtime configure --runtime=docker || true
        fi
    fi

    cd "$AGENT_DIR" && make install-docker
    echo "Phase 1 complete."
    exit 0
fi

# ==============================================================================
# MODE 3: REMOTE PHASE 2 (Tailscale Overlay Mesh)
# ==============================================================================
if [ "$1" = "--phase2" ]; then
    echo "################################################################################"
    echo "# PHASE 2: OVERLAY NETWORK INITIALIZATION"
    echo "################################################################################"
    if ! command -v tailscale >/dev/null 2>&1; then
        curl -fsSL https://tailscale.com/install.sh | sh
    fi
    sudo tailscale up --ssh
    echo "Phase 2 complete."
    exit 0
fi

echo "Usage: ./bin/setup_plane.sh --deploy [ssh-user]@[lan-ip] [new-hostname]"
exit 1
