# Meta(Agent) Architectural Decision Records

This document preserves architectural decisions made while integrating
Meta(Claw) into the Metaxy multi-repository workspace as Meta(Agent),
including evaluated alternatives and exact reasons why rejected or superseded
options were not chosen.

## ADR 1: Physical Project Directory and Uniform 5-Host Path Geometry

- **Decision:** Place Meta(Agent) as a real directory at
  METACLAW_PARENT/workspace/src/projects/agent across the operator laptop,
  control node, and all headless compute nodes, maintaining a relative
  METACLAW_PARENT/repo symlink for legacy SSH command compatibility.

### Evaluated Options and Why Rejected or Superseded

- **Outward Top-Level Symlink (PROJECTS_ROOT/agent to ../../../repo):**
  Rejected because BaseWorkspacePaths.discoverFormalProjects, root Makefile
  discovery, and static verifiers explicitly skip top-level symlinks, and
  Mode B realpath containment blocks file writes that resolve outside
  PROJECTS_ROOT.
- **Shorter ~/projects Layout on Compute-Only Nodes:** Rejected because
  differing directory depths between control nodes (4 levels below
  METACLAW_PARENT) and compute nodes (2 levels below HOME) cause subtle
  AUTO_PWD and parent-directory resolution drift. Creating the uniform
  workspace/src/projects/agent path on compute hosts costs zero private data
  exposure because private persona files at METACLAW_PARENT/workspace are not
  cloned onto compute nodes.

## ADR 2: Isolated Mode 0600 SecretStore Outside Workspace Mounts

- **Decision:** Evacuate all raw credentials and generated passwords into
  mode 0600 per-scope JSON files inside mode 0700 ~/.config/mxy/agent/secrets
  via mxy.agent.core.SecretStore, resolved dynamically by EnvInstantiator,
  NodeOrchestrator, and CLI test tools.

### Evaluated Options and Why Rejected or Superseded

- **In-Tree .env.json Secret Caches Inside agent/ and services/:** Superseded
  because openclaw-gateway mounts METACLAW_WORKSPACE read-write, exposing any
  secret file under workspace/src/projects/agent to autonomous agent
  containers, and because zero-byte or partially written in-tree .env.json
  files previously triggered fatal JSON decode errors during setup.

## ADR 3: Top-Level services/ and features/ with Split Makefile Layering

- **Decision:** Preserve agent/services/ and agent/features/ at the top level
  of agent/, wire agent/Makefile to include ../.Makefile.inherit, and rename
  legacy agent/.Makefile.inherit to agent/services/.Makefile.service across
  all 41 service category and provider Makefiles. Defer creating agent/data/
  until Phase 2 activation once Makefile inheritance and Option 1B migration
  are complete.

### Evaluated Options and Why Rejected or Superseded

- **Relocating services/ Under agent/data/services/:** Rejected because
  services/ contains 41 executable Makefiles, Dockerfiles, shell installers,
  and Python routing scripts rather than passive data fixtures; moving it
  under data/ breaks container bind-mount paths and operator ergonomics while
  workspace verifiers already permit extra top-level project directories
  alongside bin/, data/, docs/, lib/, and tests/.
- **Sharing One .Makefile.inherit Name Between Workspace and Services:**
  Superseded because workspace projects expect include ../.Makefile.inherit
  to provide unit-test, bundle, and interface indexing targets, whereas
  service subdirectories expect Docker Compose lifecycle targets (up, down,
  apply, wait-healthy, clean-state). Renaming the service layer to
  services/.Makefile.service eliminates the naming and target collision.

## ADR 4: Four-Layer ClusterSyncer Fast-Forward and SHA Parity Enforcement

- **Decision:** Route make pull and make status through
  mxy.agent.core.ClusterSyncer, decoupling tracked dirty checks (git status
  --porcelain --untracked-files=no) from untracked hygiene counts, verifying
  identical HEAD commit SHAs across all cluster nodes for metaxy and agent,
  rendering a single 80-column mxy.core.log.TextTable summary, and exiting
  non-zero on any SSH failure, skipped pull, missing required worktree, or
  commit SHA skew.

### Evaluated Options and Why Rejected or Superseded

- **Unfiltered git status --porcelain Guard in pull_sync.py:** Superseded
  because untracked runtime provider symlinks, .start stamps, and log files
  caused pull_sync.py to print a warning inside multi-page SSH output, skip
  git pull --ff-only, and return exit code 0, leaving remote compute nodes
  silently stranded on older commits.
