# Meta(Agent) Project & Cluster Orchestration Makefile
PROJECT_NAME := agent
PROJECT_DESC := Meta(Agent) distributed AI cluster orchestration framework
PROJECT_CLEAN_TARGETS :=
SERVICES_DIR ?= services

include ../.Makefile.inherit
unexport PROJECT_DIR PROJECT_NAME PROJECTS_ROOT

UNAME_S := $(shell uname -s)
ifeq ($(UNAME_S),Darwin)
	OPEN_CMD := open
else
	OPEN_CMD := xdg-open
endif
export OPEN_CMD

PYTHON_BIN ?= $(CURDIR)/bin/.venv/bin/python
SYS_PYTHON := $(if $(wildcard $(PYTHON_BIN)),$(PYTHON_BIN),$(PYTHON))
MXY_PY_PATH := $(CURDIR)/lib/python:$(PROJECTS_ROOT)/core/lib/python
RESOLVE_CFG_CMD = PYTHONPATH="$(MXY_PY_PATH)" $(SYS_PYTHON) -c 'from mxy.agent import core; print(core.HostPaths.resolveConfigDir("$(CURDIR)"))'
RESOLVE_WS_CMD = PYTHONPATH="$(MXY_PY_PATH)" $(SYS_PYTHON) -c 'from mxy.agent import core; print(core.HostPaths.resolveWorkspace("$(CURDIR)"))'
RESOLVE_STATE_CMD = PYTHONPATH="$(MXY_PY_PATH)" $(SYS_PYTHON) -c 'from mxy.agent import core; print(core.HostPaths.resolveAgentStateDir("$(CURDIR)"))'

AGENT_STATE_DIR ?= $(shell $(RESOLVE_STATE_CMD) 2>/dev/null || echo "$(abspath $(CURDIR)/../../../../state/agent)")
export AGENT_STATE_DIR

WORKSPACE_FILES_LIST := $(AGENT_STATE_DIR)/WORKSPACE.files
CONFIG_FILES_LIST := $(AGENT_STATE_DIR)/CONFIG.files
MANIFEST_FILES_LIST := $(AGENT_STATE_DIR)/MANIFEST.files

PASSIVE_MAKE_GOALS := help test index bundle bundle-dl bundle-tests scan \
	build version-check release-preflight clean clean-temp status \
	status-local pull pullcfg todo install-docker tst no_default zip \
	wksplist models logs verify-shutdown verify-halt
ACTIVE_ENV_GOALS := $(filter-out $(PASSIVE_MAKE_GOALS),$(MAKECMDGOALS))

ifneq ($(strip $(ACTIVE_ENV_GOALS)),)
-include $(AGENT_STATE_DIR)/.env
-include $(AGENT_STATE_DIR)/.env.cluster
-include $(wildcard $(AGENT_STATE_DIR)/services/*/*/.env)
export
endif

NETWORK_CONTROL ?= openclaw-control
NETWORK_ARCHIVE ?= openclaw-archive
NETWORK_EXEC ?= openclaw-exec
DOCKER_BRIDGE_NETWORKS = $(NETWORK_CONTROL) $(NETWORK_ARCHIVE) $(NETWORK_EXEC)
export NETWORK_CONTROL NETWORK_ARCHIVE NETWORK_EXEC

reverse = $(if $(1),$(call reverse,$(wordlist 2,$(words $(1)),$(1))) $(firstword $(1)))

WIZARD_BOOT_ORDER = $(SERVICES_DIR)/network $(SERVICES_DIR)/logger $(SERVICES_DIR)/tsdb $(SERVICES_DIR)/collector $(SERVICES_DIR)/visualizer $(SERVICES_DIR)/forwarder $(SERVICES_DIR)/reldb $(SERVICES_DIR)/vectordb $(SERVICES_DIR)/graphdb $(SERVICES_DIR)/cache $(SERVICES_DIR)/secret $(SERVICES_DIR)/iam $(SERVICES_DIR)/sandbox $(SERVICES_DIR)/runner $(SERVICES_DIR)/diffusion-runner $(SERVICES_DIR)/speech-runner $(SERVICES_DIR)/acoustic-runner $(SERVICES_DIR)/queue $(SERVICES_DIR)/proxy $(SERVICES_DIR)/tracer $(SERVICES_DIR)/vcs $(SERVICES_DIR)/event $(SERVICES_DIR)/ci $(SERVICES_DIR)/searcher $(SERVICES_DIR)/fetcher $(SERVICES_DIR)/browser $(SERVICES_DIR)/ingress $(SERVICES_DIR)/gateway

TEARDOWN_ORDER := $(call reverse,$(WIZARD_BOOT_ORDER))
BARE_SUBDIRS = $(SERVICES_DIR)/runner
DOCKER_SUBDIRS = $(filter-out $(BARE_SUBDIRS),$(TEARDOWN_ORDER))
GATEWAY_SUBDIR = $(SERVICES_DIR)/gateway

