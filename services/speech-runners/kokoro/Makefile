SERVICE_TITLE = Kokoro Speech Runner
SERVICE_NAME = kokoro-speech-runner
DOCKER_SHELL_CMD = /bin/bash

FRAMEWORK_ROOT_REL = ../../..
FRAMEWORK_ROOT := $(abspath $(FRAMEWORK_ROOT_REL))

include $(FRAMEWORK_ROOT)/services/.Makefile.service

LOG_READY_SIGNAL = Application startup complete

post-check-status:
	@PROBE_HOST="$${MESH_BIND_IP:-127.0.0.1}"; \
	PORT_VAL="$${KOKORO_PORT:-8880}"; \
	echo "Running diagnostic suite..."; \
	echo "--- 1. HTTP API Health ---" > verification.log; \
	curl -s -o /dev/null -w "%{http_code}" "http://$$PROBE_HOST:$$PORT_VAL/docs" >> verification.log || echo "CONNECTION_FAILED" >> verification.log; \
	echo "" >> verification.log; \
	if grep -q "CONNECTION_FAILED" verification.log; then echo "FATAL: Kokoro API is unreachable."; exit 1; fi; \
	if ! grep -q "200" verification.log; then echo "FATAL: Kokoro returned an unexpected HTTP status."; exit 1; fi; \
	$(PYTHON_BIN) $(FRAMEWORK_ROOT)/bin/highlight.py verification.log "200"

clobber-data:
	@echo "[$(SERVICE_TITLE)] No persistent data to clobber."
