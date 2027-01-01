SERVICE_TITLE = Ollama Runner Service
SERVICE_NAME = ollama-runner

FRAMEWORK_ROOT_REL = ../../..
FRAMEWORK_ROOT := $(abspath $(FRAMEWORK_ROOT_REL))

include $(FRAMEWORK_ROOT)/services/.Makefile.service

PID_FILE := $(SERVICE_STATE_DIR)/.ollama.pid
LEGACY_PID_FILE := $(SERVICE_SRC_DIR)/.ollama.pid
LOG_FILE := $(SERVICE_STATE_DIR)/ollama.log
OLLAMA_BIN := $(SERVICE_SRC_DIR)/bin/ollama

.PHONY: up down status models clean-state clobber-data check-logs wait-healthy pull-models apply

up:: $(OLLAMA_BIN)
	@mkdir -p "$(SERVICE_STATE_DIR)"
	@set -a; \
	[ -f "$(AGENT_STATE_DIR)/.env" ] && . "$(AGENT_STATE_DIR)/.env"; \
	[ -f "$(AGENT_STATE_DIR)/.env.cluster" ] && . "$(AGENT_STATE_DIR)/.env.cluster"; \
	[ -f "$(SERVICE_ENV_FILE)" ] && . "$(SERVICE_ENV_FILE)"; \
	set +a; \
	PORT_VAL="$${OLLAMA_PORT:-11434}"; \
	RAW_HOST="$${OLLAMA_HOST:-$${MESH_BIND_IP:-127.0.0.1}}"; \
	BIND_IP="$${RAW_HOST%%:*}"; \
	if [ -z "$$BIND_IP" ]; then BIND_IP="127.0.0.1"; fi; \
	if [ "$$(uname -s)" = "Linux" ] && [ "$$BIND_IP" != "127.0.0.1" ] && command -v sudo >/dev/null 2>&1 && command -v iptables >/dev/null 2>&1; then \
		sudo iptables -C INPUT -p tcp -s 172.16.0.0/12 --dport "$$PORT_VAL" -j ACCEPT 2>/dev/null || \
		sudo iptables -I INPUT 1 -p tcp -s 172.16.0.0/12 --dport "$$PORT_VAL" -j ACCEPT 2>/dev/null || true; \
	fi; \
	if [ -f "$(PID_FILE)" ] && ps -p $$(cat "$(PID_FILE)") > /dev/null 2>&1; then \
		echo "Ollama is already running (PID: $$(cat "$(PID_FILE)"))"; \
	else \
		echo "Cleaning up any orphaned processes before boot..."; \
		$(MAKE) --no-print-directory down; \
		echo "Starting Ollama natively on $$BIND_IP:$$PORT_VAL..."; \
		HOST_BIND="$$BIND_IP:$$PORT_VAL"; \
		KEEP_VAL="$${OLLAMA_KEEP_ALIVE:--1}"; \
		MODELS_DIR="$${EXTERNAL_DRIVE_PATH:-$(FRAMEWORK_ROOT)/external/metaclaw}/ollama-models"; \
		mkdir -p "$$MODELS_DIR"; \
		CUR_USER="$${USER:-$$(id -un)}"; \
		if [ "$$(uname -s)" = "Linux" ] && [ -e /dev/dri/renderD128 ] && [ ! -r /dev/dri/renderD128 ] && command -v sg >/dev/null 2>&1 && getent group render 2>/dev/null | grep -Eq "(^|[:,])$$CUR_USER(,|$$)"; then \
			echo "Activating newly assigned 'render' group via sg for Ollama daemon..."; \
			OLLAMA_HOST="$$HOST_BIND" OLLAMA_KEEP_ALIVE="$$KEEP_VAL" OLLAMA_VULKAN="$$OLLAMA_VULKAN" OLLAMA_IGPU_ENABLE="$$OLLAMA_IGPU_ENABLE" ROCR_VISIBLE_DEVICES="$$ROCR_VISIBLE_DEVICES" OLLAMA_MODELS="$$MODELS_DIR" nohup sg render -c "exec \"$(OLLAMA_BIN)\" serve" > "$(LOG_FILE)" 2>&1 < /dev/null & \
		else \
			OLLAMA_HOST="$$HOST_BIND" OLLAMA_KEEP_ALIVE="$$KEEP_VAL" OLLAMA_VULKAN="$$OLLAMA_VULKAN" OLLAMA_IGPU_ENABLE="$$OLLAMA_IGPU_ENABLE" ROCR_VISIBLE_DEVICES="$$ROCR_VISIBLE_DEVICES" OLLAMA_MODELS="$$MODELS_DIR" nohup "$(OLLAMA_BIN)" serve > "$(LOG_FILE)" 2>&1 < /dev/null & \
		fi; \
		echo $$! > "$(PID_FILE)"; \
	fi
	@$(MAKE) --no-print-directory pull-models

