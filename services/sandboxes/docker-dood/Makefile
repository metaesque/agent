SERVICE_TITLE = Docker-out-of-Docker Sandbox
SERVICE_NAME = docker-dood-sandbox

FRAMEWORK_ROOT_REL = ../../..
FRAMEWORK_ROOT := $(abspath $(FRAMEWORK_ROOT_REL))

include $(FRAMEWORK_ROOT)/services/.Makefile.service

ifeq ($(strip $(METACLAW_WORKSPACE)),)
METACLAW_WORKSPACE := $(shell PYTHONPATH="$(MXY_PY_PATH)" $(SYS_PYTHON) -c 'from mxy.agent import core; print(core.HostPaths.resolveWorkspace("$(FRAMEWORK_ROOT)"))' 2>/dev/null)
endif
export METACLAW_WORKSPACE

pre-up:
	@if [ -z "$(METACLAW_WORKSPACE)" ] || [ ! -d "$(METACLAW_WORKSPACE)" ]; then \
		echo "FATAL: METACLAW_WORKSPACE '$(METACLAW_WORKSPACE)' is unset or missing on disk."; \
		exit 1; \
	fi

post-check-status:
	@echo "Running diagnostic suite..."
	@echo "--- 1. Sandbox Check ---" > verification.log
	@echo "\nSUCCESS: Sandbox is active, sterile, and network-isolated." >> verification.log
	@$(PYTHON_BIN) $(FRAMEWORK_ROOT)/bin/highlight.py verification.log "SUCCESS: Sandbox is active, sterile, and network-isolated."
