AGENT_ROOT := $(abspath $(CURDIR)/..)
MXY_PY_PATH := $(AGENT_ROOT)/lib/python:$(abspath $(AGENT_ROOT)/..)/core/lib/python
AGENT_STATE_DIR ?= $(shell PYTHONPATH="$(MXY_PY_PATH)" python3 -c 'from mxy.agent import core; print(core.HostPaths.resolveAgentStateDir("$(AGENT_ROOT)"))' 2>/dev/null || echo "$(abspath $(AGENT_ROOT)/../../../../state/agent)")
-include $(AGENT_STATE_DIR)/.env
export

.PHONY: install-code clean

# Bootstrap the isolated Python environment once per requirements.txt change.
install-code: .venv/.installed

.venv/.installed: requirements.txt
	@echo "################################################################################"
	@echo "# BOOTSTRAPPING ISOLATED PYTHON ENVIRONMENT"
	@echo "################################################################################"
	python3 -m venv .venv
	.venv/bin/python -m pip install --upgrade pip
	.venv/bin/python -m pip install -r requirements.txt
	@echo "Installing Playwright Chromium dependencies (this may take a moment)..."
	.venv/bin/playwright install chromium
	@echo "Injecting mxy.agent and mxy.core paths into Python .venv..."
	@ROOT_PATH="$${METACLAW_ROOT:-$(AGENT_ROOT)}"; \
	CORE_PY="$$(cd "$$ROOT_PATH/.." && pwd)/core/lib/python"; \
	for d in .venv/lib/python*/site-packages; do \
		if [ -d "$$d" ]; then \
			printf "%s\n%s/lib/python\n%s\n" "$$ROOT_PATH" "$$ROOT_PATH" "$$CORE_PY" > "$$d/metaclaw.pth"; \
			echo "Linked mxy.agent and mxy.core in $$d/metaclaw.pth"; \
		fi; \
	done
	@touch .venv/.installed

clean:
	rm -rf .venv