down::
	@echo "Stopping Ollama..."
	@for pf in "$(PID_FILE)" "$(LEGACY_PID_FILE)"; do \
		if [ -f "$$pf" ]; then \
			kill $$(cat "$$pf") 2>/dev/null || true; \
			rm -f "$$pf"; \
		fi; \
	done
	@if [ "$$(uname -s)" = "Linux" ] && command -v systemctl >/dev/null 2>&1 && systemctl is-active --quiet ollama 2>/dev/null; then \
		sudo -n systemctl stop ollama 2>/dev/null || true; \
	fi
	@if command -v pkill >/dev/null 2>&1; then \
		pkill -u "$$(id -u)" -TERM -x ollama 2>/dev/null || true; \
		for _i in 1 2 3 4 5 6 7 8 9 10; do \
			pgrep -u "$$(id -u)" -x ollama >/dev/null 2>&1 || break; \
			sleep 0.2; \
		done; \
		pkill -u "$$(id -u)" -9 -x ollama 2>/dev/null || true; \
	fi
	@PORT_VAL="$${OLLAMA_PORT:-11434}"; \
	ORPHAN=$$(lsof -t -i TCP:$$PORT_VAL -sTCP:LISTEN 2>/dev/null || true); \
	if [ -n "$$ORPHAN" ]; then \
		echo "Force killing orphaned listener on port $$PORT_VAL (PID: $$ORPHAN)..."; \
		kill -9 $$ORPHAN 2>/dev/null || true; \
	fi

status::
	@if [ -f "$(PID_FILE)" ] && ps -p $$(cat "$(PID_FILE)") > /dev/null 2>&1; then \
		echo "Ollama is RUNNING."; \
	elif [ -f "$(LEGACY_PID_FILE)" ] && ps -p $$(cat "$(LEGACY_PID_FILE)") > /dev/null 2>&1; then \
		echo "Ollama is RUNNING."; \
	else \
		echo "Ollama is STOPPED."; \
	fi

models::
	@set -a; \
	[ -f "$(AGENT_STATE_DIR)/.env" ] && . "$(AGENT_STATE_DIR)/.env"; \
	[ -f "$(AGENT_STATE_DIR)/.env.cluster" ] && . "$(AGENT_STATE_DIR)/.env.cluster"; \
	[ -f "$(SERVICE_ENV_FILE)" ] && . "$(SERVICE_ENV_FILE)"; \
	set +a; \
	OLLAMA_CLI="$(OLLAMA_BIN)"; \
	if [ ! -x "$$OLLAMA_CLI" ] && command -v ollama >/dev/null 2>&1; then \
		OLLAMA_CLI="$$(command -v ollama)"; \
	fi; \
	if [ -x "$$OLLAMA_CLI" ]; then \
		RAW_HOST="$${OLLAMA_HOST:-$${MESH_BIND_IP:-127.0.0.1}}"; \
		RAW_CLEAN="$${RAW_HOST#http://}"; \
		RAW_CLEAN="$${RAW_CLEAN#https://}"; \
		RAW_CLEAN="$${RAW_CLEAN%%/*}"; \
		PROBE_IP="$${RAW_CLEAN%%:*}"; \
		HOST_PORT=""; \
		case "$$RAW_CLEAN" in *:*) HOST_PORT="$${RAW_CLEAN##*:}" ;; esac; \
		PORT_VAL="$${OLLAMA_PORT:-$${HOST_PORT:-11434}}"; \
		if [ -z "$$PROBE_IP" ] || [ "$$PROBE_IP" = "0.0.0.0" ]; then PROBE_IP="127.0.0.1"; fi; \
		echo "=== Installed Ollama Models on $$(hostname) ($$PROBE_IP:$$PORT_VAL) ==="; \
		TERM=dumb NO_COLOR=1 OLLAMA_HOST="$$PROBE_IP:$$PORT_VAL" "$$OLLAMA_CLI" list 2>/dev/null || echo "Ollama daemon is not responding on $$PROBE_IP:$$PORT_VAL."; \
		echo ""; \
		echo "=== Active Models in VRAM (ollama ps) on $$(hostname) ==="; \
		TERM=dumb NO_COLOR=1 OLLAMA_HOST="$$PROBE_IP:$$PORT_VAL" "$$OLLAMA_CLI" ps 2>/dev/null || true; \
	else \
		echo "Ollama binary not installed on $$(hostname)."; \
	fi

check-logs::
	@echo "[$(SERVICE_TITLE)] Tailing last 5 lines of $(LOG_FILE)..."
	@tail -n 5 "$(LOG_FILE)" 2>/dev/null || echo "Log file not found."