OBSERVABILITY_SUBDIRS = $(SERVICES_DIR)/visualizer $(SERVICES_DIR)/collector $(SERVICES_DIR)/forwarder $(SERVICES_DIR)/tsdb $(SERVICES_DIR)/logger $(SERVICES_DIR)/tracer $(SERVICES_DIR)/network

HALT_TEARDOWN_ORDER = $(filter-out $(OBSERVABILITY_SUBDIRS),$(TEARDOWN_ORDER))
HALT_DOCKER_SUBDIRS = $(filter-out $(OBSERVABILITY_SUBDIRS),$(DOCKER_SUBDIRS))
HALT_BARE_SUBDIRS = $(BARE_SUBDIRS)

METACLAW_METAPATH = workspace/src/projects/agent

.PHONY: no_default .env test setup setup-local bootstrap clean-network network manifest __undock factory-reset factory-reset-soft factory-reset-hard wizard wizard-batch wizard-cluster wizard-run apply cluster-apply models cluster-models sudo-nopasswd cluster-sudo-nopasswd status status-local symlinks gui tui zip wksplist docs sync-cluster pull pullcfg todo clean-state meta-push meta-cmp meta-pull meta-down install-docker mc-update customize logurl logs halt __undock_halt clean-state-halt cluster-halt cluster-down verify-shutdown verify-halt cluster-verify-shutdown cluster-verify-halt FORCE tst

define h1_title
	echo ""; \
	echo "############"; \
	echo "# $(1)"; \
	echo "##"
endef

define h2_title
	echo "============"; \
	echo "= $(1)"; \
	echo "=="
endef

define h3_title
	echo "------------"; \
	echo "- $(1)"; \
	echo "--"
endef

no_default:
	@echo "ERROR: Provide explicit target (e.g., make setup, make wizard-cluster, make apply)."
	@exit 1

test: ## Run Python (unittest) and JavaScript (node --test, skipped if node absent)
	@set -e; \
	if [ -f "$(PROJECTS_ROOT)/tasks/bin/run_tests.py" ]; then \
		$(PYTHON) "$(PROJECTS_ROOT)/tasks/bin/run_tests.py" "$(PROJECT_NAME)" $(ARGS); \
	else \
		if [ -d "$(PROJECT_DIR)/tests/python" ]; then \
			PYTHONPATH="$(PROJECT_DIR)/lib/python:$(PROJECTS_ROOT)/core/lib/python$${PYTHONPATH:+:$$PYTHONPATH}" \
				$(PYTHON) -c 'import importlib.util,pathlib,sys,unittest; root=pathlib.Path(sys.argv[1]).resolve(); sys.path.insert(0,str(root)); files=sorted(root.rglob("Test*.py")); loader=unittest.TestLoader(); suite=unittest.TestSuite(); [suite.addTests(loader.loadTestsFromModule(m)) for i,p in enumerate(files) for n in [f"_t_{i}_{p.stem}"] for s in [importlib.util.spec_from_file_location(n,p)] if s and s.loader for m in [importlib.util.module_from_spec(s)] if not sys.modules.__setitem__(n,m) and not s.loader.exec_module(m)]; res=unittest.TextTestRunner(verbosity=1).run(suite) if files else None; sys.exit(0 if (not files or (suite.countTestCases()>0 and res.wasSuccessful())) else 1)' "$(PROJECT_DIR)/tests/python"; \
		fi; \
		if [ -d "$(PROJECT_DIR)/tests/javascript" ]; then \
			js_files=$$(find "$(PROJECT_DIR)/tests/javascript" -type f \( -name "*.test.js" -o -name "*.test.mjs" -o -name "Test*.js" -o -name "Test*.mjs" \) | sort); \
			if [ -n "$$js_files" ]; then \
				if command -v "$(NODE)" >/dev/null 2>&1; then \
					$(NODE) --test $$js_files; \
				else \
					printf "[SKIP] %s not found on PATH; skipping JavaScript tests for %s.\n" "$(NODE)" "$(PROJECT_NAME)"; \
				fi; \
			fi; \
		fi; \
	fi

mc-update: ## Pull latest Meta(Agent) main branch and reconcile local services
	@$(call h1_title,UPDATING META-AGENT FRAMEWORK)
	@git pull --ff-only origin main
	@$(MAKE) --no-print-directory apply

customize: | $(PYTHON_BIN) ## Configure routing strategy and host directories interactively
	@$(call h1_title,MODIFYING META-AGENT CONFIGURATION)
	@$(PYTHON_BIN) ./bin/customize.py
	@$(MAKE) --no-print-directory .env
	@echo "Run 'make apply' to enact any routing or path changes."

install-docker: ## Install Docker Engine or OrbStack on the local host
	@$(call h1_title,INSTALLING DOCKER ENGINE)
	@bash ./bin/install_docker.sh

$(PYTHON_BIN):
	@$(MAKE) --no-print-directory -C bin install-code

