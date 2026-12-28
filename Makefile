# Meta(Agent) Project & Cluster Orchestration Makefile
PROJECT_NAME := agent
PROJECT_DESC := Meta(Agent) distributed AI cluster orchestration framework
PROJECT_CLEAN_TARGETS :=
SERVICES_DIR ?= services

PASSIVE_MAKE_GOALS := help test index bundle bundle-dl bundle-tests scan \
	build version-check release-preflight clean clean-temp status pull \
	pullcfg todo install-docker tst no_default
ACTIVE_ENV_GOALS := $(filter-out $(PASSIVE_MAKE_GOALS),$(MAKECMDGOALS))

ifneq ($(strip $(ACTIVE_ENV_GOALS)),)
-include .env
-include .env.cluster
-include $(SERVICES_DIR)/network/.env
-include $(SERVICES_DIR)/tsdb/.env
-include $(SERVICES_DIR)/logger/.env
-include $(SERVICES_DIR)/collector/.env
-include $(SERVICES_DIR)/visualizer/.env
-include $(SERVICES_DIR)/forwarder/.env
-include $(SERVICES_DIR)/proxy/.env
-include $(SERVICES_DIR)/gateway/.env
-include $(SERVICES_DIR)/cache/.env
-include $(SERVICES_DIR)/reldb/.env
-include $(SERVICES_DIR)/vectordb/.env
-include $(SERVICES_DIR)/graphdb/.env
-include $(SERVICES_DIR)/runner/.env
-include $(SERVICES_DIR)/diffusion-runner/.env
-include $(SERVICES_DIR)/speech-runner/.env
-include $(SERVICES_DIR)/acoustic-runner/.env
-include $(SERVICES_DIR)/sandbox/.env
-include $(SERVICES_DIR)/browser/.env
-include $(SERVICES_DIR)/fetcher/.env
-include $(SERVICES_DIR)/searcher/.env
-include $(SERVICES_DIR)/ci/.env
-include $(SERVICES_DIR)/event/.env
-include $(SERVICES_DIR)/vcs/.env
-include $(SERVICES_DIR)/secret/.env
-include $(SERVICES_DIR)/tracer/.env
-include $(SERVICES_DIR)/iam/.env
-include $(SERVICES_DIR)/ingress/.env
-include $(SERVICES_DIR)/queue/.env
export
endif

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
MXY_PY_PATH := $(CURDIR)/lib/python:$(PROJECTS_ROOT)/core/lib/python
RESOLVE_CFG_CMD = PYTHONPATH="$(MXY_PY_PATH)" $(PYTHON) -c 'from mxy.agent import core; print(core.HostPaths.resolveConfigDir("$(CURDIR)"))'
RESOLVE_WS_CMD = PYTHONPATH="$(MXY_PY_PATH)" $(PYTHON) -c 'from mxy.agent import core; print(core.HostPaths.resolveWorkspace("$(CURDIR)"))'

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

.PHONY: no_default setup setup-local bootstrap clean-network network manifest newcode __undock factory-reset factory-reset-soft factory-reset-hard wizard wizard-batch wizard-cluster wizard-run apply cluster-apply models cluster-models sudo-nopasswd cluster-sudo-nopasswd status status-local symlinks gui tui zip txt core cw wksp wksplist cfg docs sync-cluster pull pullcfg todo clean-state meta-push meta-cmp meta-pull meta-down install-docker mc-update customize logurl logs halt __undock_halt clean-state-halt cluster-halt cluster-down verify-shutdown verify-halt cluster-verify-shutdown cluster-verify-halt FORCE tst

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

.env: .env.template | $(PYTHON_BIN)
	$(PYTHON_BIN) ./bin/env_instantiate.py $(if $(filter factory-reset% clean% halt __undock%,$(MAKECMDGOALS)),--teardown)

setup: | $(PYTHON_BIN) ## Profile cluster hardware, assign providers, and push secrets
	@$(call h1_title,INITIATING CLUSTER-WIDE META-AGENT SETUP)
	@$(PYTHON_BIN) ./bin/cluster_setup.py
	@$(MAKE) --no-print-directory setup-local