- **Ignoring /ci and /iam in agent/services/.gitignore:** Rejected during
  Batch 1D verification because services/ci/ and services/iam/ are real
  tracked provider-category directories (whose plural uids equal their
  singular uids), unlike services/ingress which is a symlink to
  services/ingresses/provider. Ignoring /ci or /iam would drop tracked
  Woodpecker and Authelia provider definitions during clean repository init.

## ADR 5: Private History Archive and Clean Day-1 Apache-2.0 Cutover

- **Decision:** Mirror-push the legacy public metaclaw Git history to a
  private archive repository, delete the legacy public remote, re-adopt
  Apache-2.0 across Meta(Agent), evacuate personal notes to METACLAW_CONFIG,
  and initialize public metaesque/agent with a clean Day-1 commit verified by
  PublicLeakAuditor in strict mode.

### Evaluated Options and Why Rejected or Superseded

- **In-Place GitHub Rename Preserving Historical Public Git Log:** Rejected
  because historical commits in the legacy repository contain personal notes,
  roadmap entries with internal Tailscale and DAC IPs, and host paths that
  remain permanently fetchable in Git packfiles even after HEAD file removal.

## ADR 6: Explicit age-Encrypted SecretStore Disaster-Recovery Archives

- **Decision:** Keep runtime secret reads strictly local against mode 0600 JSON
  files in ~/.config/mxy/agent/secrets/, and expose explicit magent secrets
  backup and restore subcommands that stream in-memory scope JSON through age
  recipient encryption into mode 0600 METACLAW_CONFIG/secrets.age outside
  tracked repository paths.

### Evaluated Options and Why Rejected or Superseded

- **Host-Local 0600 Files Without Ciphertext Backup:** Rejected because bare
  rebuild recovery across five hosts would require re-entering upstream cloud
  API keys and re-synchronizing generated database credentials manually.
- **Per-Scope SOPS Ciphertext Mirroring:** Rejected because managing per-file
  SOPS keyrings across macOS and headless Ubuntu nodes adds configuration
  friction with no security gain over a single atomic age archive for a
  single-operator cluster.

## ADR 7: Namespaced METACLAW_PARENT/state/agent/ Runtime State Evacuation

- **Decision:** Evacuate rendered root and per-provider .env files,
  .env.cluster, profile.json, router.json, utterances-agents.yaml, .metal and
  .state_* stamps, compiled HTML guides, verification logs, bare-metal Ollama
  PID/log files, dynamic packaging manifests, and mutable OpenClaw config/
  directories into METACLAW_PARENT/state/agent/ mirroring canonical plural
  services/CATEGORY/PROVIDER/ paths.

### Evaluated Options and Why Rejected or Superseded

- **In-Tree Gitignored Runtime Files Inside PROJECTS_ROOT/agent:** Superseded
  because openclaw-gateway bind-mounts METACLAW_WORKSPACE read-write (P0-1),
  exposing in-tree dotenvs and gateway configs to containerized agents, and
  because dynamic rewrites of utterances-agents.yaml dirtied tracked Git state
  on control nodes.
- **Flat Slug Filenames or Un-Namespaced METACLAW_PARENT/state/ Root:**
  Rejected because directory bind-mounts (such as OpenClaw config/ and static
  DooD binaries) and multi-file provider outputs map cleanly onto canonical
  plural directory trees, while the state/agent/ namespace prevents collisions
  with sibling host tools under METACLAW_PARENT/state/.

## ADR 8: Plane-Scoped Loopback and Tailscale MESH_BIND_IP Port Hardening

- **Decision:** Restrict internal-bridge and local-operator host port mappings
  to 127.0.0.1, enforce SecretStore-generated requirepass authentication on
  Redis, bind cross-node mesh endpoints (LiteLLM, VictoriaMetrics,
  VictoriaLogs, Grafana, media runners, and bare-metal Ollama) to a single
  NodeOrchestrator-resolved MESH_BIND_IP (node Tailscale IP on multi-node
  clusters, 127.0.0.1 standalone), and schedule Docker socket proxy containment
  for a dedicated sandbox sprint.

### Evaluated Options and Why Rejected or Superseded

- **Dual Compose Port Mappings (127.0.0.1:PORT Plus MESH_BIND_IP:PORT):**
  Rejected because whenever MESH_BIND_IP resolves to 127.0.0.1 on an offline
  laptop or single-node host, Docker Compose fails container startup with a
  duplicate host port collision.