.env: | $(PYTHON_BIN)
	@$(PYTHON_BIN) ./bin/env_instantiate.py --dir "$(CURDIR)" $(if $(filter factory-reset% clean-state% halt __undock%,$(MAKECMDGOALS)),--teardown)

setup: | $(PYTHON_BIN) ## Profile cluster hardware, assign providers, and push secrets
	@$(call h1_title,INITIATING CLUSTER-WIDE META-AGENT SETUP)
	@$(PYTHON_BIN) ./bin/cluster_setup.py
	@$(MAKE) --no-print-directory setup-local

setup-local: bootstrap docs | $(PYTHON_BIN) ## Instantiate state .env files across active local services
	@echo "\n[Setup: $$(hostname)] Instvatiating environment variables across all active services..." | sed 's/Instvatiating/Instantiating/'
	@$(MAKE) --no-print-directory .env
	@for dir in $(WIZARD_BOOT_ORDER); do \
		if [ -L "$$dir" ]; then \
			TARGET=$$(readlink "$$dir"); REAL_DIR="services/$$TARGET"; \
			if [ -f "$$REAL_DIR/Makefile" ]; then \
				if [ -f "$(AGENT_STATE_DIR)/$$REAL_DIR/.metal" ] || [ -f "$$REAL_DIR/.metal" ] || [ -f "$$REAL_DIR/docker-compose.yml" ]; then \
					echo "[Setup: $$(hostname)] Instantiating environment for $$REAL_DIR..."; \
					$(PYTHON_BIN) $(CURDIR)/bin/env_instantiate.py --dir "$(CURDIR)/$$REAL_DIR"; \
				fi; \
			fi; \
		fi; \
	done
	@echo "\n[Setup: $$(hostname)] Local node preparation complete."

wizard-cluster: | $(PYTHON_BIN) ## Deploy wizard-batch sequentially across all cluster nodes
	@$(call h1_title,INITIATING DISTRIBUTED CLUSTER WIZARD)
	@$(PYTHON_BIN) ./bin/wizard_cluster.py

symlinks: | $(PYTHON_BIN) ## Reconcile service provider symlinks, secrets, and state/.env.cluster
	@echo "Executing Python Cluster Orchestrator..."
	@$(PYTHON_BIN) ./bin/orchestrate.py

sync-cluster: | $(PYTHON_BIN) ## Rsync state/agent/profile.json across remote cluster nodes
	@echo "Synchronizing profile.json across cluster nodes..."
	@$(PYTHON_BIN) ./bin/sync_cluster.py

pushcfg-%: ## Rsync local METACLAW_CONFIG directory via HostPaths to host $*
	@$(call h1_title,PUSHING CONFIGURATION TO $*)
	@CFG_DIR="$$($(RESOLVE_CFG_CMD))"; \
	if [ ! -d "$$CFG_DIR" ]; then \
		echo "FATAL: Resolved config directory $$CFG_DIR does not exist."; \
		exit 1; \
	fi; \
	DEST_NAME="$$(basename "$$CFG_DIR")"; \
	if [ "$$DEST_NAME" != "local" ]; then DEST_NAME="config"; fi; \
	echo "Rsyncing $$CFG_DIR/ to $*:~/$$DEST_NAME/..."; \
	rsync -avzh --delete "$$CFG_DIR/" "$*:~/$$DEST_NAME/"
	@echo "Successfully synchronized config to $*."

pull: | $(PYTHON_BIN) ## Fast-forward Git repos, sync config, and verify cluster SHA parity
	@$(call h1_title,PULLING UPDATES ACROSS CLUSTER)
	@$(PYTHON_BIN) ./bin/pull_sync.py

pullcfg: | $(PYTHON_BIN) ## Fetch remote node hardware JSON state into METACLAW_CONFIG
	@$(call h1_title,PULLING HARDWARE STATE FROM CLUSTER)
	@$(PYTHON_BIN) ./bin/fetch_hardware_state.py

bootstrap: symlinks network ## Initialize provider symlinks and segmented Docker bridges
	@echo "Global infrastructure bootstrap complete."

network: ## Create segmented control, archive, and exec Docker bridge networks if missing
	@for net in $(DOCKER_BRIDGE_NETWORKS); do \
		if ! docker network inspect "$$net" >/dev/null 2>&1; then \
			echo "Creating segmented Docker bridge network: $$net..."; \
			docker network create "$$net"; \
		else \
			echo "Network $$net already exists. Skipping."; \
		fi; \
	done

clean-network: ## Remove segmented control, archive, and exec Docker bridge networks
	@for net in $(DOCKER_BRIDGE_NETWORKS); do \
		echo "Attempting to remove $$net..."; \
		if docker network inspect "$$net" >/dev/null 2>&1; then \
			docker network rm "$$net" || echo "Failed to remove network $$net. Ensure no containers are attached."; \
		else \
			echo "Network $$net already removed."; \
		fi; \
	done

