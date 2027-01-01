# Meta(Agent) Changelog

Chronological record of architectural, security, orchestration, and hardware
enablement milestones across Meta(Agent) and its legacy Meta(Claw) lineage.

## [2026-12-31] - Local Overlay Sparse Sync & Transactional Farm Bootstrap

### Added

- **Private Local Overlay Sync and Sparse-Checkout Support:** Added
  HostPaths.resolveLocalOverlayDir, ClusterRepoPlan.buildLocalOverlayCmd
  (cone sparse-checkout initializing config and agent directories on headless
  farm nodes), optional local overlay fast-forward and SHA parity tracking in
  ClusterSyncer, and --local-url, --sparse-dirs, and --skip-local flags on
  agent/bin/pull_sync.py with 1:1 mocked unit tests.
- **Transactional Farm Environment Bootstrapper:** Added
  mxy.agent.core.FarmEnvBootstrapper and zero-CWD CLI
  agent/bin/bootstrap_farm_env.py (--dry-run default and --apply over native
  accept-new OpenSSH) to verify or install uv, preserve one-time
  ~/.bashrc.pre-mxy backups, atomically migrate ~/.bashrc from legacy
  source bin/.venv/bin/activate lines to METAXY_ROOT plus config/init.sh, and
  run remote make install-env && make check-env with 80-column TextTable
  telemetry and 1:1 offline tests.
- **Dependency Hygiene Manifest and Operations Docs:** Added
  agent/requirements.txt declaring PyYAML, playwright, and requests, and
  documented bootstrap and local overlay runbooks across IMPLEMENTATION.md,
  DESIGN.md, DECISIONS.md (ADR 14), and CHANGELOG.md.

## [2026-12-30] - Step 5C Storage/Conduits OO, magent CLI, & Legacy Docs

### Added

- **Hardened Storage and Conduit Subpackage Classes:** Extracted
  mxy.agent.hardware.ClawDiskManager, ConduitProber, ConduitAuditor, and
  KasaTelemetry plus mxy.agent.core.AgentCli with 1:1 Seatbelt unit tests,
  converting clawdisk_setup.py, audit_conduits.py, power_kasa.py, and
  magent.py into thin zero-CWD delegates.
- **Complete Legacy Institutional Memory Consolidation:** Migrated all unique
  architectural proofs, hardware sizing, historical root causes, and operator
  runbooks from docs/legacy/ into active docs/{AGENTS,DESIGN,DECISIONS,
  IMPLEMENTATION,CHANGELOG}.md and aligned features/kasa/docs/.

### Changed

- **State-Routed Taxonomy Compilers and Read-Only Telemetry Mounts:** Routed
  DocCompiler.compileCatalog outputs and ServiceCatalog.backupFile .versions/
  archives into METACLAW_PARENT/state/agent/, mounted AGENT_STATE_DIR read-only
  in fluentbit and telegraf compose files, pointed fluent-bit.conf at evacuated
  /state/agent/services/runners/ollama/ollama.log, and repointed
  features/kasa/bin/kasa_alert.sh at VictoriaMetrics /api/v1/query.

### Fixed

- **NFS Scoping, Accept-New SSH, Fail-Closed Kasa, and Process Safety:**
  Removed recursive chmod 0777 and chown -R and blocked /home/metaclaw exports
  in ClawDiskManager (scoping exports to /32 profile.json IPs with
  hard,noatime,timeo=150,retrans=3 and exportfs -ra); enforced
  StrictHostKeyChecking=accept-new in ConduitProber; failed closed to False in
  KasaTelemetry.isControlPlane() when profile.json is absent; removed duplicate
  module docstring and CWD-first file fallback in HarnessService; added
  -sTCP:LISTEN to lsof in ollama/Makefile and browser.py (dropping shell=True);
  removed destructive userdel -r ollama from ollama/install.sh; and added
  vllm-runner checks to verify_shutdown.py.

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

- **ComfyUI ROCm Environment Guards:** Injected PYTORCH_TUNABLEOP_ENABLED=0,
  MIOPEN_FIND_MODE=2, and HSA_ENABLE_SDMA=0 into docker-compose.amd.yml to
  prevent ROCm memory allocation deadlocks and attention compilation loops on
  Strix Halo APUs.

### Changed

- **Targeted Unicast Kasa Polling:** Switched features/kasa/bin/power_kasa.py
  from UDP broadcast (Discover.discover()) to targeted unicast polling
  (Discover.discover_single()) to bypass ISP router (Shaw) firmware updates that
  silently isolated UDP broadcast traffic across Wi-Fi bridges, and refined
  cluster_setup.py SSH prompts.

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
  UUID mount descriptors in HardwareRegistry and implemented AMD sysfs
  (/sys/class/drm/card*) plus privileged /hostfs chroot NVIDIA telemetry
  polling for Telegraf and Grafana dashboards.

### Fixed

- **Telegraf UID-999 Chroot Paradox and Grafana Regex Escaping:** Overrode the
  stock Telegraf Docker entrypoint.sh (which forcibly dropped root to UID 999
  and broke chroot /hostfs GPU scraping) with user root and entrypoint
  ["telegraf"], and fixed double-quoted YAML backslash escaping in Grafana
  healthcheck regexes.

## [2026-08-02] - Metrics Observability Stack

### Added

- **TSDB, Collector, and Visualizer Taxonomy:** Added VictoriaMetrics,
  Telegraf, and Grafana service providers allocated across Archive, Edge, and
  Control planes.

### Fixed

