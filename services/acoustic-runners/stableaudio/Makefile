SERVICE_TITLE = Stable Audio Acoustic Runner
SERVICE_NAME = stableaudio-acoustic-runner
DOCKER_SHELL_CMD = /bin/bash

FRAMEWORK_ROOT_REL = ../../..
FRAMEWORK_ROOT := $(abspath $(FRAMEWORK_ROOT_REL))

include $(FRAMEWORK_ROOT)/services/.Makefile.service

HOST_VIDEO_GID := $(or $(shell getent group video 2>/dev/null | cut -d: -f3),44)
HOST_RENDER_GID := $(or $(shell getent group render 2>/dev/null | cut -d: -f3),$(HOST_VIDEO_GID))
export HOST_VIDEO_GID HOST_RENDER_GID

ifneq ($(strip $(STABLEAUDIO_COMPOSE_FILE)),)
COMPOSE_FILE := $(STABLEAUDIO_COMPOSE_FILE)
export COMPOSE_FILE
endif

LOG_READY_SIGNAL = Serving on

post-check-status:
	@PROBE_HOST="$${MESH_BIND_IP:-127.0.0.1}"; \
	PORT_VAL="$${STABLEAUDIO_PORT:-5000}"; \
	echo "Running diagnostic suite..."; \
	echo "--- 1. HTTP API Health ---" > verification.log; \
	curl -s -o /dev/null -w "%{http_code}" "http://$$PROBE_HOST:$$PORT_VAL/" >> verification.log || echo "CONNECTION_FAILED" >> verification.log; \
	echo "" >> verification.log; \
	if grep -q "CONNECTION_FAILED" verification.log; then echo "FATAL: Stable Audio API is unreachable."; exit 1; fi; \
	if ! grep -q "200" verification.log; then echo "FATAL: Stable Audio returned an unexpected HTTP status."; exit 1; fi; \
	$(PYTHON_BIN) $(FRAMEWORK_ROOT)/bin/highlight.py verification.log "200"

clobber-data:
	@if [ -z "$(EXTERNAL_DRIVE_PATH)" ]; then echo "FATAL: EXTERNAL_DRIVE_PATH is undefined."; exit 1; fi
	@echo "[$(SERVICE_TITLE)] Purging external Stable Audio data..."
	@rm -rf "$(EXTERNAL_DRIVE_PATH)/stableaudio-models"