__undock:
	@for dir in $(TEARDOWN_ORDER); do \
		if [ -L "$$dir" ]; then \
			TARGET=$$(readlink "$$dir"); REAL_DIR="services/$$TARGET"; \
			if [ -f "$$REAL_DIR/Makefile" ]; then \
				$(call h1_title,Executing teardown in $$REAL_DIR...); \
				OPENCLAW_SKIP_ENV=1 $(MAKE) --no-print-directory -C $$REAL_DIR down || true; \
			fi; \
		fi; \
	done

__undock_halt:
	@for dir in $(HALT_TEARDOWN_ORDER); do \
		if [ -L "$$dir" ]; then \
			TARGET=$$(readlink "$$dir"); REAL_DIR="services/$$TARGET"; \
			if [ -f "$$REAL_DIR/Makefile" ]; then \
				$(call h1_title,Executing teardown in $$REAL_DIR...); \
				OPENCLAW_SKIP_ENV=1 $(MAKE) --no-print-directory -C $$REAL_DIR down || true; \
			fi; \
		fi; \
	done

apply: symlinks ## Reconcile running services and storage mesh on the local node
	@$(call h1_title,RECONCILING GLOBAL INFRASTRUCTURE STATE)
	@$(PYTHON_BIN) ./bin/node_setup.py
	@for dir in $(WIZARD_BOOT_ORDER); do \
		if [ -L "$$dir" ]; then \
			TARGET=$$(readlink "$$dir"); REAL_DIR="services/$$TARGET"; \
			if [ -f "$$REAL_DIR/Makefile" ]; then \
				echo "[Root] Evaluating state in $$REAL_DIR..."; \
				$(MAKE) --no-print-directory -C $$REAL_DIR apply; \
			fi; \
		fi; \
	done

status: | $(PYTHON_BIN) ## Verify cross-cluster Git SHA parity across all nodes
	@$(PYTHON_BIN) ./bin/cluster_status.py

status-local: ## Inspect managed Docker and bare-metal services on local host
	@$(call h1_title,LOCAL INFRASTRUCTURE STATUS)
	@for dir in $(WIZARD_BOOT_ORDER); do \
		if [ -L "$$dir" ]; then \
			TARGET=$$(readlink "$$dir"); REAL_DIR="services/$$TARGET"; \
			if [ -f "$$REAL_DIR/Makefile" ]; then \
				echo "--------------------------------------------------------------------------------"; \
				echo "[Root] Checking status of $$REAL_DIR..."; \
				$(MAKE) --no-print-directory -C $$REAL_DIR status || true; \
			fi; \
		fi; \
	done

models: ## List installed and active LLM runner models on local host
	@if [ -f "services/runner/Makefile" ]; then \
		$(MAKE) --no-print-directory -C services/runner models; \
	else \
		echo "No active LLM runner assigned to $$(hostname)."; \
	fi

sudo-nopasswd: ## Configure passwordless sudo for current operator on local host
	@echo "Configuring passwordless sudo for user '$$USER' on $$(hostname)..."
	@SUDO_FILE="/etc/sudoers.d/$$USER"; \
	if sudo -n true 2>/dev/null && [ -f "$$SUDO_FILE" ]; then \
		echo "Passwordless sudo is already active on $$(hostname)."; \
	else \
		echo "$$USER ALL=(ALL) NOPASSWD:ALL" | sudo tee "$$SUDO_FILE" > /dev/null && \
		sudo chmod 0440 "$$SUDO_FILE" && \
		sudo visudo -cf "$$SUDO_FILE" > /dev/null && \
		echo "SUCCESS: Passwordless sudo enabled on $$(hostname)."; \
	fi

gui: ## Launch OpenClaw Gateway dashboard in host OS browser
	@$(MAKE) --no-print-directory -C $(GATEWAY_SUBDIR) gui

tui: ## Launch OpenClaw Gateway terminal UI
	@$(MAKE) --no-print-directory -C $(GATEWAY_SUBDIR) tui

logurl: ## Print centralized VictoriaLogs vmui URL
	@$(call h1_title,VICTORIALOGS DASHBOARD URL)
	@echo "Access the centralized logs via your Tailscale IP:"
	@echo "http://$(ACTIVE_LOGGER_HOST):9428/select/vmui"

logs: ## Tail recent logs from Gateway, LiteLLM, Ollama, Fluent Bit, and Telegraf
	@$(call h1_title,SYSTEM LOGS SNAPSHOT)
	@$(call h2_title,OpenClaw Gateway)
	@docker logs --tail $${N:-50} openclaw-gateway 2>/dev/null || echo "Container not found on this node."
	@$(call h2_title,LiteLLM Proxy)
	@docker logs --tail $${N:-50} litellm-proxy 2>/dev/null || echo "Container not found on this node."
	@$(call h2_title,Ollama Runner (Bare-metal))
	@if [ -f "$(AGENT_STATE_DIR)/services/runners/ollama/ollama.log" ]; then \
		tail -n $${N:-50} "$(AGENT_STATE_DIR)/services/runners/ollama/ollama.log"; \
	elif [ -f "services/runners/ollama/ollama.log" ]; then \
		tail -n $${N:-50} "services/runners/ollama/ollama.log"; \
	else \
		echo "Log file not found on this node."; \
	fi
	@$(call h2_title,Fluent Bit Forwarder)
	@docker logs --tail $${N:-50} fluentbit-forwarder 2>/dev/null || echo "Container not found on this node."
	@$(call h2_title,Telegraf Collector)
	@docker logs --tail $${N:-50} telegraf-collector 2>/dev/null || echo "Container not found on this node."