- **Bundling a Docker Socket Proxy Sidecar Into Phase 3 Port Hardening:**
  Deferred to a dedicated sandbox sprint so every Docker Engine API endpoint
  invoked by OpenClaw container sandboxing can be audited against live workload
  traces before restricting /var/run/docker.sock permissions.

## ADR 9: Asymmetric Dual-Spark RoCEv2 vLLM Pool, Media APU Host, and RADV Vulkan

- **Decision:** Assign containerized multi-node tensor-parallel vLLM over
  point-to-point 200GbE ConnectX-7 RoCEv2 across Linux NVIDIA GB10 compute
  nodes (binding the rank-0 OpenAI API strictly to Tailscale MESH_BIND_IP and
  running rank-1+ workers with --headless) to serve both medium-model (8,192
  max_tokens, thinking disabled) and complex-model (32,768 max_tokens, thinking
  enabled) concurrently from resident FP8 DeepSeek-V4-Flash-0731 weights via
  PagedAttention; dedicate the 128 GB Strix Halo APU node to hot ComfyUI
  (--normalvram --cache-lru 3), Stable Audio, and Kokoro TTS while retiring the
  checkpoint-named scout-model tier; and enforce Linux Vulkan prerequisites
  (libvulkan1, mesa-vulkan-drivers, render/video groups, and sg render
  activation) in ollama/install.sh and ollama/Makefile alongside
  OLLAMA_VULKAN=1, OLLAMA_IGPU_ENABLE=1, and ROCR_VISIBLE_DEVICES=none.

### Evaluated Options and Why Rejected or Superseded

- **Homogeneous Bare-Metal Ollama Pool Across Spark1 and Spark2:** Rejected
  because Ollama wraps single-host llama.cpp without cross-node RoCEv2 RDMA
  tensor parallelism (preventing two 128 GB nodes from pooling into one 256 GB
  model space) and pre-allocates static per-slot KV buffers rather than
  batching concurrent multi-agent sequences dynamically via PagedAttention.
- **Keeping 109B Scout Permanently Hot Alongside Video Diffusion on Compute:**
  Superseded because 65 GiB of Q4 weights plus 10-15 GiB of KV cache inside a
  static 96 GiB BIOS UMA aperture leaves insufficient GPU memory for 28-48 GiB
  3D video diffusion workflows, while Dual-Spark already keeps an FP8 MoE coder
  hot for concurrent text and coding requests.
- **Retaining scout-model as a Cold-Swap Conceptual Tier:** Superseded in Part
  7 Step 3 because naming a routing tier after a specific model checkpoint
  violates conceptual abstraction across the four pure complexity tiers
  (simple-model, medium-model, complex-model, frontier-model), zero workspace
  personas referenced scout-model, and sharing resident 155.44 GB FP8
  DeepSeek-V4-Flash weights on Dual-Spark across differentiated medium-model
  and complex-model request parameters outperforms Q4 109B Scout while keeping
  compute's 96 GiB UMA dedicated to hot media workloads.
- **Disabling ROCm via HIP_VISIBLE_DEVICES=-1 on Linux AMD APUs:** Rejected
  because HIP_VISIBLE_DEVICES=-1 blinds Ollama's hardware enumeration scanner
  and forces 100% CPU fallback, whereas ROCR_VISIBLE_DEVICES=none paired with
  Mesa RADV Vulkan drivers exposes the full unified memory frame buffer.

## ADR 10: Registered-Tool Intersection, Hook Access, and Offline Cost Maps

- **Decision:** Translate workspace YAML tool aliases and intersect declared
  tools in patch_routing.py against registered OpenClaw core and enabled-plugin
  tools (using profile full with explicit allow lists when >=1 callable tool
  remains, and downgrading zero-match personas to profile minimal), set
  plugins.entries.metaclaw-routing.hooks.allowConversationAccess to true and
  configure gateway.trustedProxies (127.0.0.1, 172.16.0.0/12, 100.64.0.0/10)
  while removing stale OPENCLAW_CONFIG_FILE overrides, log empty prompt
  envelopes explicitly in lexical_predictive.js, wire cached skill-vector
  matching onto before_prompt_build in semantic_predictive.js, and compile a
  filtered < 500 KB model_cost_map.json in state/agent/services/proxies/litellm
  paired with LITELLM_LOCAL_MODEL_COST_MAP=True for LiteLLM v1.82.3.