post-check-status:
	@PORT_VAL="$${OLLAMA_PORT:-11434}"; \
	RAW_HOST="$${OLLAMA_HOST:-$${MESH_BIND_IP:-127.0.0.1}}"; \
	PROBE_IP="$${RAW_HOST%%:*}"; \
	if [ -z "$$PROBE_IP" ] || [ "$$PROBE_IP" = "0.0.0.0" ]; then PROBE_IP="127.0.0.1"; fi; \
	echo "Running diagnostic suite..."; \
	echo "--- 1. API Responsiveness ---" > verification.log; \
	curl -s "http://$$PROBE_IP:$$PORT_VAL/api/tags" | $(PYTHON_BIN) -c "import sys, json; data=json.load(sys.stdin); print(f'Models Loaded: {len(data.get(\"models\", []))}')" 2>/dev/null >> verification.log || echo "API unreachable." >> verification.log; \
	if grep -q "API unreachable" verification.log; then echo "FATAL: Ollama API unreachable."; exit 1; fi; \
	$(PYTHON_BIN) $(FRAMEWORK_ROOT)/bin/highlight.py verification.log "Models Loaded:"

clean-state:: down
	@echo "Scrubbing local runtime state..."
	@rm -f "$(LOG_FILE)" "$(PID_FILE)" "$(SERVICE_STATE_DIR)/verification.log" "$(SERVICE_STATE_DIR)/.updated"
	@rm -f "$(SERVICE_SRC_DIR)/ollama.log" "$(LEGACY_PID_FILE)" "$(SERVICE_SRC_DIR)/verification.log" "$(SERVICE_SRC_DIR)/index.html" "$(SERVICE_SRC_DIR)/.updated"

clobber-data:
	@if [ -n "$(EXTERNAL_DRIVE_PATH)" ]; then \
		echo "Purging Ollama models from external drive..."; \
		rm -rf "$(EXTERNAL_DRIVE_PATH)/ollama-models"; \
	fi

apply:: .env
	@echo "[$(SERVICE_TITLE)] Reconciling state..."
	@cd "$(SERVICE_SRC_DIR)" && AGENT_STATE_DIR="$(AGENT_STATE_DIR)" SERVICE_ENV_FILE="$(SERVICE_ENV_FILE)" chmod +x install.sh && AGENT_STATE_DIR="$(AGENT_STATE_DIR)" SERVICE_ENV_FILE="$(SERVICE_ENV_FILE)" ./install.sh
	@echo "[$(SERVICE_TITLE)] Bouncing daemon to apply new configuration..."
	@$(MAKE) --no-print-directory down
	@rm -f "$(SERVICE_STATE_DIR)/.updated" "$(SERVICE_SRC_DIR)/.updated"
	@$(MAKE) --no-print-directory up

$(OLLAMA_BIN):
	@echo "Downloading Ollama binary via install.sh..."
	@cd "$(SERVICE_SRC_DIR)" && mkdir -p ./bin && chmod +x install.sh && AGENT_STATE_DIR="$(AGENT_STATE_DIR)" SERVICE_ENV_FILE="$(SERVICE_ENV_FILE)" ./install.sh

wait-healthy:: status
	@echo "[$(SERVICE_TITLE)] Awaiting healthy state..."
	@PORT_VAL="$${OLLAMA_PORT:-11434}"; \
	RAW_HOST="$${OLLAMA_HOST:-$${MESH_BIND_IP:-127.0.0.1}}"; \
	PROBE_IP="$${RAW_HOST%%:*}"; \
	if [ -z "$$PROBE_IP" ] || [ "$$PROBE_IP" = "0.0.0.0" ]; then PROBE_IP="127.0.0.1"; fi; \
	attempt=1; \
	while [ $$attempt -le 30 ]; do \
		if curl -s "http://$$PROBE_IP:$$PORT_VAL/api/tags" > /dev/null; then \
			echo "[$(SERVICE_TITLE)] Status: HEALTHY."; \
			exit 0; \
		fi; \
		echo "[$(SERVICE_TITLE)] Status: starting. Retrying in 2s ($$attempt/30)..."; \
		sleep 2; \
		attempt=$$((attempt + 1)); \
	done; \
	echo "FATAL: [$(SERVICE_TITLE)] Failed to reach healthy state."; \
	cat "$(LOG_FILE)" 2>/dev/null || true; \
	exit 1

pull-models: wait-healthy
	@echo "[$(SERVICE_TITLE)] Validating and pulling assigned local models..."
	@$(PYTHON_BIN) "$(SERVICE_SRC_DIR)/pull_models.py" "$(FRAMEWORK_ROOT)"