setup-local: bootstrap docs | $(PYTHON_BIN) ## Instantiate .env files across active local services
	@echo "\n[Setup: $$(hostname)] Instantiating environment variables across all active services..."
	@$(MAKE) --no-print-directory .env
	@for dir in $(WIZARD_BOOT_ORDER); do \
		if [ -L "$$dir" ]; then \
			TARGET=$$(readlink "$$dir"); REAL_DIR="services/$$TARGET"; \
			if [ -f "$$REAL_DIR/Makefile" ]; then \
				if [ -f "$$REAL_DIR/.metal" ] || [ -f "$$REAL_DIR/docker-compose.yml" ]; then \
					echo "[Setup: $$(hostname)] Instantiating environment for $$REAL_DIR..."; \
					cd $$REAL_DIR && $(PYTHON_BIN) $(CURDIR)/bin/env_instantiate.py -v; \
					cd $(CURDIR); \
				fi; \
			fi; \
		fi; \
	done
	@echo "\n[Setup: $$(hostname)] Local node preparation complete."

wizard-cluster: | $(PYTHON_BIN) ## Deploy wizard-batch sequentially across all cluster nodes
	@$(call h1_title,INITIATING DISTRIBUTED CLUSTER WIZARD)
	@$(PYTHON_BIN) ./bin/wizard_cluster.py

symlinks: | $(PYTHON_BIN) ## Reconcile service provider symlinks, secrets, and .env.cluster
	@echo "Executing Python Cluster Orchestrator..."
	@$(PYTHON_BIN) ./bin/orchestrate.py

sync-cluster: | $(PYTHON_BIN) ## Rsync local profile.json across remote cluster nodes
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

bootstrap: symlinks network ## Initialize provider symlinks and shared Docker network
	@echo "Global infrastructure bootstrap complete."

network: ## Create shared Docker bridge network if missing
	@if ! docker network ls | grep -q "$(NETWORK_NAME)"; then \
		echo "Creating shared Docker network: $(NETWORK_NAME)..."; \
		docker network create $(NETWORK_NAME); \
	else \
		echo "Network $(NETWORK_NAME) already exists. Skipping."; \
	fi

clean-network: ## Remove shared Docker bridge network
	@echo "Attempting to remove $(NETWORK_NAME)..."
	@if docker network ls | grep -q "$(NETWORK_NAME)"; then \
		docker network rm $(NETWORK_NAME) || echo "Failed to remove network. Ensure no containers are attached."; \
	else \
		echo "Network $(NETWORK_NAME) already removed."; \
	fi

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
				$(MAKE) --no-print-directory -C $$REAL_DIR apply || true; \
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

models: ## List installed and VRAM-resident Ollama models on local host
	@if [ -d "services/runners/ollama" ] && [ -f "services/runners/ollama/Makefile" ]; then \
		$(MAKE) --no-print-directory -C services/runners/ollama models; \
	else \
		echo "Ollama runner directory not present on $$(hostname)."; \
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
	@tail -n $${N:-50} services/runners/ollama/ollama.log 2>/dev/null || echo "Log file not found on this node."
	@$(call h2_title,Fluent Bit Forwarder)
	@docker logs --tail $${N:-50} fluentbit-forwarder 2>/dev/null || echo "Container not found on this node."
	@$(call h2_title,Telegraf Collector)
	@docker logs --tail $${N:-50} telegraf-collector 2>/dev/null || echo "Container not found on this node."

wizard: INTERACTIVE=1
wizard: wizard-run ## Run interactive step-by-step service deployment wizard

wizard-batch: INTERACTIVE=0
wizard-batch: wizard-run ## Run unattended batch service deployment sequence

docs: | $(PYTHON_BIN) ## Compile root HTML documentation when index.md is present
	@echo "Compiling root documentation..."
	@if [ -f docs/index.md ]; then \
		$(PYTHON_BIN) ./bin/compile_md.py -i docs/index.md --html; \
	elif [ -f docs/legacy/index.md ]; then \
		$(PYTHON_BIN) ./bin/compile_md.py -i docs/legacy/index.md --html; \
	else \
		echo "Skipping documentation compilation (no index.md found)."; \
	fi

