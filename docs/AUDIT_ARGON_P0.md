# Forensic Security and Architecture Audit Catalog (P0 and P1)

This document records the baseline security, routing, networking, and OPSEC
defects identified during the onboarding audit of legacy Meta(Claw) into
Meta(Agent) under PROJECTS_ROOT/agent. Items marked Mitigated in Phase 1 are
enforced on disk today; items marked Queued for Phase 3 define mandatory
engineering gates before untrusted multi-agent or WAN exposure.

## P0 Findings (Critical Containment, Routing, and Network Exposure)

- **P0-1 Secret Self-Exposure via Gateway Workspace Mounts:** The
  openclaw-gateway container bind-mounts METACLAW_WORKSPACE read-write
  alongside /var/run/docker.sock with GID 0. Placing workspace/src/projects
  inside METACLAW_WORKSPACE means any in-tree secret caches or rendered
  runtime files inside agent/ are readable and mutable by containerized
  agents. Phase 1 mitigation: mxy.agent.core.SecretStore evacuated all
  in-tree .env.json caches across every host into mode 0600 per-scope JSON
  files under mode 0700 ~/.config/mxy/agent/secrets/ outside workspace
  mounts. Phase 3 gate: evacuate remaining rendered .env files, .env.cluster,
  profile.json, router.json, utterances-agents.yaml, and mutable
  services/gateways/openclaw/config/ state into METACLAW_PARENT/state/ and
  replace direct Docker socket group root access with a scoped socket proxy
  or gVisor boundary.
- **P0-2 LiteLLM v1.82.3 and Ollama Tool-Call Loop:** In
  services/proxies/litellm/config.yaml, local ollama_chat model entries omit
  model_info with supports_function_calling set to true. Without that flag,
  LiteLLM downgrades native tool definitions into prompt-injected text
  blocks, causing local Ollama chat models to re-emit tool payloads in an
  infinite turn loop. Phase 3 gate: add explicit model_info
  supports_function_calling declarations to all tool-capable ollama_chat
  model entries and add an automated tool-call round-trip verification test.
- **P0-3 Unscoped ToolCallInterceptor JSON Coercion:** In
  services/proxies/litellm/advanced/patch_entrypoint.py, ToolCallInterceptor
  coerces any JSON assistant response containing name and parameters keys
  into structured OpenAI tool_calls without verifying that the active request
  declared matching tools, corrupting plain JSON data responses. In the same
  patch, chunked_encode_queries is commented out, leaving large semantic
  utterance batches vulnerable to embedding payload overflows. Phase 3 gate:
  intersect candidate tool names strictly against declared request tools
  before coercion and re-enable bounded chunked embedding calls.
- **P0-4 Single-Node Compute Plane Bottleneck:** NodeOrchestrator and legacy
  orchestration bind MEDIUM_MODEL_API_BASE and COMPLEX_MODEL_API_BASE solely
  to the first compute node entry in profile.json rather than distributing
  inference load across all active compute-plane hosts (such as compute,
  spark1, and spark2). Phase 3 gate: emit multi-deployment LiteLLM model_list
  entries across all compute-plane runners that host each target model weight
  and configure least-busy or latency-based router load balancing.
- **P0-5 Wildcard 0.0.0.0 Host Port Bindings:** Managed Docker Compose
  services (Gateway 18789, LiteLLM 4000, PostgreSQL 5432, unauthenticated
  Redis 6379, VictoriaMetrics 8428, VictoriaLogs 9428, SearXNG 9003) and
  bare-metal Ollama (11434) bind 0.0.0.0 across all host network interfaces.
  On portable laptops or dual-homed hosts, wildcard binds expose unencrypted
  internal services and unauthenticated Redis caches to untrusted LANs.
  Phase 3 gate: restrict service port bindings to 127.0.0.1 loopback plus the
  node Tailscale mesh IP, and enforce requirepass authentication on Redis.

## P1 Findings (Cross-OS Portability, Sandbox Variables, and OPSEC)

- **P1-1 macOS Darwin Binary Archive Mismatch:** In
  services/runners/ollama/install.sh, bare-metal binary downloads hardcode
  Linux release archives even when executed on Darwin arm64 hosts. Phase 3
  gate: branch on uname -s and uname -m so Darwin hosts use native macOS
  bundles while Linux hosts select x86_64 or arm64 tarballs cleanly.
- **P1-2 Undefined Sandbox Volume Variable:** In
  services/sandboxes/docker-dood/docker-compose.yml, the container volume
  specification references undefined OPENCLAW_WORKSPACE instead of
  METACLAW_WORKSPACE, mounting an empty fallback path. Phase 3 gate: align
  sandbox volume variables with HostPaths.resolveWorkspace and add pre-up
  template validation.
- **P1-3 License Alignment and Tracked OPSEC Artifacts:** Legacy Meta(Claw)
  shipped a GPL-3.0 LICENSE alongside tracked personal documentation
  (docs/personal/, docs/legacy/OPENCLAW.md, docs/legacy/TODO.org,
  docs/legacy/OC.md, docs/legacy/ROADMAP.md), environment file inventories
  (WORKSPACE.files, CONFIG.files, STORAGE.files), and non-allowlisted home
  path defaults. Phase 1 mitigation: replaced LICENSE with Apache-2.0,
  evacuated personal notes and historical .versions backups into untracked
  METACLAW_CONFIG/evacuated_agent_docs/, scrubbed compose and bootstrap
  defaults, and verified zero Tier-A and zero Tier-B findings under
  PublicLeakAuditor strict mode ahead of Phase 2 clean Day-1 repository
  initialization.