wizard: INTERACTIVE=1
wizard: wizard-run ## Run interactive step-by-step service deployment wizard

wizard-batch: INTERACTIVE=0
wizard-batch: wizard-run ## Run unattended batch service deployment sequence

docs: | $(PYTHON_BIN) ## Compile root HTML documentation into state/agent when index.md exists
	@echo "Compiling root documentation..."
	@if [ -f docs/index.md ]; then \
		$(PYTHON_BIN) ./bin/compile_md.py -i docs/index.md --html -o "$(AGENT_STATE_DIR)/docs/index.html"; \
	elif [ -f docs/legacy/index.md ]; then \
		$(PYTHON_BIN) ./bin/compile_md.py -i docs/legacy/index.md --html -o "$(AGENT_STATE_DIR)/docs/index.html"; \
	else \
		echo "Skipping documentation compilation (no index.md found)."; \
	fi

wizard-run: bootstrap docs
	@$(call h1_title,INITIATING FRAMEWORK DEPLOYMENT)
	@if [ "$(INTERACTIVE)" = "1" ] && [ -f "$(AGENT_STATE_DIR)/docs/index.html" ]; then \
		$(PYTHON_BIN) ./bin/browser.py "file://$(AGENT_STATE_DIR)/docs/index.html"; \
	fi
	@mkdir -p "$(AGENT_STATE_DIR)/logs"
	@$(call h2_title,PRE-FLIGHT ENVIRONMENT CONFIGURATION)
	@for dir in $(WIZARD_BOOT_ORDER); do \
		if [ -L "$$dir" ]; then \
			TARGET=$$(readlink "$$dir"); REAL_DIR="services/$$TARGET"; \
			if [ -f "$$REAL_DIR/Makefile" ]; then \
				if [ -f "$(AGENT_STATE_DIR)/$$REAL_DIR/.metal" ] || [ -f "$$REAL_DIR/docker-compose.yml" ]; then \
					if [ "$(INTERACTIVE)" = "1" ] && [ -f "$$REAL_DIR/index.md" ]; then \
						$(PYTHON_BIN) $(CURDIR)/bin/compile_md.py -i "$$REAL_DIR/index.md" --html -o "$(AGENT_STATE_DIR)/$$REAL_DIR/index.html"; \
						$(PYTHON_BIN) ./bin/browser.py "file://$(AGENT_STATE_DIR)/$$REAL_DIR/index.html#env.vars"; \
					fi; \
					if grep -q "prep-instructions:" $$REAL_DIR/Makefile; then \
						$(MAKE) --no-print-directory -C $$REAL_DIR prep-instructions; \
					fi; \
					if [ "$(INTERACTIVE)" = "1" ]; then \
						comp=$$(basename $$REAL_DIR); \
						printf "$$comp environment is set. Proceed? [Y/n] "; \
						read answer < /dev/tty; \
						if [ "$$answer" != "" ] && [ "$$answer" != "Y" ] && [ "$$answer" != "y" ] && [ "$$answer" != "yes" ]; then \
							echo "Setup aborted by user."; exit 1; \
						fi; \
					fi; \
				fi; \
			fi; \
		fi; \
	done
	@$(call h2_title,DEPLOYING CLUSTER INFRASTRUCTURE)
	@for dir in $(WIZARD_BOOT_ORDER); do \
		$(call h2_title,$$dir BOOTUP); \
		if [ -L "$$dir" ]; then \
			TARGET=$$(readlink "$$dir"); REAL_DIR="services/$$TARGET"; \
			if [ -f "$$REAL_DIR/Makefile" ]; then \
				echo "[Root] Deploying $$REAL_DIR..."; \
				if [ -f "$(AGENT_STATE_DIR)/$$REAL_DIR/.metal" ] || [ -f "$$REAL_DIR/docker-compose.yml" ]; then \
					if [ "$(INTERACTIVE)" = "1" ] && [ -f "$(AGENT_STATE_DIR)/$$REAL_DIR/index.html" ]; then \
						$(PYTHON_BIN) ./bin/browser.py "file://$(AGENT_STATE_DIR)/$$REAL_DIR/index.html#diagnostic-checks"; \
					fi; \
					$(MAKE) --no-print-directory -C $$REAL_DIR apply; \
					$(MAKE) --no-print-directory -C $$REAL_DIR wait-healthy; \
					$(MAKE) --no-print-directory -C $$REAL_DIR check-status; \
					if [ "$(INTERACTIVE)" = "1" ] && [ -f "$(AGENT_STATE_DIR)/$$REAL_DIR/index.html" ]; then \
						printf "Verify diagnostics for $$REAL_DIR. Proceed? [Y/n] "; \
						read answer < /dev/tty; \
						if [ "$$answer" != "" ] && [ "$$answer" != "Y" ] && [ "$$answer" != "y" ] && [ "$$answer" != "yes" ]; then \
							echo "Setup aborted by user."; exit 1; \
						fi; \
					fi; \
				else \
					$(MAKE) --no-print-directory -C $$REAL_DIR apply; \
				fi; \
			fi; \
		fi; \
	done
	@$(call h2_title,APPLYING GATEWAY CONFIGURATION)
	@if [ -d "$(GATEWAY_SUBDIR)" ] && [ -f "$(GATEWAY_SUBDIR)/Makefile" ]; then \
		echo "Applying routing patch..."; \
		$(MAKE) --no-print-directory -C $(GATEWAY_SUBDIR) patch; \
	else \
		echo "No Gateway plane detected on this node. Skipping routing patch."; \
	fi
	@if [ "$(INTERACTIVE)" = "1" ]; then \
		$(call h2_title,LAUNCHING WEB GUI...); \
		if [ -d "$(GATEWAY_SUBDIR)" ] && [ -f "$(GATEWAY_SUBDIR)/Makefile" ]; then \
			echo "Waiting for OpenClaw Gateway to finish booting..."; \
			$(MAKE) --no-print-directory -C $(GATEWAY_SUBDIR) wait-healthy; \
			$(PYTHON_BIN) ./bin/browser.py --close; \
			$(MAKE) --no-print-directory -C $(GATEWAY_SUBDIR) gui-setup; \
		else \
			echo "Node deployed successfully. (No Gateway UI present on this node)."; \
			$(PYTHON_BIN) ./bin/browser.py --close >/dev/null 2>&1 || true; \
		fi; \
	else \
		echo "# BATCH WIZARD COMPLETE. ALL SYSTEMS ONLINE."; \
	fi