wizard-run: bootstrap docs
	@$(call h1_title,INITIATING FRAMEWORK DEPLOYMENT)
	@if [ "$(INTERACTIVE)" = "1" ]; then \
		if [ -f docs/index.html ]; then \
			$(PYTHON_BIN) ./bin/browser.py "file://$(CURDIR)/docs/index.html"; \
		elif [ -f docs/legacy/index.html ]; then \
			$(PYTHON_BIN) ./bin/browser.py "file://$(CURDIR)/docs/legacy/index.html"; \
		fi; \
	fi
	@mkdir -p .logs
	@$(call h2_title,PRE-FLIGHT ENVIRONMENT CONFIGURATION)
	@for dir in $(WIZARD_BOOT_ORDER); do \
		if [ -L "$$dir" ]; then \
			TARGET=$$(readlink "$$dir"); REAL_DIR="services/$$TARGET"; \
			if [ -f "$$REAL_DIR/Makefile" ]; then \
				if [ -f "$$REAL_DIR/.metal" ] || [ -f "$$REAL_DIR/docker-compose.yml" ]; then \
					if [ "$(INTERACTIVE)" = "1" ] && [ -f "$$REAL_DIR/index.md" ]; then \
						$(PYTHON_BIN) $(CURDIR)/bin/compile_md.py -i $$REAL_DIR/index.md --html; \
						$(PYTHON_BIN) ./bin/browser.py "file://$(CURDIR)/$$REAL_DIR/index.html#env.vars"; \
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
				if [ -f "$$REAL_DIR/.metal" ] || [ -f "$$REAL_DIR/docker-compose.yml" ]; then \
					if [ "$(INTERACTIVE)" = "1" ] && [ -f "$$REAL_DIR/index.html" ]; then \
						$(PYTHON_BIN) ./bin/browser.py "file://$(CURDIR)/$$REAL_DIR/index.html#diagnostic-checks"; \
					fi; \
					$(MAKE) --no-print-directory -C $$REAL_DIR apply || true; \
					$(MAKE) --no-print-directory -C $$REAL_DIR wait-healthy || true; \
					$(MAKE) --no-print-directory -C $$REAL_DIR check-status || true; \
					if [ "$(INTERACTIVE)" = "1" ] && [ -f "$$REAL_DIR/index.html" ]; then \
						printf "Verify diagnostics for $$REAL_DIR. Proceed? [Y/n] "; \
						read answer < /dev/tty; \
						if [ "$$answer" != "" ] && [ "$$answer" != "Y" ] && [ "$$answer" != "y" ] && [ "$$answer" != "yes" ]; then \
							echo "Setup aborted by user."; exit 1; \
						fi; \
					fi; \
				else \
					$(MAKE) --no-print-directory -C $$REAL_DIR apply || true; \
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
		rm -f "$$REAL_DIR/.env"; \
	done
	@$(call h2_title,Purging global runtime state...)
	@rm -f .env tmp/metaclaw.txt docs/index.html .env.cluster
	@rm -rf .logs
	@$(PYTHON_BIN) ./bin/browser.py --close >/dev/null 2>&1 || true
	@find . -name "*.env.tmp" -type f -delete 2>/dev/null || true
	@echo "Halt complete. Observability stack and network remain active."

factory-reset-soft: __undock clean-network ## Tear down all services and .env files while preserving SecretStore
	@$(call h1_title,INITIATING FACTORY RESET SOFT PRESERVING SECRETS AND DATA)
	@$(MAKE) --no-print-directory clean-state
	@$(call h2_title,Removing .env files...)
	@for dir in $(TEARDOWN_ORDER); do \
		if [ -L "$$dir" ]; then TARGET=$$(readlink "$$dir"); REAL_DIR="services/$$TARGET"; elif [ -d "$$dir" ]; then REAL_DIR="$$dir"; else continue; fi; \
		rm -f "$$REAL_DIR/.env"; \
	done
	@$(call h2_title,Purging global runtime state...)
	@rm -f .env tmp/metaclaw.txt docs/index.html .env.cluster
	@rm -rf .logs
	@$(PYTHON_BIN) ./bin/browser.py --close >/dev/null 2>&1 || true
	@find . -name "*.env.tmp" -type f -delete 2>/dev/null || true
	@echo "Soft reset complete. External data, SecretStore, profile.json, and .venv preserved."

factory-reset-hard: factory-reset-soft ## Destroy containers, volumes, profile.json, and local .venv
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
	@rm -f .env.json profile.json
	@rm -rf bin/.venv
	@echo "Hard reset complete. Local state, data volumes, and .venv destroyed."

cluster-apply: | $(PYTHON_BIN) ## Reconcile service state across all cluster nodes
	@$(call h1_title,INITIATING CLUSTER-WIDE STATE RECONCILIATION)
	@$(PYTHON_BIN) ./bin/cluster_exec.py apply

cluster-models: | $(PYTHON_BIN) ## Query installed Ollama models across all cluster nodes
	@$(call h1_title,QUERYING OLLAMA MODELS ACROSS CLUSTER)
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

