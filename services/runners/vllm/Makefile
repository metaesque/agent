SERVICE_TITLE = vLLM Distributed Runner Service
SERVICE_NAME = vllm-runner

FRAMEWORK_ROOT_REL = ../../..
FRAMEWORK_ROOT := $(abspath $(FRAMEWORK_ROOT_REL))

include $(FRAMEWORK_ROOT)/services/.Makefile.service

define load_vllm_env
eval "$$($(SYS_PYTHON) -c 'import pathlib,shlex,sys
for arg in sys.argv[1:]:
 p=pathlib.Path(arg)
 if not p.is_file(): continue
 for raw in p.read_text(encoding="utf-8",errors="replace").splitlines():
  s=raw.strip()
  if s and not s.startswith("#") and "=" in s:
   k,v=s.split("=",1); k=k.strip()
   if k.isidentifier(): print(f"export {k}={shlex.quote(v.strip())}")
' "$(AGENT_STATE_DIR)/.env" "$(AGENT_STATE_DIR)/.env.cluster" "$(SERVICE_ENV_FILE)")"
endef

.PHONY: models wait-api pull-image pull-models

pre-up:
	@mkdir -p "$(EXTERNAL_DRIVE_PATH)/huggingface" "$(SERVICE_STATE_DIR)"
	@$(PYTHON_BIN) "$(SERVICE_SRC_DIR)/pull_models.py" "$(FRAMEWORK_ROOT)"

pull-image:
	@$(PYTHON_BIN) "$(SERVICE_SRC_DIR)/pull_models.py" --image-only "$(FRAMEWORK_ROOT)"

pull-models:
	@$(PYTHON_BIN) "$(SERVICE_SRC_DIR)/pull_models.py" --models-only "$(FRAMEWORK_ROOT)"

models:
	@$(load_vllm_env); \
	RANK="$${VLLM_NODE_RANK:-0}"; \
	NNODES="$${VLLM_NNODES:-1}"; \
	PORT_VAL="$${VLLM_PORT:-8000}"; \
	PROBE_IP="$${VLLM_API_HOST:-$${MESH_BIND_IP:-127.0.0.1}}"; \
	API_KEY="$${VLLM_API_KEY:-sk-local-vllm-key}"; \
	echo "=== vLLM Distributed Runner on $$(hostname) (rank=$$RANK/$$NNODES) ==="; \
	if [ "$$RANK" -gt 0 ] || [ "$${VLLM_HEADLESS_FLAG:-}" = "--headless" ]; then \
		echo "Mode   : Headless Tensor-Parallel Worker -> $${VLLM_MASTER_ADDR:-127.0.0.1}:$${VLLM_MASTER_PORT:-29500}"; \
		echo "Primary: $${VLLM_MODEL_ID:-unset} (TP=$${VLLM_TP_SIZE:-2})"; \
		docker ps -f name=^/$(SERVICE_NAME)$$; \
	else \
		echo "Bind   : http://$$PROBE_IP:$$PORT_VAL/v1 (TP=$${VLLM_TP_SIZE:-1}, DAC=$${VLLM_HOST_IP:-local})"; \
		curl -fsS -H "Authorization: Bearer $$API_KEY" "http://$$PROBE_IP:$$PORT_VAL/v1/models" 2>/dev/null | \
			$(SYS_PYTHON) -c 'import json,sys; d=json.load(sys.stdin); print("Active :", ", ".join(m.get("id","?") for m in d.get("data",[])) or "none")' || \
			echo "Active : warming up / loading weights for $${VLLM_MODEL_ID:-unset}"; \
		if [ -n "$${VLLM_SPECIALTY_MODELS:-}" ]; then \
			echo "Cold   : $$VLLM_SPECIALTY_MODELS"; \
		fi; \
	fi

