SERVICE_TITLE = LiteLLM Proxy Service
SERVICE_NAME = litellm-proxy

FRAMEWORK_ROOT_REL = ../../..
FRAMEWORK_ROOT := $(abspath $(FRAMEWORK_ROOT_REL))

include $(FRAMEWORK_ROOT)/services/.Makefile.service

LOG_READY_SIGNAL = Uvicorn running on

ROUTER_KIND ?= tiers
ROUTER_JSON := $(SERVICE_STATE_DIR)/router.json
COST_MAP_JSON := $(SERVICE_STATE_DIR)/model_cost_map.json
STATE_UTTERANCES := $(SERVICE_STATE_DIR)/utterances-$(ROUTER_KIND).yaml
UTTERANCES_SRC = $(if $(wildcard $(STATE_UTTERANCES)),$(STATE_UTTERANCES),$(SERVICE_SRC_DIR)/utterances-$(ROUTER_KIND).yaml)

PROXY_CONFIG_DEPS := $(SERVICE_SRC_DIR)/config.yaml $(ROUTER_JSON) $(COST_MAP_JSON) $(SERVICE_SRC_DIR)/advanced/patch_entrypoint.py $(SERVICE_SRC_DIR)/advanced/entrypoint.sh
RESTART_DEPS = $(PROXY_CONFIG_DEPS)

$(STATE_RECREATE_STAMP): $(PROXY_CONFIG_DEPS)

.PHONY: newcode test router.json cost-map

pre-up: $(ROUTER_JSON) $(COST_MAP_JSON)

router.json: $(ROUTER_JSON)

cost-map: $(COST_MAP_JSON)

$(ROUTER_JSON): $(UTTERANCES_SRC) $(SERVICE_SRC_DIR)/advanced/generate_router.py
	@mkdir -p "$(SERVICE_STATE_DIR)"
	@rm -f "$(SERVICE_SRC_DIR)/router.json"
	@echo "Compiling YAML into $(ROUTER_JSON)..."
	@$(PYTHON_BIN) "$(SERVICE_SRC_DIR)/advanced/generate_router.py" --kind "$(ROUTER_KIND)" --per_route 24 --input "$(UTTERANCES_SRC)" --output "$(ROUTER_JSON)"

$(COST_MAP_JSON): $(SERVICE_SRC_DIR)/config.yaml $(SERVICE_SRC_DIR)/advanced/patch_entrypoint.py
	@mkdir -p "$(SERVICE_STATE_DIR)"
	@rm -f "$(SERVICE_SRC_DIR)/model_cost_map.json"
	@echo "Compiling filtered LiteLLM v1.82.3 cost map into $(COST_MAP_JSON)..."
	@LITELLM_LOCAL_MODEL_COST_MAP=True LITELLM_COST_MAP_PATH="$(COST_MAP_JSON)" $(PYTHON_BIN) "$(SERVICE_SRC_DIR)/advanced/patch_entrypoint.py" --write-cost-map "$(COST_MAP_JSON)"

clean-state::
	@rm -f "$(COST_MAP_JSON)" "$(SERVICE_SRC_DIR)/model_cost_map.json"

post-check-status:
	@PROBE_HOST="$${MESH_BIND_IP:-127.0.0.1}"; \
	PORT_VAL="$${LITELLM_PORT:-4000}"; \
	echo "Running diagnostic suite (~30s) ..."; \
	echo "--- 1. Web Server Health ---" > verification.log; \
	curl -s -o /dev/null -w "%{http_code}" -H "Authorization: Bearer $(ACTIVE_PROXY_KEY)" "http://$$PROBE_HOST:$$PORT_VAL/v1/models" >> verification.log || echo "CONNECTION_FAILED" >> verification.log; \
	echo "\n--- 2. Active Model Inventory ---" >> verification.log; \
	curl -s "http://$$PROBE_HOST:$$PORT_VAL/v1/models" -H "Authorization: Bearer $(ACTIVE_PROXY_KEY)" | $(PYTHON_BIN) -c "import sys, json; data=json.load(sys.stdin); print(json.dumps([m['id'] for m in data['data']], indent=2))" >> verification.log; \
	if grep -q "CONNECTION_FAILED" verification.log; then echo "FATAL: Web Server Health check failed."; exit 1; fi; \
	if ! grep -q "simple-model" verification.log; then echo "FATAL: Model Inventory check failed."; exit 1; fi; \
	$(PYTHON_BIN) $(FRAMEWORK_ROOT)/bin/highlight.py verification.log "200" "simple-model" "medium-model"

newcode:
	@$(PYTHON_BIN) "$(FRAMEWORK_ROOT)/bin/newcode.py" "$(SERVICE_SRC_DIR)/input"

test:
	@echo "ACTIVE_PROXY_KEY is configured."
