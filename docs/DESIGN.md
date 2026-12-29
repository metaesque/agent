# Meta(Agent) Architecture and Design

Meta(Agent) is the public Apache-2.0 cluster and service orchestration project
inside the Metaxy workspace (directory PROJECTS_ROOT/agent, remote
metaesque/agent, Python package mxy.agent, CLI wrapper magent, reserved local
BorgWebServer port 7713).

## 1. Taxonomy and Uniform Multi-Host Geometry

- **Meta(Claw) Host Umbrella Versus Meta(Agent) Framework:** Meta(Claw) denotes
  the private four-part host umbrella rooted at METACLAW_PARENT containing
  workspace/ (agent personas and workspace repositories), external/
  (high-capacity model and database volumes), local/ or config/ (private
  non-secret hardware overlays and encrypted secret backup archives), state/
  (untracked high-churn runtime state namespaced under state/agent/), and a
  relative repo symlink pointing to workspace/src/projects/agent. Meta(Agent)
  denotes this public framework repository residing at PROJECTS_ROOT/agent.
- **Uniform Depth Across Laptop, Control, and Compute Nodes:** Every host in the
  mesh (operator laptop, control node, and headless compute nodes) uses the
  identical path METACLAW_PARENT/workspace/src/projects for metaxy and
  METACLAW_PARENT/workspace/src/projects/agent for Meta(Agent). Only control
  plane hosts clone private agent persona repositories at
  METACLAW_PARENT/workspace; compute-only nodes create the intermediate
  directory skeleton without cloning private persona files.

## 2. Three-Tier Configuration, Secret, and State Split

1. **Static Non-Secret Private Overlays:** Per-node hardware JSON records,
   custom utterance sets, private Grafana dashboards, and optional
   age-encrypted disaster-recovery secret archives (secrets.age) live in
   METACLAW_CONFIG (resolving METACLAW_PARENT/local, agent/data/local, or
   METACLAW_PARENT/config via HostPaths.resolveConfigDir while guarding against
   collisions with PROJECTS_ROOT/config).
2. **Isolated Mode 0600 SecretStore:** Raw API keys, proxy master tokens, and
   generated service passwords (including PostgreSQL and Redis credentials)
   live outside workspace mounts in mode 0700 ~/.config/mxy/agent/secrets/ as
   mode 0600 per-scope JSON files managed by mxy.agent.core.SecretStore, with
   explicit age-encrypted backup and restore commands exposed via magent
   secrets.
3. **Evacuated Runtime State Tree:** Rendered mode 0600 dotenv files,
   .env.cluster DNS and MESH_BIND_IP maps, profile.json, compiled LiteLLM
   router.json and utterances-agents.yaml files, .metal and .state_* stamps,
   HTML service guides, verification logs, bare-metal Ollama PID/log files,
   packaging file lists, and mutable OpenClaw config/ directories live outside
   workspace mounts under METACLAW_PARENT/state/agent/ (resolved via
   HostPaths.resolveAgentStateDir and HostPaths.resolveTargetStateDir) so
   running services mutate zero files inside PROJECTS_ROOT/agent.

## 3. Option 1B Python Package Layout

All production classes live under lib/python/mxy/agent/ with 1:1 Seatbelt unit
test parity under tests/python/mxy/agent/:

- **mxy.agent.core:** HostPaths (zero-CWD umbrella, workspace, config, secret,
  and state/agent path resolution), SecretStore (atomic 0600 secret
  persistence, legacy .env.json migration, and age-encrypted archive backup and
  restore), EnvInstantiator (state/agent dotenv rendering, seeded empty-key
  population, and drifted-path self-healing), NodeOrchestrator (provider
  symlink creation, multi-node COMPUTE_RUNNER_URLS discovery, Tailscale
  MESH_BIND_IP resolution, GPU/Vulkan seeding, and state .env.cluster DNS
  generation), and ClusterSyncer (tracked-only fast-forward Git sync, config
  rsync, 80-column TextTable reporting, and cross-node HEAD SHA parity
  enforcement).
- **mxy.agent.hardware:** Device (base asset model for nodes, SSDs, switches,
  and smart power strips), ComputeNode (injectable Darwin and Linux CPU, UMA
  GPU, lsblk UUID, and USB speed probes), and HardwareRegistry (zero-CWD
  hardware JSON loading, atomic persistence, and hostname matching).
- **mxy.agent.taxonomy:** ServiceCatalog (modular .tiers.json, .planes.json,
  .service.json, and .provider.json assembly and validation), ClusterPlanner
  (singleton plane eviction and tier/OS/priority provider matrix resolution),
  and DocCompiler (PLANES.md, TIERS.md, SERVICES.md, and dark-mode HTML guide
  compilation).
- **mxy.agent.services:** ServiceProbe (provider-agnostic Docker inspect/logs
  and state/agent bare-metal PID/logfile telemetry probes).

## 4. Network Hardening, Routing, and Build Inheritance

- **Plane-Scoped Host Port Bindings:** Local-operator and internal-bridge
  containers (OpenClaw Gateway, PostgreSQL, password-protected Redis, SearXNG,
  Crawl4AI, Browser Use, Qdrant, Neo4j) bind strictly to 127.0.0.1 while
  communicating over internal Docker bridge aliases. Cross-node mesh services
  (LiteLLM, VictoriaMetrics, VictoriaLogs, Grafana, ComfyUI, Kokoro, Stable
  Audio, and bare-metal Ollama) bind to MESH_BIND_IP (the node Tailscale IP on
  multi-node clusters, falling back to 127.0.0.1 standalone).
- **LiteLLM Multi-Node Tool Routing:** LiteLLM declares model_info
  supports_function_calling true on tool-capable ollama_chat tiers, scopes
  ToolCallInterceptor JSON coercion strictly to declared request tools, batches
  router embeddings in <=100-item chunks, and expands COMPUTE_RUNNER_URLS under
  least-busy load balancing across active compute nodes.
- **Split Makefile Inheritance and Gitignore Governance:** Top-level
  agent/Makefile includes ../.Makefile.inherit while all 41 service Makefiles
  include services/.Makefile.service (passing --env-file from state/agent/).
  Tracked files include source, tests, templates, Makefiles, and governance
  docs; gitignored patterns block *.age, .env*, profile.json, router.json,
  bin/.venv/, tmp/, agent_bundle*.txt, and the 27 runtime singular-to-plural
  symlinks in services/.gitignore (keeping real directories services/ci/ and
  services/iam/ tracked).
