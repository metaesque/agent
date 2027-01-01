SERVICE_TITLE = VictoriaLogs Aggregator Service
SERVICE_NAME = victorialogs-logger
DOCKER_SHELL_CMD = sh

FRAMEWORK_ROOT_REL = ../../..
FRAMEWORK_ROOT := $(abspath $(FRAMEWORK_ROOT_REL))

include $(FRAMEWORK_ROOT)/services/.Makefile.service

LOG_READY_SIGNAL = started VictoriaLogs in

post-up:
	@PORT_VAL="$${VICTORIALOGS_PORT:-9428}"; \
	BIND_IP="$${MESH_BIND_IP:-127.0.0.1}"; \
	if [ "$$(uname -s)" = "Linux" ] && [ "$$BIND_IP" != "127.0.0.1" ] && command -v sudo >/dev/null 2>&1 && command -v iptables >/dev/null 2>&1; then \
		for cidr in 100.64.0.0/10 172.16.0.0/12; do \
			sudo iptables -C INPUT -p tcp -s "$$cidr" --dport "$$PORT_VAL" -j ACCEPT 2>/dev/null || \
			sudo iptables -I INPUT 1 -p tcp -s "$$cidr" --dport "$$PORT_VAL" -j ACCEPT 2>/dev/null || true; \
			if sudo iptables -L DOCKER-USER >/dev/null 2>&1; then \
				sudo iptables -C DOCKER-USER -p tcp -s "$$cidr" --dport "$$PORT_VAL" -j ACCEPT 2>/dev/null || \
				sudo iptables -I DOCKER-USER 1 -p tcp -s "$$cidr" --dport "$$PORT_VAL" -j ACCEPT 2>/dev/null || true; \
			fi; \
		done; \
	fi

post-check-status:
	@PROBE_HOST="$${MESH_BIND_IP:-127.0.0.1}"; \
	PORT_VAL="$${VICTORIALOGS_PORT:-9428}"; \
	echo "Running diagnostic suite..."; \
	echo "--- 1. HTTP API Health ---" > verification.log; \
	curl -s "http://$$PROBE_HOST:$$PORT_VAL/health" >> verification.log || echo "CONNECTION_FAILED" >> verification.log; \
	echo "" >> verification.log; \
	if grep -q "CONNECTION_FAILED" verification.log; then echo "FATAL: VictoriaLogs API is unreachable."; exit 1; fi; \
	if ! grep -q "OK" verification.log; then echo "FATAL: VictoriaLogs health endpoint returned unexpected state."; exit 1; fi; \
	$(PYTHON_BIN) $(FRAMEWORK_ROOT)/bin/highlight.py verification.log "OK"

clobber-data:
	@if [ -z "$(EXTERNAL_DRIVE_PATH)" ]; then echo "FATAL: EXTERNAL_DRIVE_PATH is undefined."; exit 1; fi
	@echo "[$(SERVICE_TITLE)] Purging external VictoriaLogs database..."
	@rm -rf $(EXTERNAL_DRIVE_PATH)/victorialogs-data