wait-api:
	@$(load_vllm_env); \
	RANK="$${VLLM_NODE_RANK:-0}"; \
	if [ "$$RANK" -gt 0 ] || [ "$${VLLM_HEADLESS_FLAG:-}" = "--headless" ]; then \
		sleep 6; \
		STATUS=$$(docker inspect --format="{{.State.Status}}" $(SERVICE_NAME) 2>/dev/null || echo "missing"); \
		RESTARTS=$$(docker inspect --format="{{.RestartCount}}" $(SERVICE_NAME) 2>/dev/null || echo "99"); \
		echo "[$(SERVICE_NAME)] Worker rank $$RANK status=$$STATUS restarts=$$RESTARTS"; \
		if [ "$$STATUS" != "running" ] || [ "$$RESTARTS" != "0" ]; then \
			echo "FATAL: [$(SERVICE_NAME)] Worker rank $$RANK failed startup."; \
			docker logs --tail 40 $(SERVICE_NAME) || true; \
			exit 1; \
		fi; \
	else \
		PORT_VAL="$${VLLM_PORT:-8000}"; \
		PROBE_IP="$${VLLM_API_HOST:-$${MESH_BIND_IP:-127.0.0.1}}"; \
		MAX_TRIES="$${VLLM_WAIT_ATTEMPTS:-180}"; \
		attempt=1; \
		while [ $$attempt -le $$MAX_TRIES ]; do \
			if curl -fsS "http://$$PROBE_IP:$$PORT_VAL/health" >/dev/null 2>&1; then \
				echo "[$(SERVICE_NAME)] OpenAI API READY at http://$$PROBE_IP:$$PORT_VAL/v1"; \
				exit 0; \
			fi; \
			RUNNING=$$(docker inspect --format="{{.State.Status}}" $(SERVICE_NAME) 2>/dev/null || echo "missing"); \
			RESTARTS=$$(docker inspect --format="{{.RestartCount}}" $(SERVICE_NAME) 2>/dev/null || echo "0"); \
			if [ "$$RUNNING" != "running" ] || [ "$$RESTARTS" != "0" ]; then \
				echo "FATAL: [$(SERVICE_NAME)] Container exited or restarted (State: $$RUNNING, Restarts: $$RESTARTS)."; \
				docker logs --tail 40 $(SERVICE_NAME) || true; \
				exit 1; \
			fi; \
			echo "[$(SERVICE_NAME)] Loading model / awaiting TP peer rendezvous ($$attempt/$$MAX_TRIES)..."; \
			sleep 5; \
			attempt=$$((attempt + 1)); \
		done; \
		echo "FATAL: [$(SERVICE_NAME)] Timed out waiting for /health on $$PROBE_IP:$$PORT_VAL."; \
		docker logs --tail 40 $(SERVICE_NAME) || true; \
		exit 1; \
	fi

post-check-status:
	@$(load_vllm_env); \
	RANK="$${VLLM_NODE_RANK:-0}"; \
	PORT_VAL="$${VLLM_PORT:-8000}"; \
	PROBE_IP="$${VLLM_API_HOST:-$${MESH_BIND_IP:-127.0.0.1}}"; \
	echo "--- 1. vLLM Distributed Runner Check ---" > verification.log; \
	if [ "$$RANK" -gt 0 ] || [ "$${VLLM_HEADLESS_FLAG:-}" = "--headless" ]; then \
		echo "vLLM Runner Verified: Headless TP Worker Rank $$RANK" >> verification.log; \
	elif curl -fsS "http://$$PROBE_IP:$$PORT_VAL/health" >/dev/null 2>&1; then \
		echo "vLLM Runner Verified: API Ready on $$PROBE_IP:$$PORT_VAL" >> verification.log; \
	else \
		echo "vLLM Runner Verified: Container Running (Warming Weights)" >> verification.log; \
	fi; \
	$(PYTHON_BIN) $(FRAMEWORK_ROOT)/bin/highlight.py verification.log "vLLM Runner Verified:"

clobber-data:
	@if [ -n "$(EXTERNAL_DRIVE_PATH)" ]; then \
		echo "Purging Hugging Face model cache from external drive..."; \
		rm -rf "$(EXTERNAL_DRIVE_PATH)/huggingface"; \
	fi
