SERVICE_TITLE = Docker-out-of-Docker Sandbox
SERVICE_NAME = docker-dood-sandbox

FRAMEWORK_ROOT_REL = ../../..
FRAMEWORK_ROOT := $(abspath $(FRAMEWORK_ROOT_REL))

include $(FRAMEWORK_ROOT)/services/.Makefile.service

AGENT_SCRATCH_DIR ?= $(abspath $(SERVICE_STATE_DIR)/../../..)/scratch
export AGENT_SCRATCH_DIR

pre-up:
	@if [ -z "$(AGENT_SCRATCH_DIR)" ]; then \
		echo "FATAL: AGENT_SCRATCH_DIR is empty."; \
		exit 1; \
	fi
	@mkdir -p "$(AGENT_SCRATCH_DIR)"

post-check-status:
	@echo "Running diagnostic suite..."
	@echo "--- 1. Sandbox Containment Check ---" > verification.log
	@NET_MODE=$$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$(SERVICE_NAME)" 2>/dev/null || true); \
	RO_ROOT=$$(docker inspect -f '{{.HostConfig.ReadonlyRootfs}}' "$(SERVICE_NAME)" 2>/dev/null || true); \
	echo "NetworkMode=$$NET_MODE" >> verification.log; \
	echo "ReadonlyRootfs=$$RO_ROOT" >> verification.log; \
	if [ "$$NET_MODE" != "none" ] || [ "$$RO_ROOT" != "true" ]; then \
		echo "FAIL: Sandbox containment check failed (NetworkMode=$$NET_MODE, ReadonlyRootfs=$$RO_ROOT)." >> verification.log; \
		cat verification.log; \
		exit 1; \
	fi; \
	echo "SUCCESS: Sandbox is active, read-only, and network-isolated." >> verification.log
	@$(PYTHON_BIN) $(FRAMEWORK_ROOT)/bin/highlight.py verification.log "SUCCESS: Sandbox is active, read-only, and network-isolated."
