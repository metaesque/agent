SERVICE_TITLE = gVisor Sandbox Service
SERVICE_NAME = gvisor-sandbox

FRAMEWORK_ROOT_REL = ../../..
FRAMEWORK_ROOT := $(abspath $(FRAMEWORK_ROOT_REL))

include $(FRAMEWORK_ROOT)/services/.Makefile.service

.PHONY: verify-runsc

verify-runsc:
	@if ! command -v runsc >/dev/null 2>&1; then \
		echo "FATAL: [$(SERVICE_NAME)] gVisor runsc binary not found on PATH." >&2; \
		exit 1; \
	fi
	@RUNTIMES=$$(docker info --format '{{json .Runtimes}}' 2>/dev/null || true); \
	if ! printf '%s' "$$RUNTIMES" | grep -q '"runsc"'; then \
		echo "FATAL: [$(SERVICE_NAME)] Docker runsc runtime is not registered in docker info." >&2; \
		exit 1; \
	fi

pre-up: verify-runsc

up:: verify-runsc

apply:: verify-runsc

wait-healthy:: verify-runsc

check-status:: verify-runsc

post-check-status:
	@echo "Running diagnostic suite..."
	@echo "--- 1. gVisor Runtime Check ---" > verification.log
	@if ! command -v runsc >/dev/null 2>&1; then \
		echo "FAIL: runsc binary not found on PATH." >> verification.log; \
		cat verification.log; \
		exit 1; \
	fi
	@RUNSC_VER=$$(runsc --version 2>&1 | head -n 1); \
	echo "runsc: $$RUNSC_VER" >> verification.log
	@RUNTIMES=$$(docker info --format '{{json .Runtimes}}' 2>/dev/null || true); \
	echo "docker_runtimes: $$RUNTIMES" >> verification.log; \
	if ! printf '%s' "$$RUNTIMES" | grep -q '"runsc"'; then \
		echo "FAIL: Docker runsc runtime is not registered in docker info." >> verification.log; \
		cat verification.log; \
		exit 1; \
	fi
	@echo "SUCCESS: gVisor runsc binary and Docker runtime are verified." >> verification.log
	@$(PYTHON_BIN) $(FRAMEWORK_ROOT)/bin/highlight.py verification.log "SUCCESS: gVisor runsc binary and Docker runtime are verified."
