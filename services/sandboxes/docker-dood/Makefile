SERVICE_TITLE = Docker-out-of-Docker Sandbox
SERVICE_NAME = docker-dood-sandbox

FRAMEWORK_ROOT_REL = ../../..
FRAMEWORK_ROOT := $(abspath $(FRAMEWORK_ROOT_REL))

include $(FRAMEWORK_ROOT)/services/.Makefile.service

AGENT_SCRATCH_DIR ?= $(abspath $(SERVICE_STATE_DIR)/../../..)/scratch
export AGENT_SCRATCH_DIR

pre-up:
	@if [ -z "$(AGENT_SCRATCH_DIR)" ]; then \
		echo "FATAL: AGENT_SCRATCH_DIR is empty." >&2; \
		exit 1; \
	fi
	@SCRATCH_ABS=$$($(SYS_PYTHON) -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).expanduser().resolve())' "$(AGENT_SCRATCH_DIR)"); \
	WS_VAL="$(METACLAW_WORKSPACE)"; \
	if [ -n "$$WS_VAL" ]; then \
		WS_ABS=$$($(SYS_PYTHON) -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).expanduser().resolve())' "$$WS_VAL"); \
		if [ "$$SCRATCH_ABS" = "$$WS_ABS" ] || case "$$SCRATCH_ABS" in "$$WS_ABS"/*) true ;; *) false ;; esac; then \
			echo "FATAL: AGENT_SCRATCH_DIR ($$SCRATCH_ABS) must not equal or reside inside METACLAW_WORKSPACE ($$WS_ABS)." >&2; \
			exit 1; \
		fi; \
	fi
	@mkdir -p "$(AGENT_SCRATCH_DIR)"

post-check-status:
	@echo "Running diagnostic suite..."
	@echo "--- 1. Sandbox Containment Check ---" > verification.log
	@NET_MODE=$$(docker inspect -f '{{.HostConfig.NetworkMode}}' "$(SERVICE_NAME)" 2>/dev/null || true); \
	RO_ROOT=$$(docker inspect -f '{{.HostConfig.ReadonlyRootfs}}' "$(SERVICE_NAME)" 2>/dev/null || true); \
	RUN_USER=$$(docker inspect -f '{{.Config.User}}' "$(SERVICE_NAME)" 2>/dev/null || true); \
	CAP_DROP=$$(docker inspect -f '{{json .HostConfig.CapDrop}}' "$(SERVICE_NAME)" 2>/dev/null || true); \
	SEC_OPT=$$(docker inspect -f '{{json .HostConfig.SecurityOpt}}' "$(SERVICE_NAME)" 2>/dev/null || true); \
	echo "NetworkMode=$$NET_MODE" >> verification.log; \
	echo "ReadonlyRootfs=$$RO_ROOT" >> verification.log; \
	echo "User=$$RUN_USER" >> verification.log; \
	echo "CapDrop=$$CAP_DROP" >> verification.log; \
	echo "SecurityOpt=$$SEC_OPT" >> verification.log; \
	if [ "$$NET_MODE" != "none" ] || [ "$$RO_ROOT" != "true" ] || \
	   [ -z "$$RUN_USER" ] || [ "$$RUN_USER" = "root" ] || [ "$$RUN_USER" = "0" ] || [ "$$RUN_USER" = "0:0" ] || \
	   ! printf '%s' "$$CAP_DROP" | grep -q '"ALL"' || \
	   ! printf '%s' "$$SEC_OPT" | grep -q 'no-new-privileges:true'; then \
		echo "FAIL: Sandbox containment check failed." >> verification.log; \
		cat verification.log; \
		exit 1; \
	fi; \
	echo "SUCCESS: Sandbox is active, non-root, cap-dropped, read-only, and network-isolated." >> verification.log
	@$(PYTHON_BIN) $(FRAMEWORK_ROOT)/bin/highlight.py verification.log "SUCCESS: Sandbox is active, non-root, cap-dropped, read-only, and network-isolated."
