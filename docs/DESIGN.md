# Meta(Agent) Architecture and Design

Meta(Agent) is the public Apache-2.0 distributed AI cluster and service
orchestration framework inside the Metaxy workspace (directory
PROJECTS_ROOT/agent, remote metaesque/agent, Python package mxy.agent, CLI
wrapper magent, reserved local BorgWebServer port 7713).

## 1. Philosophy, Taxonomy, and Uniform Multi-Host Geometry

- **Incremental Expansion and Zero Straight-Jacket Boundary:** Meta(Agent) lets
  operators validate personal agent workflows on a dual-use laptop (Tier 0) and
  expand incrementally into dedicated hardware without stranding prior nodes.
  The framework provisions surrounding databases, proxies, runners, sandboxes,
  and telemetry while remaining unopinionated about user-space agent prompts,
  personas, and internal workflows inside OpenClaw.
- **Meta(Claw) Host Umbrella Versus Meta(Agent) Framework:** Meta(Claw) denotes
  the private four-part host umbrella at METACLAW_PARENT containing workspace/
  (centralized on the Control node for agent personas and transcripts),
  external/ (high-capacity model and archive volumes), local/ or config/
  (private hardware overlays and age-encrypted secret backups), state/
  (high-churn runtime state under state/agent/), and a legacy repo symlink to
  workspace/src/projects/agent. Every laptop, control, and compute node shares
  the uniform path METACLAW_PARENT/workspace/src/projects/agent.