- **Grafana Volume Init and VictoriaMetrics Retention Syntax:** Injected an
  Alpine grafana-init container running chown -R 472:0 prior to boot to resolve
  root volume permission crashes, and changed VictoriaMetrics retention from
  invalid 1M syntax to 30d to resolve startup crashes.

## [2026-07-28] - Isolated Ollama Binary Extraction & Modelfile Wrapper

### Added

- **Localized Ollama Daemon and Llama-4 Modelfile Fix:** Localized bare-metal
  Ollama binaries under services/runners/ollama/, cleared conflicting global
  /usr/local/bin/ollama services on Linux, and added bin/create_modelfile.py
  with explicit Llama-4 start_header_id token boundaries to suppress trailing
  assistant generation leaks.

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

- **Native SSH Provisioning and 90 GB RAM Threshold:** Replaced pure-Python
  SSH clients with native OpenSSH subprocess calls supporting Tailscale
  machine-identity none auth, added centralized cluster_status.py probes, and
  introduced a 90 GB RAM threshold in orchestrate.py routing smaller nodes to
  qwen-3-32b and high-capacity nodes to llama4-scout-q4:109b.

### Fixed

- **Tailscale Lifelines, SIGHUP Detach, and Gateway Patching:** Protected
  headless bare-metal Tailscale (.metal) from container teardown, detached
  Ollama from SSH SIGHUP via nohup with closed stdin, and automated initial
  OpenClaw gateway patching with 600-second local cold-start timeouts.

## [2026-12-31] - Sprint agent-s5e-clean: VllmPuller, SSH/Kasa/CLI Hygiene, & Purge

### Added

- **VllmPuller Service Extraction and 1:1 Tests:** Extracted
  mxy.agent.services.VllmPuller from services/runners/vllm/pull_models.py with
  /mnt/cluster/ext peer shard discovery, reduced pull_models.py to a thin
  zero-CWD delegate, and added offline Seatbelt unit tests in
  tests/python/mxy/agent/services/TestVllmPuller.py.
- **Centralized TSDB URL Resolution:** Added HostPaths.resolveTsdbUrl (merging
  environ, state/agent/.env, state/agent/.env.cluster, and legacy root .env)
  with TestHostPaths coverage inside the 16-method OO cap.

### Changed

- **Zero-CWD <=90L CLI Refactors:** Refactored bin/create_modelfile.py to
  isolate temporary Modelfiles in TemporaryDirectory, split
  bin/openclaw_releases.py under <=90L functions writing to
  state/agent/openclaw_releases.md by default, and anchored
  bin/parse_prompts_gem.py to HostPaths.resolveTargetStateDir with legacy
  fallback.
- **Folded Harness CLI Test Coverage:** Merged all four harness CLI verb tests
  (doctor, list, run, runcmp) from tests/python/TestMagentHarness.py into
  tests/python/mxy/agent/core/TestAgentCli.py.

### Fixed

- **SSH Accept-New and Kasa TSDB Hardening:** Replaced
  StrictHostKeyChecking=no with StrictHostKeyChecking=accept-new across
  bin/sync_cluster.py, bin/cluster_exec.py, bin/fetch_hardware_state.py,
  bin/setup_plane.sh, and features/kasa/bin/stress.py, and rewired
  features/kasa/bin/{manage_electricity_price,stress}.py to
  HostPaths.resolveTsdbUrl.
- **Legacy Make Target Purge and judge.yaml Repair:** Removed dead newcode.py
  targets (newcode, txt, core, cw, wksp, docfiles, cfg) from agent/Makefile and
  services/proxies/litellm/Makefile, and updated
  .workspace.template/agents/judge.yaml to target judge-model with an empty
  registered tool list.

## [2027-01-01] - Sprint AGENT-HARNESS-UX: Farm Coexistence, Venv Link, & Make Hygiene

### Added

- **Dual-Mode GUI Launcher (mxy.agent.services.GuiLauncher):** Extracted GUI
  host resolution, token retrieval, and SSH tunneling from AgentCli into
  GuiLauncher with --farm and --local flags, state/agent/farm_profile.json and
  SecretStore secrets/farm.json fallback under Tier-0 local profiles, and
  automatic local port 18790 tunnel fallback when 127.0.0.1:18789 is occupied,
  backed by 1:1 offline tests in TestGuiLauncher.py.
- **Clone Venv Symlink & MISS Preflight Gate (HarnessComparator):** Symlinked
  PROJECTS_ROOT/.venv into comparator sandbox clones inside stageSandbox and
  added _preflightContenders with stderr warnings plus --skip-missing on
  magent harness runcmp.
- **Worker-Before-Head Spark Boot Ordering (bin/wizard_cluster.py):** Added
  orderWizardNodes to boot headless/worker vLLM nodes ahead of rank-0 head
  nodes while preserving non-vLLM node order, with unit tests in
  TestWizardCluster.py.

### Fixed

- **Tier-0/Tier-2 Farm Endpoint Coexistence (HarnessService):** Added
  farm_profile.json and SecretStore secrets/farm.json fallback in
  HarnessService._resolveCredentials so local Tier-0 laptop profiles keep
  local_farm LiteLLM connectivity without leaking secrets.
- **Duplicate Make Test Recipe & vLLM Wait Timeout:** Removed the duplicate
  test target from agent/Makefile so ../.Makefile.inherit owns test cleanly,
  and guarded the generic wait-healthy:: loop in services/.Makefile.service
  with CUSTOM_WAIT_HEALTHY := 1 in services/runners/vllm/Makefile so
  vllm-runner uses wait-api exclusively during FP8 weight loads.