### Evaluated Options and Why Rejected or Superseded

- **Unfiltered YAML Allowlists or Omitting Empty Allow Under Coding Profile:**
  Rejected because OpenClaw 2026.6.8 aborts turns when an explicit tools.allow
  list resolves to zero registered tools (such as personas declaring only
  future domain stubs like modify_calendar), profile coding strips web_search
  and web_fetch before applying allow, and omitting an empty allow key under
  coding fails open by granting unrestricted shell and filesystem tools.
- **Relying on Default OpenClaw 2026.6.8 Global Hook Permissions or Upstream
  LiteLLM Cost-Map Downloads:** Rejected because OpenClaw 2026.6.8 strips
  conversation content from non-bundled global before_model_resolve plugins
  unless hooks.allowConversationAccess is true (bypassing the Radeon 780M
  Judge), while LiteLLM v1.82.3 precedes v1.117.0 file-URL cost-map support and
  serves a 6.81 MB upstream pricing catalog (or 1.33 MB raw package backup)
  that trips OpenClaw boot pricing payload limits unless filtered below 500 KB
  in litellm.model_cost.
- **Dynamic LLM-Synthesized Task DAGs on Every Multi-Agent Turn:** Superseded
  for standard team workflows because teaching an orchestrator LLM to emit
  ad-hoc dependency graph schemas on every request inflates multi-hop latency
  and token spend while diluting domain reasoning; fixed role-handoff chains in
  team prompts paired with bounded ReAct retry budgets and asynchronous
  cron/heartbeat PM and auditor agents proved lower-latency and more reliable.
- **Zero-Shot 60-Category LMArena Triplet Classification by One Root Agent:**
  Superseded because packing 60+ fine-grained category definitions into one
  zero-shot classifier induces severe prompt bloat, category confusion, and
  cold-VRAM eviction stalls; hierarchical domain orchestrators and two-stage
  Semantic-Predictive hooks bound the classification space.

## ADR 11: ClawDisk AutoFS Failover, exFAT-FUSE NFS Export, and Native OpenSSH

- **Decision:** Manage cross-node filesystem sharing in ClawDisk via stateless
  AutoFS replicated-server maps derived from profile.json IPs, force userspace
  exfat-fuse mounts with UID 1000 ownership on cross-platform exFAT external
  SSDs prior to NFSv4 export, invoke host OpenSSH ssh and scp binaries via
  subprocess for cluster orchestration, and generate MANIFEST.files dynamically
  inside state/agent/ from git ls-files alongside Mode B AST-verified patching.

### Evaluated Options and Why Rejected or Superseded

- **Mutable current_host Symlinks and Local AutoFS Network Triggers:**
  Superseded because static symlinks broke whenever portable SSDs moved across
  USB hosts, and generating AutoFS network triggers for locally attached block
  devices caused self-referential mount deadlocks.
- **In-Kernel Linux exfat Driver for NFS Cluster Sharing:** Rejected because
  the Linux kernel exfat filesystem omits NFS export_operations structures and
  is rejected by nfs-kernel-server; userspace exfat-fuse exports cleanly without
  forcing ext4 reformatting on macOS-compatible portable drives.
- **Pure-Python SSH Libraries (paramiko/fabric) and Legacy newcode.py Blocks:**
  Superseded because paramiko and fabric reject Tailscale SSH machine-identity
  none authentication responses as errors, while full-file newcode.py rewrites
  and tracked MANIFEST.files lists caused attention-drift risk and merge churn.

## ADR 12: Containerization Trade-Offs, Semantic-Router Env Quirk, and Quota Defense

- **Decision:** Run stateful control/archive services in pinned Docker
  containers with explicit healthchecks while keeping latency-sensitive local
  Ollama runners and host Tailscale lifelines bare-metal; mirror
  GEMINI_API_KEY=${GEMINI_API_KEY_EMBEDDING} in LiteLLM proxy environments; and
  aggressively gate frontier cloud calls behind local Judge and Dual-Spark
  vLLM tiers.

### Evaluated Options and Why Rejected or Superseded

- **Containerizing Every Runner and Lifeline Daemon:** Rejected due to six
  documented Docker penalties: (1) macOS/Windows utility-VM filesystem I/O
  latency on large model reads, (2) fragile GPU/USB/serial pass-through for
  APU Vulkan drivers, (3) Docker bridge NAT latency and multicast friction,
  (4) stateful volume persistence indirection, (5) root daemon and socket
  privilege escalation vectors, and (6) debugging/profiling friction inside
  restricted containers.