- **Four Functional Planes Decoupled from Six Growth Tiers:** Modular JSON
  fragments (.planes.json, .tiers.json, and services/*/{.service,.provider}.json
  compiled by DocCompiler) separate functional roles (Planes) from cluster
  maturity stages (Tiers 0, 1, 2, 3A, 3E, and 4):
  1. **Control Plane (Singleton Ingress and Routing Hub):** Hosts OpenClaw
     Gateway, LiteLLM Proxy, Redis, Grafana, ingress/IAM, and a local bare-metal
     Ollama runner keeping the low-latency Judge model hot. Only one node per
     cluster may claim Control to prevent workspace lock contention.
  2. **Compute Plane (Expandable Intelligence Engine):** Scales horizontally
     across one or more GPU/UMA hosts running LLM, diffusion, speech, and
     acoustic runners.
  3. **Archive Plane (Trusted Context and Telemetry):** Hosts PostgreSQL with
     pgvector, Qdrant, Neo4j, Gitea, VictoriaLogs, VictoriaMetrics, and tracers.
  4. **Execution Plane (Isolated Blast Zone):** Isolates volatile code
     sandboxes, SearXNG, Crawl4AI, Browser Use, and CI pipelines from trusted
     data stores.

## 2. Three-Tier Configuration, Secret, and State Isolation

1. **Static Non-Secret Overlays (METACLAW_CONFIG):** Hardware asset JSON files,
   custom utterance sets, private Grafana dashboards, and secrets.age live in
   METACLAW_CONFIG, synced across nodes without exposing workspace memories.
2. **Isolated Mode 0600 SecretStore:** Raw API keys, proxy master keys, and
   generated PostgreSQL/Redis passwords live outside workspace mounts in mode
   0700 ~/.config/mxy/agent/secrets/ as mode 0600 per-scope JSON files with
   explicit magent secrets backup and restore commands.
3. **Evacuated Runtime State (METACLAW_PARENT/state/agent/):** Rendered dotenvs,
   .env.cluster, profile.json, router.json, utterances-agents.yaml, .metal and
   .state_* stamps, compiled HTML guides, verification logs, Ollama PID/log
   files, dynamic packaging file lists, and mutable OpenClaw config/ live under
   state/agent/ so running services mutate zero files inside PROJECTS_ROOT/agent
   and soft resets archive gateway history before teardown.
4. **Native Infrastructure Features (agent/features/):** Hardware-coupled
   cluster capabilities (ClawDisk distributed storage and Kasa smart-strip power
   and GPU sysfs/chroot telemetry) live in tracked top-level features/ modules
   rather than user-space workspace repositories.

## 3. Physical Network, Lifeline, and Container Hardening

- **Wired Star LAN and Tailscale Mesh Lifeline:** Inter-node cluster traffic
  requires hardwired multi-gigabit Ethernet in a non-daisy-chained Star
  topology to avoid Wi-Fi half-duplex jitter on large context transfers. Remote
  nomadic clients traverse CGNAT via Tailscale WireGuard mesh IPs (with
  tailscale serve providing HTTPS Secure Contexts for browser WebCrypto
  pairing). Headless servers enforce bare-metal Tailscale (.metal) so Docker
  teardowns never sever SSH lifelines, and cluster CLIs invoke native OpenSSH
  ssh/scp binaries via subprocess.
- **Docker Baseline, Naming, and Plane-Scoped Bindings:** Every node installs
  Docker Engine to manage the shared openclaw-network bridge and names
  containers PROVIDER-SERVICE. Internal-bridge and local-operator ports
  (OpenClaw 18789, PostgreSQL 5432, authenticated Redis 6379, SearXNG 9003,
  Crawl4AI 11235, Browser Use 8080, Qdrant 6333/6334, Neo4j 7474/7687) bind
  127.0.0.1, while mesh services (LiteLLM 4000, VictoriaMetrics 8428,
  VictoriaLogs 9428, Grafana 3000, media runners, bare-metal Ollama 11434, and
  rank-0 vLLM 8000) bind MESH_BIND_IP.

## 4. Asymmetric Compute Runners, APU Vulkan, and ClawDisk Mesh

- **Asymmetric Dual-Spark vLLM and Media-Dedicated APU Topology:**
  ClusterPlanner and NodeOrchestrator assign bare-metal Ollama on control
  (pinning gemma4:e4b for judge-model and simple-model), containerized
  tensor-parallel vLLM over point-to-point 200GbE ConnectX-7 RoCEv2 across
  chained NVIDIA GB10 nodes (serving concurrent PagedAttention batches for
  medium-model with fast non-thinking budgets and complex-model with 32k output
  and deep reasoning enabled), and media runners (ComfyUI with LRU VRAM
  caching, Stable Audio, and CPU Kokoro TTS) on unified-memory APU compute
  nodes without UMA contention from retired checkpoint-named tiers.
- **Linux HWE and AMD APU Vulkan Acceleration:** Bleeding-edge RDNA 3.5 APUs
  require Linux 7.0+ HWE kernels and bypass ROCm PCI-ID and SVM limits via
  OLLAMA_VULKAN=1, OLLAMA_IGPU_ENABLE=1, and ROCR_VISIBLE_DEVICES=none (never
  HIP_VISIBLE_DEVICES=-1), paired with automated libvulkan1,
  mesa-vulkan-drivers, and render/video group provisioning in ollama/install.sh
  and localized binaries under services/runners/ollama/bin/ollama.
- **ClawDisk AutoFS/NFS Virtual Filesystem:** ClawDisk exposes deterministic
  cluster paths at /mnt/cluster/HOST/home/metaclaw and /mnt/cluster/ext/SSD
  using AutoFS replicated-server failover, remounts cross-platform exFAT SSDs
  through userspace exfat-fuse to satisfy Linux NFS export requirements, and
  tiers storage across Tier-1 internal NVMe (databases, Git, hot weights),
  Tier-2 fast external/10GbE flash (warm checkpoints, media, Quantified Self
  working sets), and Tier-3 cold archives/3-2-1 detached backups managed by
  deterministic Python bin-packing and cryptographic deduplication.

## 5. Observability, Persona Schema, and Two-Stage Prompt Routing

- **Decoupled Telemetry and Host Introspection:** Edge Fluent Bit forwarders
  and Telegraf collectors (using read-only /hostfs chroot escapes for
  driverless GPU and Kasa unicast power scraping) stream logs and metrics to
  central VictoriaLogs and VictoriaMetrics stores queried by Grafana and
  wrapped by ServiceProbe.
- **Workspace Persona Split and Bounded ReAct Loops:** Each workspace persona
  separates infrastructure metadata (workspace/agents/TEAM/NAME.yaml declaring
  model, token/temperature constraints, tools, skill_signature, and is_lead)
  from mutable Markdown state (NAME/{SOUL,IDENTITY,SECURITY,MEMORY}.md) under
  canonical TEAM_MEMBER IDs, with explicit ReAct retry ceilings in SECURITY.md
  and registered-tool allowlist intersection in patch_routing.py.
- **Modular Two-Stage Prompt Routing and Offline Pricing:** Separates
  Prompt-to-Agent domain intent from Prompt-to-Model tier selection across
  three free local complexity tiers (simple, medium, complex) plus functional
  judge-model and billed cloud fallbacks (frontier). Pluggable OpenClaw hooks
  (pass_through.js, lexical_predictive.js, semantic_predictive.js enabled via
  hooks.allowConversationAccess) and LiteLLM (<=100-item chunked embeddings,
  least-busy multi-node expansion, scoped ToolCallInterceptor coercion, < 500
  KB offline model_cost_map.json under LITELLM_LOCAL_MODEL_COST_MAP=True, and
  reactive Gemini API fallbacks) protect frontier budgets and hot VRAM
  residency.

## 6. Option 1B Python Package Layout and Build Inheritance

- **mxy.agent Subpackages (1:1 Seatbelt Tests):** mxy.agent.core (HostPaths,
  SecretStore, EnvInstantiator, NodeOrchestrator, ClusterSyncer),
  mxy.agent.hardware (Device, ComputeNode, HardwareRegistry),
  mxy.agent.taxonomy (ServiceCatalog, ClusterPlanner, DocCompiler), and
  mxy.agent.services (ServiceProbe).
- **Split Makefiles:** agent/Makefile includes ../.Makefile.inherit while all
  service Makefiles include services/.Makefile.service.
