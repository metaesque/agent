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

1. **Static Non-Secret Overlays (METACLAW_CONFIG and Local Overlay Repo):**
   Hardware asset JSON files, custom utterance sets, private Grafana
   dashboards, and secrets.age live in METACLAW_CONFIG, synced across nodes
   without exposing workspace memories. An optional private local Git overlay
   at METAXY_ROOT/local (falling back to METACLAW_PARENT/local) can be
   sparse-checked out onto headless farm nodes (config and agent directories
   only) and fast-forwarded alongside workspace repos by ClusterSyncer.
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

- **Wired Star LAN, Wi-Fi Jitter Proof, and Per-Plane NIC Minimums:** Wi-Fi is
  forbidden for inter-node cluster traffic because half-duplex radio contention
  causes packet collisions and severe tail jitter when serializing 100k+ token
  JSON payloads between Control and Compute. Connect every node directly to one
  central core switch in a non-daisy-chained Star topology to avoid switch
  oversubscription. Per-plane wired minimums: Control 1GbE minimum (2.5GbE
  recommended for subnet routing), Compute 2.5GbE minimum (10GbE recommended
  for rapid token and RAG transfers), and Execution/Archive 2.5GbE minimum for
  Docker image shuffling and continuous vector ingestion.
- **Tailscale Mesh Lifeline and Native OpenSSH:** Nomadic clients behind CGNAT
  traverse residential HFC asymmetrical uplinks via Tailscale WireGuard mesh
  IPs, with tailscale serve generating HTTPS Secure Contexts for browser
  WebCrypto pairing. Headless servers enforce bare-metal Tailscale (.metal) so
  Docker teardowns never sever SSH lifelines, and cluster CLIs invoke host
  OpenSSH ssh and scp via subprocess with StrictHostKeyChecking=accept-new.
- **Docker Baseline, Naming, Healthchecks, and Plane-Scoped Bindings:** Every
  node installs Docker Engine to manage the shared openclaw-network bridge,
  names containers PROVIDER-SERVICE, and declares explicit healthcheck blocks
  in every docker-compose.yml. Internal-bridge and local-operator ports
  (OpenClaw 18789, PostgreSQL 5432, authenticated Redis 6379, SearXNG 9003,
  Crawl4AI 11235, Browser Use 8080, Qdrant 6333/6334, Neo4j 7474/7687) bind
  127.0.0.1, while mesh services (LiteLLM 4000, VictoriaMetrics 8428,
  VictoriaLogs 9428, Grafana 3000, media runners, bare-metal Ollama 11434, and
  rank-0 vLLM 8000) bind MESH_BIND_IP.

## 4. Asymmetric Compute Runners, Storage Taxonomy, and ClawDisk Mesh

- **Four-Category Inference Hosting Taxonomy:** Meta(Agent) classifies LLM
  hosting into four categories: (1) Local Inference Engines/Runners covering
  bare-metal CLI daemons (Ollama, llama.cpp, ExLlamaV2), desktop GUI wrappers
  (LM Studio, Jan, GPT4All, Msty), and enterprise serving engines (vLLM, TGI,
  TensorRT-LLM, SGLang) across Small (<10B), Medium (10-70B), Large (70-120B),
  and Huge (120B-1T+) footprints; (2) Managed Proprietary Cloud APIs (OpenAI,
  Anthropic, Google AI Studio, Cohere); (3) Hardware-Accelerated Open-Weight
  APIs (Groq LPU, Cerebras wafer-scale, Together AI, Fireworks AI); and (4)
  Serverless Ephemeral Hosting (Replicate, RunPod, Hugging Face, SageMaker).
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
- **Four-Kind Storage Provenance and Three-Tier Placement:** Classify cluster
  data by replaceability and I/O profile: (1) Quantified Self and irreplaceable
  personal archives requiring strict 3-2-1 backups with offline detached media;
  (2) regeneratable bulk media and archives prioritizing RAID uptime over
  detached backups; (3) local LLM weights requiring fast sequential reads on
  local USB4/TB5 flash; and (4) vector DBs, agent workspaces, and Git needing
  Tier-1 internal NVMe IOPS. Tier-1 hot storage uses internal PCIe Gen4/5 NVMe
  and 80Gbps TB5; Tier-2 warm storage targets a 10GbE all-flash NAS (~1,200
  MB/s); Tier-3 cold storage uses detached USB SSDs or HDDs.
- **Scale-Out Hardware Sizing (M5 Ultra, TB5, and 21 TB Flash NAS):** On future
  Mac Studio M5 Ultra nodes, buy base 1-2 TB internal NVMe rather than paying
  the $500/TB Apple premium (15,000+ MB/s internal bandwidth only aids swap)
  and attach local 2-4 TB 80Gbps TB5 enclosures (6,000 MB/s per node, avoiding
  10GbE bottlenecks): OWC Envoy Ultra, Acasis TB501 Pro/Max (JHL9480/RTL9210),
  or HyperDrive Next USB4 v2 (25W PD). For the projected ~21 TB 3-year warm
  media pool, candidate all-flash NAS chassis include Asustor Flashstor 6
  FS6706T (~$450, 6x M.2, 2.5GbE), TerraMaster F8 SSD Plus (~$600, 8x M.2,
  10GbE), and QNAP TBS-h574TX (~$1,200, 5x M.2/E1.S, 10GbE+TB4), paired with
  WD Red SN700 (Gen 3 endurance), Crucial P3 Plus (Gen 4 QLC WORM), or Lexar
  NM790 (Gen 4 DRAM-less low heat).
