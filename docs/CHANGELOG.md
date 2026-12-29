# Meta(Agent) Changelog

Chronological record of architectural, security, orchestration, and hardware
enablement milestones across Meta(Agent) and its legacy Meta(Claw) lineage.

## [2026-12-29] - Phase 4 Dual-Spark RoCEv2 vLLM, APU Media, Vulkan, & Routing

### Added

- **Containerized Dual-Spark RoCEv2 vLLM Runner:** Added
  services/runners/vllm/{.env.template,docker-compose.yml,Makefile} and
  NodeOrchestrator._seedVllmSecrets to chain two 128 GB NVIDIA GB10 nodes over
  200GbE ConnectX-7 RoCEv2 (TP=2, rank-1 --headless, rank-0 bound to Tailscale
  MESH_BIND_IP:8000) serving unsloth/DeepSeek-V4-Flash-0731 with concurrent
  PagedAttention batching (VLLM_MAX_NUM_SEQS=8).
- **Media-Dedicated APU Topology and Cold-Swap Scout Tier:** Dedicated the
  128 GB Strix Halo compute host to hot ComfyUI (--normalvram --cache-lru 3),
  Stable Audio, and Kokoro TTS while staging 109B Scout on NVMe behind a new
  LiteLLM scout-model tier with 15-minute idle eviction.
- **Non-Interactive Topology CLI and GB10 Planner:** Added
  ClusterPlanner.isSparkGb10, ClusterPlanner.reconcileProfile, and magent
  topology (--runners, --routing-strategy, --granularity) alongside Node.js
  routing tests in tests/javascript/TestOpenclawRouting.test.mjs.
- **Metaxy Governance Synthesis:** Consolidated legacy architectural, runtime,
  and operational documentation into docs/{AGENTS,DESIGN,DECISIONS,
  IMPLEMENTATION,CHANGELOG}.md.

### Fixed

- **Linux AMD APU Vulkan Prerequisites:** Updated
  services/runners/ollama/install.sh and Makefile to install missing libvulkan1
  and mesa-vulkan-drivers packages before version early-exit, add the operator
  account to render and video groups, and activate render group access via sg
  render when launching bare-metal Ollama.
- **OpenClaw Tool Allowlist Pruning and Routing Hooks:** Added
  resolveAgentTools in services/gateways/openclaw/patch_routing.py to map
  workspace tool aliases, intersect declared YAML tools against registered
  OpenClaw tools, and downgrade stub-only personas to minimal profile; fixed
  ctx.agentId lookup and fenced-JSON Judge parsing in lexical_predictive.js and
  implemented cached skill-embedding matching in semantic_predictive.js.

## [2026-12-29] - Phase 3 Security Hardening, state/agent Evacuation, & Parity

### Added

- **Evacuated state/agent Runtime Tree and age Backups:** Added
  HostPaths.resolveAgentStateDir, SecretStore.backupArchive, and
  SecretStore.restoreArchive (magent secrets backup/restore), moving all
  rendered dotenvs, .env.cluster, profile.json, router.json,
  utterances-agents.yaml, stamps, Ollama PID/log files, and mutable OpenClaw
  config/ under METACLAW_PARENT/state/agent/.
- **Multi-Node LiteLLM Tool-Call Verifier:** Added
  NodeOrchestrator.resolveComputeUrls, runtime deployment expansion and scoped
  ToolCallInterceptor coercion in patch_entrypoint.py, least-busy routing in
  litellm/config.yaml, and --tool-test in bin/litellm_test.py.

### Fixed

- **Plane-Scoped Port Bindings, Redis Auth, and Darwin Ollama:** Locked local
  and internal-bridge ports to 127.0.0.1, bound cross-node mesh services to
  Tailscale MESH_BIND_IP, enforced Redis requirepass, added macOS Darwin
  archive support in ollama/install.sh, normalized POSIX .env.cluster variable
  names, and verified zero wildcard listeners across the 4-node farm.

## [2026-12-28] - Phases 1 & 2 Clean Apache-2.0 Cutover & Option 1B Subpackages

### Added

- **Option 1B Library Decomposition and 1:1 Seatbelt Suite:** Partitioned core
  logic into mxy.agent.{core,hardware,taxonomy,services} with 1:1 unit tests,
  isolated mode 0600 SecretStore scopes under ~/.config/mxy/agent/secrets/,
  ClusterSyncer cross-node Git SHA parity tables, split Makefile inheritance
  (services/.Makefile.service), and clean Day-1 Apache-2.0 public history
  audited by PublicLeakAuditor in strict mode.

