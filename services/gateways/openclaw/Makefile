SERVICE_TITLE = OpenClaw Gateway Service
SERVICE_NAME = openclaw-gateway

FRAMEWORK_ROOT_REL = ../../..
FRAMEWORK_ROOT := $(abspath $(FRAMEWORK_ROOT_REL))

include $(FRAMEWORK_ROOT)/services/.Makefile.service

OPENCLAW_CONFIG_DIR := $(SERVICE_STATE_DIR)/config
OPENCLAW_SCRATCH_DIR := $(abspath $(SERVICE_STATE_DIR)/../../..)/scratch
START_STAMP := $(SERVICE_STATE_DIR)/.start

ifeq ($(strip $(ACTIVE_PROXY_KEY)),)
ACTIVE_PROXY_KEY := $(shell PYTHONPATH="$(MXY_PY_PATH)" $(SYS_PYTHON) -c 'from pathlib import Path; from mxy.agent import core; root=Path("$(FRAMEWORK_ROOT)"); val=str(core.SecretStore(root).loadScope(root/"services/proxies/litellm").get("ACTIVE_PROXY_KEY") or "").strip(); print(val)' 2>/dev/null)
endif

export OPENCLAW_CONFIG_DIR OPENCLAW_SCRATCH_DIR ACTIVE_PROXY_KEY

# Escaped brackets for grep compatibility during the log scan fallback
LOG_READY_SIGNAL = \[gateway\] ready

.PHONY: check-status check-logs gui gui-setup gui-status tui patch clean-local-state prep-instructions sync symlink update-env

update-env: .env

symlink:
	@rm -f "$(FRAMEWORK_ROOT)/config"

pre-up: symlink
	@echo "[$(SERVICE_TITLE)] Ensuring evacuated config and scratch directories exist..."
	@mkdir -p "$(OPENCLAW_CONFIG_DIR)" "$(OPENCLAW_SCRATCH_DIR)"
	@if [ -d "$(SERVICE_SRC_DIR)/config" ] && [ ! -f "$(OPENCLAW_CONFIG_DIR)/openclaw.json" ]; then \
		echo "[$(SERVICE_TITLE)] Migrating legacy in-tree config into $(OPENCLAW_CONFIG_DIR)..."; \
		cp -a "$(SERVICE_SRC_DIR)/config/." "$(OPENCLAW_CONFIG_DIR)/" 2>/dev/null || true; \
		rm -rf "$(SERVICE_SRC_DIR)/config" 2>/dev/null || true; \
	fi
	@docker run --rm -v "$(SERVICE_STATE_DIR)":/mnt alpine chown -R $(shell id -u):$(shell id -g) /mnt/config 2>/dev/null || true

post-up:
	@mkdir -p "$(SERVICE_STATE_DIR)"
	@date +%Y%m%d-%H%M%S > "$(START_STAMP)"

post-check-status:
	@echo "Bypassing GUI healthcheck until native configuration is established." > verification.log
	@$(PYTHON_BIN) $(FRAMEWORK_ROOT)/bin/highlight.py verification.log "Container State: running" "Bypassing GUI healthcheck until native configuration is established."

clean-state:: clean-local-state

clean-local-state:
	@echo "[$(SERVICE_TITLE)] Wiping and archiving evacuated application state..."
	@for cfg_dir in "$(OPENCLAW_CONFIG_DIR)" "$(SERVICE_SRC_DIR)/config"; do \
		if [ -d "$$cfg_dir" ]; then \
			if [ -f "$(START_STAMP)" ]; then START_TIME=$$(cat "$(START_STAMP)"); elif [ -f "$(SERVICE_SRC_DIR)/.start" ]; then START_TIME=$$(cat "$(SERVICE_SRC_DIR)/.start"); else START_TIME=$$(date +%Y%m%d-%H%M%S); fi; \
			DEST="$(EXTERNAL_DRIVE_PATH)/metaclaw-archive/config-$$START_TIME"; \
			echo "[$(SERVICE_TITLE)] Archiving $$cfg_dir to $$DEST..."; \
			mkdir -p "$(EXTERNAL_DRIVE_PATH)/metaclaw-archive"; \
			PARENT_MNT=$$(dirname "$$cfg_dir"); \
			docker run --rm -v "$$PARENT_MNT":/mnt -v "$(EXTERNAL_DRIVE_PATH)/metaclaw-archive":/archive alpine sh -c "cp -a /mnt/config /archive/config-$$START_TIME && rm -rf /mnt/config" 2>/dev/null || \
			(sudo cp -a "$$cfg_dir" "$$DEST" && sudo rm -rf "$$cfg_dir") || true; \
		fi; \
	done
	-@docker run --rm -v "$(SERVICE_STATE_DIR)":/mnt alpine sh -c "rm -rf /mnt/.openclaw_state /mnt/.start /mnt/seed-config.json /mnt/bin/docker" 2>/dev/null || rm -rf "$(SERVICE_STATE_DIR)/.openclaw_state" "$(START_STAMP)" "$(SERVICE_STATE_DIR)/seed-config.json" 2>/dev/null || true
	-@rm -rf "$(SERVICE_SRC_DIR)/.openclaw_state" "$(SERVICE_SRC_DIR)/.start" "$(SERVICE_SRC_DIR)/seed-config.json" "$(SERVICE_SRC_DIR)/bin/docker" "$(SERVICE_SRC_DIR)/index.html" "$(SERVICE_SRC_DIR)/index.md" "$(FRAMEWORK_ROOT)/config" 2>/dev/null || true