zip: tmp/metaclaw.zip
tmp/metaclaw.zip: FORCE | $(PYTHON_BIN)
	@$(call h1_title,PACKAGING FRAMEWORK)
	@if [ ! -f docs/MANIFEST.files ]; then echo "FATAL: docs/MANIFEST.files is missing."; exit 1; fi
	@rm -rf .tmp_pack tmp/metaclaw.zip
	@mkdir -p .tmp_pack tmp
	@while IFS= read -r file || [ -n "$$file" ]; do \
		if [ -f "$$file" ]; then \
			mkdir -p ".tmp_pack/$$(dirname "$$file")"; \
			cp "$$file" ".tmp_pack/$$file"; \
		else \
			echo "Warning: Tracked file $$file is missing from disk and will be omitted."; \
		fi; \
	done < docs/MANIFEST.files
	@cd .tmp_pack && zip -r -q ../tmp/metaclaw.zip .
	@rm -rf .tmp_pack
	@echo "Packaging complete: tmp/metaclaw.zip generated successfully."

txt: tmp/metaclaw.txt
tmp/metaclaw.txt: FORCE | $(PYTHON_BIN)
	@mkdir -p tmp
	$(PYTHON_BIN) ./bin/newcode.py -s docs/MANIFEST.files -o tmp/metaclaw.txt -l 6000
	@echo "Manifest generated at: tmp/metaclaw.txt"

core: tmp/metacore.txt
tmp/metacore.txt: FORCE | $(PYTHON_BIN)
	@mkdir -p tmp
	@CFG_DIR="$$($(RESOLVE_CFG_CMD))"; WS_DIR="$$($(RESOLVE_WS_CMD))"; \
	rm -f tmp.files; \
	if [ -d "$$CFG_DIR" ]; then find "$$CFG_DIR" -type f > tmp.files; fi; \
	if [ -d "$$WS_DIR/agents/software" ]; then find "$$WS_DIR/agents/software" -type f >> tmp.files; fi; \
	ls -1 $(PROJECTS_ROOT)/*.md >> tmp.files 2>/dev/null || true; \
	$(PYTHON_BIN) ./bin/newcode.py -s tmp.files -o tmp/metacore.txt -l 3000; \
	rm -f tmp.files
	@echo "Manifest generated at: tmp/metacore.txt"

cw: tmp/metacw.txt
tmp/metacw.txt: FORCE | $(PYTHON_BIN)
	@mkdir -p tmp
	@WS_DIR="$$($(RESOLVE_WS_CMD))"; \
	rm -f tmp.files; \
	ls -1 "$$WS_DIR"/*.md > tmp.files 2>/dev/null || true; \
	if [ -d "$$WS_DIR/agents/software" ]; then find "$$WS_DIR/agents/software" -type f >> tmp.files; fi; \
	ls -1 $(PROJECTS_ROOT)/*.md >> tmp.files 2>/dev/null || true; \
	$(PYTHON_BIN) ./bin/newcode.py -s tmp.files -o tmp/metacw.txt -l 6000; \
	rm -f tmp.files
	@echo "Manifest generated at: tmp/metacw.txt"

wksp: tmp/workspace.txt
tmp/workspace.txt: FORCE | $(PYTHON_BIN)
	@mkdir -p tmp
	$(PYTHON_BIN) ./bin/newcode.py -s docs/WORKSPACE.files > tmp/workspace.txt
	@echo "Workspace manifest generated at: tmp/workspace.txt"

wksplist: docs/WORKSPACE.files
docs/WORKSPACE.files: FORCE
	@WS_DIR="$$($(RESOLVE_WS_CMD))"; \
	find "$$WS_DIR" -name legacy -prune -false -o -name fixme -prune -false -o -name .git -prune -false -o -name user -prune -false -o -name .openclaw -prune -false -o -type f | sort | grep -v -- '-huge.json' > docs/WORKSPACE.files

cfg: tmp/config.txt
tmp/config.txt: FORCE | $(PYTHON_BIN)
	@mkdir -p tmp
	$(PYTHON_BIN) ./bin/newcode.py -s docs/CONFIG.files -o tmp/config.txt -l 6000
	@echo "Manifest generated at: tmp/config.txt"

newcode: | $(PYTHON_BIN)
	@echo "Applying AI-generated changes from ./input..."
	$(PYTHON_BIN) ./bin/newcode.py ./input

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