## [2026-09-18] - ComfyUI APU Stability & Unicast Power Telemetry

### Added

- **ComfyUI ROCm Environment Guards:** Configured Strix Halo ROCm allocator and
  MIOpen environment overrides to avoid memory allocation deadlocks.

### Changed

- **Targeted Unicast Kasa Polling:** Switched features/kasa/bin/power_kasa.py
  from UDP broadcast discovery to targeted unicast polling to traverse Wi-Fi
  bridge broadcast isolation, and refined cluster_setup.py SSH prompts.

## [2026-08-07] - ClawDisk Distributed Storage Mesh Stabilization

### Added

- **Modular ClawDisk Feature and pullcfg Sync:** Extracted
  features/clawdisk/bin/clawdisk_setup.py and added bin/fetch_hardware_state.py
  (make pullcfg) to sync discovered mount metadata back into METACLAW_CONFIG.

### Changed

- **Stateless AutoFS Failover and exFAT-FUSE NFS Bypass:** Replaced static
  current_host symlinks with comma-separated AutoFS replicated-server maps
  from profile.json, excluded locally attached UUIDs from network triggers, and
  forced userspace exfat-fuse remounts so cross-platform exFAT SSDs export
  cleanly over Linux NFSv4.

## [2026-08-06] - Hardware Mount Schemas & Chroot GPU Telemetry

### Added

- **Hardware Registry Mounts and Driverless GPU Polling:** Added block-device
  UUID mount descriptors in HardwareRegistry and implemented AMD sysfs plus
  privileged /hostfs chroot NVIDIA telemetry polling for Telegraf and Grafana.

## [2026-08-02] - Metrics Observability Stack

### Added

- **TSDB, Collector, and Visualizer Taxonomy:** Added VictoriaMetrics,
  Telegraf, and Grafana service providers with automated pre-boot volume
  ownership initialization and 30-day retention defaults.

## [2026-07-28] - Isolated Ollama Binary Extraction & Modelfile Wrapper

### Added

- **Localized Ollama Daemon and Modelfile Tooling:** Localized bare-metal
  Ollama binaries under services/runners/ollama/, cleaned conflicting global
  /usr/local/bin/ollama services on Linux, and added bin/create_modelfile.py.

## [2026-07-26] - Semantic-Predictive Routing & Hierarchical Orchestrators

### Added

- **Hierarchical Domain Orchestrators and Utterance Extraction:** Introduced
  orchestrator_{lead,chat,code,image,video} personas under canonical
  TEAM_MEMBER IDs and automated skill_signature extraction in patch_routing.py
  with zero-CWD headless cluster plotting in plot_clusters.py.

## [2026-07-21] - LMArena Leaderboard Scraper & SSH TTY Allocation

### Added

- **Per-Agent YAML Tests and LMArena Scraper:** Added YAML tests block parsing
  in bin/openclaw_test.py, Gradio leaderboard scraping in bin/fetch_arena.py,
  pseudo-terminal SSH allocation in cluster_setup.py, null hook bypass returns
  in lexical_predictive.js, and Linux-only AMD APU Vulkan variable scoping.

## [2026-07-20] - Linux 7.0 HWE Enablement & Log Forwarder Decoupling

### Added

- **Global Fluent Bit Mesh and APU Vulkan Enablement:** Decoupled edge log
  forwarders from central VictoriaLogs storage, raised proxy timeouts to
  600s/900s for 100B+ cold starts, enabled Linux 7.0 HWE RDNA 3.5 kernels, and
  established OLLAMA_VULKAN=1, OLLAMA_IGPU_ENABLE=1, and
  ROCR_VISIBLE_DEVICES=none to unlock full 96 GB BIOS UMA frame buffers.

## [2026-06-08] - Native OpenSSH Provisioning & Tailscale Lifeline Guards

### Added

- **Native SSH Cluster Setup and Bare-Metal Tailscale Lifelines:** Replaced
  pure-Python SSH clients with native OpenSSH subprocess calls supporting
  Tailscale machine-identity auth, added centralized cluster_status.py probes,
  protected headless bare-metal Tailscale from container teardown, detached
  Ollama from SSH SIGHUP, and automated initial OpenClaw gateway patching.