- **Hardened ClawDisk NFS/AutoFS Mesh and Deterministic Migration:**
  ClawDiskManager exposes /mnt/cluster/HOST/shared and /mnt/cluster/ext/SSD
  (never /home/metaclaw) using /32 peer IPs from profile.json, hard NFSv4
  AutoFS options (hard,noatime,timeo=150,retrans=3), idempotent exportfs -ra,
  zero recursive chmod 0777 or chown -R, and userspace exfat-fuse remounts.
  Cross-drive consolidation uses deterministic Python bin-packing
  (parse_annotations.py over INDEX listings) with spark1 internal NVMe as a
  Towers-of-Hanoi staging buffer and jdupes/rmlint cryptographic deduplication.

## 5. Observability, OpenClaw Runtime, and Two-Stage Prompt Routing

- **Decoupled Telemetry and Read-Only State Introspection:** Edge Fluent Bit
  forwarders (tailing evacuated /state/agent/services/runners/ollama/ollama.log
  via read-only AGENT_STATE_DIR mount) and Telegraf collectors (with read-only
  /hostfs chroot escapes and fail-closed KasaTelemetry) stream logs and metrics
  to VictoriaLogs and VictoriaMetrics queried by Grafana and ServiceProbe.
- **OpenClaw Runtime, Bindings, Context Engine, and Swarm Caps:** OpenClaw
  reads JSON5 ~/.openclaw/openclaw.json with hot-reload for safe changes (such
  as model edits) and automatic restart for network binds. Deterministic
  bindings match channel, accountId, and peer (exact peer overrides channel
  wildcards) with per-agent sandbox profiles. Context Engine plugins can
  replace the default legacy linear compaction engine with vector-aware
  assembly, while experimental Swarm Code Mode (agents.run with JSON schema
  outputs) bounds leaf-only fan-out via maxConcurrent and maxTotalPerGroup.
  Machine-local .openclaw/workspace-state.json records setupCompletedAt to
  suppress first-run bootstrap rituals and is never tracked in Git.
- **Workspace Persona Split and Bounded ReAct Loops:** Each workspace persona
  separates YAML metadata (workspace/agents/TEAM/NAME.yaml declaring model,
  constraints, tools, skill_signature, and is_lead) from mutable Markdown state
  (SOUL, IDENTITY, SECURITY, MEMORY) under canonical TEAM_MEMBER IDs, with
  explicit ReAct retry ceilings in SECURITY.md and registered-tool intersection
  in GatewayConfigPatcher and patch_routing.py.
- **Two-Stage Routing, Vector Space Proof, and LMArena Taxonomy:** Separating
  Prompt-to-Agent domain intent from Prompt-to-Model tier selection resolves an
  empirical failure mode: semantic vector routing fails on complexity tiers
  because complex math and complex poetry occupy disjoint vector regions,
  whereas agent skill signatures cluster tightly by domain. LiteLLM chunks
  startup utterance embeddings into <=100-item batches to respect Google API
  limits. Quantitative model ranking maps 5 LMArena arenas (Agent, Chat
  [Text/Search/Vision/Document], Code [WebDev/Image-to-WebDev], Image
  [Text-to-Image/Edit], Video [Text/Image-to-Video/Edit]) through hierarchical
  orchestrators narrowing 60+ categories to ~15 per domain. Multi-tenant farm
  queues reserve owner priority and prefer already-hot VRAM models to prevent
  eviction stalls.
- **Four-Paradigm Routing Trade-Offs and ClawRouter Evaluation:** Evaluated
  routing paradigms span local heuristics such as ClawRouter (14-dimension
  weighted scoring across SIMPLE/MEDIUM/COMPLEX/REASONING plus x402 USDC
  micropayments) and LiteLLM Complexity Router (<1ms, $0.00, weak on nuanced
  semantics), semantic embeddings via LiteLLM Auto Router (100-500ms, ~$0.02/1M
  tokens, strong domain intent), LLM-as-a-Judge hooks (500-2000ms, variable
  judge cost, strongest abstract difficulty scoring), and reactive fallback
  cascading (1000ms+ penalty on failed low-tier runs, guaranteeing output
  quality at the expense of p99 latency).

## 6. Option 1B Python Package Layout and Build Inheritance

- **mxy.agent Subpackages (1:1 Seatbelt Tests):** mxy.agent.core (HostPaths,
  SecretStore, EnvInstantiator, RunnerEnvSeeder, NodeOrchestrator,
  ClusterRepoPlan, ClusterSyncer, FarmEnvBootstrapper, AgentCli),
  mxy.agent.hardware (Device, ComputeNode, HardwareRegistry, ClawDiskManager,
  ConduitProber, ConduitAuditor, KasaTelemetry), mxy.agent.taxonomy
  (ServiceCatalog, ClusterPlanner, DocCompiler), and mxy.agent.services
  (ServiceProbe, GatewayConfigPatcher, LitellmRuntimePatcher, HarnessService,
  HarnessComparator).
- **Split Makefiles:** agent/Makefile includes ../.Makefile.inherit while all
  service Makefiles include services/.Makefile.service without legacy -include
  .env directives.