clean-state: ## Delete ephemeral service flags, rendered HTML, and verification logs
	@$(call h2_title,CLEANING LOCAL STATE ACROSS ALL SERVICES)
	@for dir in $(TEARDOWN_ORDER); do \
		if [ -L "$$dir" ]; then \
			TARGET=$$(readlink "$$dir"); REAL_DIR="services/$$TARGET"; \
			if [ -f "$$REAL_DIR/Makefile" ]; then \
				OPENCLAW_SKIP_ENV=1 $(MAKE) --no-print-directory -C $$REAL_DIR clean-state || echo "Warning: $$REAL_DIR clean-state failed."; \
			fi; \
		fi; \
	done

clean-state-halt:
	@$(call h2_title,CLEANING LOCAL STATE ACROSS HALTED SERVICES)
	@for dir in $(HALT_TEARDOWN_ORDER); do \
		if [ -L "$$dir" ]; then \
			TARGET=$$(readlink "$$dir"); REAL_DIR="services/$$TARGET"; \
			if [ -f "$$REAL_DIR/Makefile" ]; then \
				OPENCLAW_SKIP_ENV=1 $(MAKE) --no-print-directory -C $$REAL_DIR clean-state || echo "Warning: $$REAL_DIR clean-state failed."; \
			fi; \
		fi; \
	done

factory-reset: factory-reset-soft ## Default soft reset preserving SecretStore and external data

halt: __undock_halt ## Shut down workloads while keeping observability and Tailscale active
	@$(call h1_title,INITIATING HALT PRESERVING OBSERVABILITY STACK)
	@$(MAKE) --no-print-directory clean-state-halt
	@$(call h2_title,Removing .env files for halted services...)
	@for dir in $(HALT_TEARDOWN_ORDER); do \
		if [ -L "$$dir" ]; then TARGET=$$(readlink "$$dir"); REAL_DIR="services/$$TARGET"; elif [ -d "$$dir" ]; then REAL_DIR="$$dir"; else continue; fi; \
		rm -f "$(AGENT_STATE_DIR)/$$REAL_DIR/.env" "$$REAL_DIR/.env"; \
	done
	@$(call h2_title,Purging global runtime state...)
	@rm -f "$(AGENT_STATE_DIR)/.env" "$(AGENT_STATE_DIR)/.env.cluster" "$(AGENT_STATE_DIR)/docs/index.html"
	@rm -rf "$(AGENT_STATE_DIR)/logs" .logs
	@rm -f .env tmp/metaclaw.txt docs/index.html docs/legacy/index.html .env.cluster
	@$(PYTHON_BIN) ./bin/browser.py --close >/dev/null 2>&1 || true
	@find "$(AGENT_STATE_DIR)" . -name "*.env.tmp" -type f -delete 2>/dev/null || true
	@echo "Halt complete. Observability stack and network remain active."