- **Relying Only on GEMINI_API_KEY_EMBEDDING for LiteLLM Auto Router:**
  Rejected because aurelio-labs semantic-router (encoders/litellm.py) reads
  GEMINI_API_KEY directly regardless of per-model LiteLLM config keys, causing
  startup crashes unless GEMINI_API_KEY mirrors GEMINI_API_KEY_EMBEDDING.
- **Unthrottled Frontier Cloud Subscriptions as Primary Agent Compute:**
  Rejected following the May 17, 2026 Google Gemini rolling 5-hour and weekly
  compute-unit quota change (Plus 2x, Pro 4x, Ultra 5-20x standard), where a
  single Gemini 3.1 Pro + Deep Research + Extended Thinking prompt consumed 84%
  of the 5-hour window and one follow-up turn hit 99%. Local tiered inference
  insulates autonomous agent loops from rolling web/API quota exhaustion.

## ADR 13: /32 NFS Isolation, Fail-Closed Kasa Telemetry, and State-Routed Docs

- **Decision:** Scope ClawDisk NFS exports strictly to explicit shared
  subdirectories and /mnt/cluster/ext/ mounts for /32 peer IPs from
  profile.json with hard,noatime,timeo=150,retrans=3 AutoFS mounts and zero
  recursive chmod 0777 or chown -R; fail closed to False in
  KasaTelemetry.isControlPlane() when profile.json is absent; and route
  DocCompiler.compileCatalog outputs and ServiceCatalog.backupFile .versions/
  archives into METACLAW_PARENT/state/agent/.

### Evaluated Options and Why Rejected or Superseded

- **Exporting /home/metaclaw to Broad 100.64.0.0/10 Subnets With Soft Mounts:**
  Superseded because exporting the full home directory exposed ~/.ssh and
  ~/.config/mxy/agent/secrets/ to every host on the CGNAT range, recursive
  chmod 0777 destroyed filesystem permissions, and soft NFS mounts risked
  silent data corruption under transient network stalls.
- **Fail-Open Control-Plane Detection and In-Repo Generated Catalog Docs:**
  Superseded because returning True when profile.json was missing caused
  compute nodes to double-poll Kasa power strips and duplicate Grafana series,
  while writing PLANES/TIERS/SERVICES.md and .versions/ into the Git worktree
  created perpetual dirty-tree drift.

## ADR 14: Sparse Local Overlay Sync and Transactional Farm Environment Bootstrap

- **Decision:** Support optional private overlay repository synchronization
  under label local in ClusterRepoPlan, ClusterSyncer, and pull_sync.py using
  Git cone sparse-checkout (defaulting to config and agent directories) when
  cloning onto headless Linux farm nodes, while keeping local optional in SHA
  parity checks unless present on a node. Isolate host-level shell and Python
  venv migration into mxy.agent.core.FarmEnvBootstrapper and
  agent/bin/bootstrap_farm_env.py with --dry-run (default) and --apply modes
  that verify or install uv, preserve a one-time ~/.bashrc.pre-mxy backup,
  atomically rewrite ~/.bashrc via a sibling temp file to export METAXY_ROOT
  and source config/init.sh, and invoke remote make install-env and check-env.

### Evaluated Options and Why Rejected or Superseded

- **Full Unfiltered Clone of Private Local Overlay onto Headless Compute
  Nodes:** Rejected because the private overlay repository holds laptop-side
  configurations and personal artifacts unneeded by headless compute nodes;
  cone sparse-checkout restricted to config and agent enforces least-privilege
  materialization while keeping Git fast-forward parity intact.
- **Embedding uv Installation and ~/.bashrc Rewrites Inside pull_sync.py or
  make apply:** Rejected because coupling routine code pulls or container
  reconciliation with shell-profile edits and network installer scripts slows
  down the edit-test loop and expands blast radius. Keeping environment
  bootstrapping in a dedicated transactional CLI keeps day-to-day deployments
  unchanged.
- **In-Place sed -i Editing of ~/.bashrc Without a Backup:** Rejected because
  GNU and BSD sed -i syntax diverge across Linux and macOS and mid-write SSH
  interruptions risk corrupting shell startup files; preserving a one-time
  ~/.bashrc.pre-mxy backup and writing via awk into a sibling temp file
  followed by atomic mv is POSIX-portable and idempotent.
