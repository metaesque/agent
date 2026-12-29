# Forensic Security and Architecture Audit Catalog (P0 and P1)

This document records the baseline security, routing, networking, and OPSEC
defects identified during the onboarding audit of legacy Meta(Claw) into
Meta(Agent) under PROJECTS_ROOT/agent. Items marked Mitigated in Phase 1 through
Phase 3 reflect enforced controls in the repository; the Docker socket proxy
item under P0-1 remains queued for a dedicated sandbox containment sprint.

## P0 Findings (Critical Containment, Routing, and Network Exposure)

- **P0-1 Secret and State Self-Exposure via Gateway Workspace Mounts:** The
  openclaw-gateway container bind-mounts METACLAW_WORKSPACE read-write
  alongside /var/run/docker.sock with GID 0. Placing workspace/src/projects
  inside METACLAW_WORKSPACE means in-tree secret caches or rendered runtime
  files inside agent/ would be readable and mutable by containerized agents.
  Phase 1 mitigation: mxy.agent.core.SecretStore evacuated in-tree .env.json
  caches into mode 0600 per-scope JSON files under mode 0700
  ~/.config/mxy/agent/secrets/ outside workspace mounts. Phase 3 mitigation:
  EnvInstantiator, NodeOrchestrator, ClusterSyncer, ServiceProbe, and the split
  Makefile layers evacuated rendered .env files, .env.cluster, profile.json,
  router.json, utterances-agents.yaml, .metal and .state_* stamps, verification
  logs, and mutable OpenClaw config/ into METACLAW_PARENT/state/agent/, and
  added explicit age-encrypted secret backup and restore archives under
  METACLAW_CONFIG/secrets.age. Follow-on sandbox sprint gate: replace direct
  /var/run/docker.sock group access with a scoped Docker socket proxy or gVisor
  boundary after profiling OpenClaw container API calls.
- **P0-2 LiteLLM v1.82.3 and Ollama Tool-Call Loop:** In
  services/proxies/litellm/config.yaml, local ollama_chat model entries
  previously omitted model_info with supports_function_calling set to true,
  causing LiteLLM to downgrade native tool schemas into prompt text and loop.
  Phase 3 mitigation: declared model_info supports_function_calling true across
  tier and local ollama_chat model entries, registered active ollama_chat model
  tags in services/proxies/litellm/advanced/patch_entrypoint.py, and added a
  two-turn --tool-test function-calling round-trip verifier in
  bin/litellm_test.py.
- **P0-3 Unscoped ToolCallInterceptor JSON Coercion:** In
  services/proxies/litellm/advanced/patch_entrypoint.py, ToolCallInterceptor
  previously coerced arbitrary assistant JSON responses containing name and
  parameters keys into tool_calls without verifying declared request tools, and
  commented out chunked_encode_queries. Phase 3 mitigation: intersected
  candidate tool names strictly against active request tools (respecting
  tool_choice none and preserving native tool_calls) and re-enabled bounded
  <=100-item chunked_encode_queries embedding batches.
- **P0-4 Single-Node Compute Plane Bottleneck:** NodeOrchestrator previously
  bound MEDIUM_MODEL_API_BASE and COMPLEX_MODEL_API_BASE solely to the first
  compute node in profile.json rather than distributing inference across active
  compute-plane hosts. Phase 3 mitigation: NodeOrchestrator.resolveComputeUrls
  seeds comma-separated COMPUTE_RUNNER_URLS across all active Ollama compute
  runners, patch_entrypoint.py expands multi-node model_list deployments at
  container startup, and config.yaml sets router_settings.routing_strategy to
  least-busy.
- **P0-5 Wildcard 0.0.0.0 Host Port Bindings:** Managed Docker Compose services
  and bare-metal Ollama previously bound 0.0.0.0 across all host network
  interfaces, and Redis ran without authentication. Phase 3 mitigation: locked
  local-operator and internal-bridge host ports (OpenClaw 18789, PostgreSQL
  5432, Redis 6379, SearXNG 9003, Crawl4AI 11235, Browser Use 8080, Qdrant
  6333/6334, Neo4j 7474/7687) to 127.0.0.1, bound cross-node mesh endpoints
  (LiteLLM 4000, VictoriaMetrics 8428, VictoriaLogs 9428, Grafana 3000, ComfyUI
  8188, Kokoro 8880, Stable Audio 5000, and bare-metal Ollama 11434) to
  NodeOrchestrator-resolved MESH_BIND_IP (node Tailscale IP on multi-node
  clusters, 127.0.0.1 standalone), and enforced SecretStore-backed requirepass
  authentication on Redis.

## P1 Findings (Cross-OS Portability, Sandbox Variables, and OPSEC)

- **P1-1 macOS Darwin Binary Archive Mismatch:** In
  services/runners/ollama/install.sh, bare-metal downloads previously hardcoded
  Linux release archives on Darwin arm64 hosts. Phase 3 mitigation: branched
  install.sh on uname -s and uname -m to fetch native macOS Darwin archives on
  arm64/x86_64 Macs while preserving Linux x86_64/arm64 tar.zst and tgz
  extraction and scoping Linux systemd cleanup strictly to Linux hosts.
- **P1-2 Undefined Sandbox Volume Variable:** In
  services/sandboxes/docker-dood/docker-compose.yml, the workspace bind mount
  previously referenced undefined OPENCLAW_WORKSPACE instead of
  METACLAW_WORKSPACE. Phase 3 mitigation: bound required METACLAW_WORKSPACE in
  docker-compose.yml and added HostPaths.resolveWorkspace resolution plus a
  pre-up directory existence guard in services/sandboxes/docker-dood/Makefile.
- **P1-3 License Alignment and Tracked OPSEC Artifacts:** Legacy Meta(Claw)
  shipped a GPL-3.0 LICENSE alongside tracked personal documentation,
  environment file inventories (WORKSPACE.files, CONFIG.files, STORAGE.files),
  and non-allowlisted home path defaults. Phase 1 and Phase 2 mitigation:
  adopted Apache-2.0, evacuated personal notes and historical backups into
  untracked METACLAW_CONFIG/evacuated_agent_docs/, initialized clean Day-1
  public repository history verified by PublicLeakAuditor in strict mode, and
  routed dynamic packaging file lists in Phase 3 through
  METACLAW_PARENT/state/agent/.