factory-reset-soft: __undock clean-network ## Tear down all services and state .env files while preserving SecretStore
	@$(call h1_title,INITIATING FACTORY RESET SOFT PRESERVING SECRETS AND DATA)
	@$(MAKE) --no-print-directory clean-state
	@$(call h2_title,Removing .env files...)
	@for dir in $(TEARDOWN_ORDER); do \
		if [ -L "$$dir" ]; then TARGET=$$(readlink "$$dir"); REAL_DIR="services/$$TARGET"; elif [ -d "$$dir" ]; then REAL_DIR="$$dir"; else continue; fi; \
		rm -f "$(AGENT_STATE_DIR)/$$REAL_DIR/.env" "$$REAL_DIR/.env"; \
	done
	@$(call h2_title,Purging global runtime state...)
	@rm -f "$(AGENT_STATE_DIR)/.env" "$(AGENT_STATE_DIR)/.env.cluster" "$(AGENT_STATE_DIR)/docs/index.html"
	@rm -rf "$(AGENT_STATE_DIR)/logs" .logs
	@rm -f .env tmp/metaclaw.txt docs/index.html docs/legacy/index.html .env.cluster
	@$(PYTHON_BIN) ./bin/browser.py --close >/dev/null 2>&1 || true
	@find "$(AGENT_STATE_DIR)" . -name "*.env.tmp" -type f -delete 2>/dev/null || true
	@echo "Soft reset complete. External data, SecretStore, profile.json, and .venv preserved."

factory-reset-hard: factory-reset-soft ## Destroy containers, volumes, profile.json, state, and local .venv
	@$(call h1_title,INITIATING FACTORY RESET HARD DESTROYING SECRETS AND DATA)
	@for dir in $(TEARDOWN_ORDER); do \
		if [ -L "$$dir" ]; then \
			TARGET=$$(readlink "$$dir"); REAL_DIR="services/$$TARGET"; \
			if [ -f "$$REAL_DIR/Makefile" ]; then \
				OPENCLAW_SKIP_ENV=1 $(MAKE) --no-print-directory -C $$REAL_DIR clobber-data || echo "Warning: $$REAL_DIR clobber-data failed."; \
				rm -f "$$REAL_DIR/.env.json"; \
			fi; \
		fi; \
	done
	@rm -f .env.json profile.json "$(AGENT_STATE_DIR)/profile.json"
	@rm -rf "$(AGENT_STATE_DIR)" bin/.venv
	@echo "Hard reset complete. Local state, data volumes, and .venv destroyed."

cluster-apply: | $(PYTHON_BIN) ## Reconcile service state across all cluster nodes
	@$(call h1_title,INITIATING CLUSTER-WIDE STATE RECONCILIATION)
	@$(PYTHON_BIN) ./bin/cluster_exec.py apply

cluster-models: | $(PYTHON_BIN) ## Query installed and active LLM runner models across all cluster nodes
	@$(call h1_title,QUERYING LLM RUNNER MODELS ACROSS CLUSTER)
	@$(PYTHON_BIN) ./bin/cluster_exec.py models

cluster-sudo-nopasswd: | $(PYTHON_BIN) ## Enable passwordless sudo across all cluster nodes
	@$(call h1_title,CONFIGURING PASSWORDLESS SUDO ACROSS CLUSTER)
	@$(PYTHON_BIN) ./bin/cluster_exec.py sudo-nopasswd

cluster-halt: | $(PYTHON_BIN) ## Halt workloads across cluster while preserving observability
	@$(call h1_title,INITIATING CLUSTER-WIDE HALT)
	@$(PYTHON_BIN) ./bin/cluster_exec.py halt

cluster-down: | $(PYTHON_BIN) ## Execute soft factory reset across all cluster nodes
	@$(call h1_title,INITIATING CLUSTER-WIDE SOFT RESET)
	@$(PYTHON_BIN) ./bin/cluster_exec.py factory-reset-soft

verify-shutdown: | $(PYTHON_BIN) ## Verify all managed services are stopped on local host
	@$(PYTHON_BIN) ./bin/verify_shutdown.py down

verify-halt: | $(PYTHON_BIN) ## Verify non-observability workloads are halted on local host
	@$(PYTHON_BIN) ./bin/verify_shutdown.py halt

cluster-verify-shutdown: | $(PYTHON_BIN) ## Verify full shutdown across all cluster nodes
	@$(call h1_title,VERIFYING CLUSTER SHUTDOWN)
	@$(PYTHON_BIN) ./bin/cluster_exec.py verify-shutdown

cluster-verify-halt: | $(PYTHON_BIN) ## Verify workload halt across all cluster nodes
	@$(call h1_title,VERIFYING CLUSTER HALT)
	@$(PYTHON_BIN) ./bin/cluster_exec.py verify-halt