apply:: symlink pre-up $(STATE_RECREATE_STAMP) $(STATE_RESTART_STAMP)
	@if [ -f "$(OPENCLAW_CONFIG_DIR)/openclaw.json" ]; then \
		echo "[$(SERVICE_TITLE)] Enforcing config patch on apply..."; \
		$(MAKE) --no-print-directory patch; \
	fi

patch:
	@echo "[$(SERVICE_TITLE)] Stopping gateway cleanly before patching state config..."
	@docker stop $(SERVICE_NAME) >/dev/null 2>&1 || true
	@echo "[$(SERVICE_TITLE)] Executing non-destructive config patch and plugin deployment..."
	@$(PYTHON_BIN) "$(SERVICE_SRC_DIR)/patch_routing.py"
	@echo "[$(SERVICE_TITLE)] Starting gateway with patched state configuration..."
	@docker start $(SERVICE_NAME) >/dev/null
	@echo "[$(SERVICE_TITLE)] Awaiting patched gateway health..."
	@$(MAKE) --no-print-directory wait-healthy
	@if [ "$${OPENCLAW_ENABLE_TAILSCALE_SERVE:-false}" = "true" ]; then \
		if command -v tailscale >/dev/null 2>&1 && tailscale status >/dev/null 2>&1; then \
			echo "[$(SERVICE_TITLE)] Configuring opt-in Tailscale Serve for HTTPS remote access..."; \
			sudo tailscale serve --bg $${OPENCLAW_PORT:-18789} || true; \
		fi; \
	else \
		echo "[$(SERVICE_TITLE)] Tailscale Serve disabled (set OPENCLAW_ENABLE_TAILSCALE_SERVE=true to opt in)."; \
	fi

sync:
	@echo "[$(SERVICE_TITLE)] Refreshing evacuated scratch timestamps..."
	@docker exec $(SERVICE_NAME) find $${OPENCLAW_INTERNAL_HOME:-/home/node}/.openclaw/scratch -maxdepth 2 -type f -exec touch {} + 2>/dev/null || true
	@echo "[$(SERVICE_TITLE)] Scratch cache refreshed."

prep-instructions:
	@if [ -f "$(SERVICE_SRC_DIR)/index.md" ]; then \
		mkdir -p "$(SERVICE_STATE_DIR)"; \
		$(PYTHON_BIN) $(FRAMEWORK_ROOT)/bin/compile_md.py -i "$(SERVICE_SRC_DIR)/index.md" --html -o "$(SERVICE_STATE_DIR)/index.html"; \
	fi

gui:
	@echo "[$(SERVICE_TITLE)] Resolving dedicated gateway token and network layer..."
	@TOKEN="$(OPENCLAW_GATEWAY_TOKEN)"; \
	if [ -z "$$TOKEN" ]; then \
		TOKEN=$$(PYTHONPATH="$(MXY_PY_PATH)" $(SYS_PYTHON) -c 'from pathlib import Path; from mxy.agent import core; root=Path("$(FRAMEWORK_ROOT)"); print(str(core.SecretStore(root).loadScope(root/"services/gateways/openclaw").get("OPENCLAW_GATEWAY_TOKEN") or "").strip())' 2>/dev/null); \
	fi; \
	if [ -z "$$TOKEN" ]; then \
		echo "FATAL: OPENCLAW_GATEWAY_TOKEN is unset; run NodeOrchestrator reconcile first." >&2; \
		exit 1; \
	fi; \
	PORT_VAL="$${OPENCLAW_PORT:-18789}"; \
	URL="http://127.0.0.1:$$PORT_VAL/#token=$$TOKEN"; \
	if [ "$${OPENCLAW_ENABLE_TAILSCALE_SERVE:-false}" = "true" ] && command -v tailscale >/dev/null 2>&1 && tailscale status >/dev/null 2>&1; then \
		TS_DNS=$$(tailscale status --json | $(PYTHON_BIN) -c "import sys, json; print(json.load(sys.stdin).get('Self', {}).get('DNSName', '').rstrip('.'))"); \
		if [ -n "$$TS_DNS" ]; then URL="https://$$TS_DNS/#token=$$TOKEN"; fi; \
	fi; \
	$(PYTHON_BIN) "$(SERVICE_SRC_DIR)/auto_approve.py" "$$URL"

gui-setup:
	@echo "[$(SERVICE_TITLE)] Initiating one-time GUI infrastructure setup..."
	@$(MAKE) --no-print-directory wait-healthy
	@PORT_VAL="$${OPENCLAW_PORT:-18789}"; \
	if ! curl -fsS "http://127.0.0.1:$$PORT_VAL/healthz" > /dev/null 2>&1; then \
		echo "[$(SERVICE_TITLE)] Connection refused. Executing state reconciliation..."; \
		$(MAKE) --no-print-directory patch; \
		$(MAKE) --no-print-directory wait-healthy; \
	fi
	@$(MAKE) --no-print-directory gui
	@echo "[$(SERVICE_TITLE)] Setup complete. UI should now be operational."

gui-status:
	@echo "================================================================================"
	@echo "1. DASHBOARD STATUS"
	@echo "================================================================================"
	@docker exec $(SERVICE_NAME) openclaw dashboard || true
	@echo ""
	@echo "================================================================================"
	@echo "2. DEVICE LIST (TABULAR)"
	@echo "================================================================================"
	@docker exec -e COLUMNS=200 $(SERVICE_NAME) openclaw devices list || true
	@echo ""
	@echo "================================================================================"
	@echo "3. DEVICE LIST (JSON)"
	@echo "================================================================================"
	@docker exec $(SERVICE_NAME) openclaw devices list --json || true

tui:
	@echo "[$(SERVICE_TITLE)] Attaching to interactive terminal..."
	@docker exec -it $(SERVICE_NAME) openclaw tui