manifest: $(MANIFEST_FILES_LIST) ## Generate live tracked file manifest in state/agent
$(MANIFEST_FILES_LIST): FORCE
	@mkdir -p "$(AGENT_STATE_DIR)"
	@if git -C "$(CURDIR)" rev-parse --is-inside-work-tree >/dev/null 2>&1; then \
		git -C "$(CURDIR)" ls-files > "$(MANIFEST_FILES_LIST)"; \
	elif [ -f docs/MANIFEST.files ]; then \
		cp docs/MANIFEST.files "$(MANIFEST_FILES_LIST)"; \
	else \
		echo "FATAL: Neither Git worktree nor docs/MANIFEST.files found."; exit 1; \
	fi

zip: tmp/metaclaw.zip ## Package tracked Meta(Agent) files into tmp/metaclaw.zip
tmp/metaclaw.zip: $(MANIFEST_FILES_LIST) | $(PYTHON_BIN)
	@$(call h1_title,PACKAGING FRAMEWORK)
	@rm -rf .tmp_pack tmp/metaclaw.zip
	@mkdir -p .tmp_pack tmp
	@while IFS= read -r file || [ -n "$$file" ]; do \
		if [ -f "$$file" ]; then \
			mkdir -p ".tmp_pack/$$(dirname "$$file")"; \
			cp "$$file" ".tmp_pack/$$file"; \
		fi; \
	done < "$(MANIFEST_FILES_LIST)"
	@cd .tmp_pack && zip -r -q ../tmp/metaclaw.zip .
	@rm -rf .tmp_pack
	@echo "Packaging complete: tmp/metaclaw.zip generated successfully."

wksplist: $(WORKSPACE_FILES_LIST) ## Enumerate OpenClaw workspace files into state/agent/WORKSPACE.files
$(WORKSPACE_FILES_LIST): FORCE
	@mkdir -p "$(AGENT_STATE_DIR)"
	@rm -f docs/WORKSPACE.files
	@WS_DIR="$$($(RESOLVE_WS_CMD))"; \
	if [ -d "$$WS_DIR" ]; then \
		find "$$WS_DIR" \( -path "$$WS_DIR/src" -o -name legacy -o -name fixme -o -name .git -o -name user -o -name .openclaw \) -prune -o -type f -print | sort | grep -v -- '-huge.json' > "$(WORKSPACE_FILES_LIST)" || true; \
	else \
		: > "$(WORKSPACE_FILES_LIST)"; \
	fi

$(CONFIG_FILES_LIST): FORCE
	@mkdir -p "$(AGENT_STATE_DIR)"
	@rm -f docs/CONFIG.files
	@CFG_DIR="$$($(RESOLVE_CFG_CMD))"; \
	if [ -d "$$CFG_DIR" ]; then \
		find "$$CFG_DIR" -name .git -prune -o -type f ! -name "*.age" -print | sort > "$(CONFIG_FILES_LIST)"; \
	else \
		: > "$(CONFIG_FILES_LIST)"; \
	fi

spend-%: | $(PYTHON_BIN) ## Report LiteLLM PostgreSQL API spend over last $* hours
	$(PYTHON_BIN) bin/postgres_analysis.py --spend --hours="$*"

jspend-%: | $(PYTHON_BIN) ## Emit JSON LiteLLM PostgreSQL API spend over last $* hours
	$(PYTHON_BIN) bin/postgres_analysis.py --spend --hours="$*" -j

todo: | $(PYTHON_BIN) ## Validate service taxonomy completeness and show roadmap
	@$(PYTHON_BIN) ./bin/todo.py

meta-push:
	@$(call h1_title,[GitOps] Provisioning Meta(Agent) repository in agent workspace...)
	@if [ ! -d $(METACLAW_METAPATH) ]; then \
		git clone https://github.com/metaesque/agent.git $(METACLAW_METAPATH); \
	else \
		cd $(METACLAW_METAPATH) && git pull --ff-only; \
	fi
	@echo "Agent workspace ready at $(METACLAW_METAPATH)"

meta-cmp:
	@echo "################################################################################"
	@echo "# [GitOps] Local diffing is deprecated."
	@echo "# Commit and push changes to a feature branch and review on GitHub:"
	@echo "# https://github.com/metaesque/agent/pulls"
	@echo "################################################################################"

meta-pull:
	@$(call h1_title,[GitOps] Pulling merged updates from public repository...)
	@git pull --ff-only origin main
	@echo "Run 'make apply' to deploy the new state."

meta-down:
	@if [ -d $(METACLAW_METAPATH) ]; then \
		printf "Destroy $(METACLAW_METAPATH)? [y/N] "; \
		read answer < /dev/tty; \
		if [ "$$answer" = "Y" ] || [ "$$answer" = "y" ]; then \
			rm -rf $(METACLAW_METAPATH); \
			echo "NOTE: Removed $(METACLAW_METAPATH)"; \
		else \
			echo "NOTE: Did NOT remove $(METACLAW_METAPATH)"; \
		fi; \
	fi

FORCE:

tst:
	@echo "PYTHON_BIN=$(PYTHON_BIN)"
	@echo "AGENT_STATE_DIR=$(AGENT_STATE_DIR)"
