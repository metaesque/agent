# Meta(Agent) Architecture and Design

Meta(Agent) is the public Apache-2.0 cluster and service orchestration
project inside the Metaxy workspace (directory PROJECTS_ROOT/agent, remote
metaesque/agent, Python package mxy.agent, CLI wrapper magent, reserved local
BorgWebServer port 7713).

## 1. Taxonomy and Uniform Multi-Host Geometry

- **Meta(Claw) Host Umbrella Versus Meta(Agent) Framework:** Meta(Claw)
  denotes the private four-part host umbrella rooted at METACLAW_PARENT
  containing workspace/ (agent personas and workspace repositories),
  external/ (high-capacity model and database volumes), local/ or config/
  (private non-secret hardware and dashboard overlays), state/ (untracked
  high-churn runtime state), and a relative repo symlink pointing to
  workspace/src/projects/agent. Meta(Agent) denotes this public framework
  repository residing at PROJECTS_ROOT/agent.
- **Uniform Depth Across Laptop, Control, and Compute Nodes:** Every host in
  the mesh (operator laptop, control node, and headless compute nodes) uses
  the identical path METACLAW_PARENT/workspace/src/projects for metaxy and
  METACLAW_PARENT/workspace/src/projects/agent for Meta(Agent). Only control
  plane hosts clone private agent persona repositories at METACLAW_PARENT/
  workspace; compute-only nodes create the intermediate directory skeleton
  without cloning private persona files.

## 2. Three-Tier Configuration, Secret, and State Split

1. **Static Non-Secret Private Overlays:** Per-node hardware JSON records,
   custom utterance sets, and private Grafana dashboards live in
   METACLAW_CONFIG (resolving METACLAW_PARENT/local, agent/data/local, or
   METACLAW_PARENT/config via HostPaths.resolveConfigDir while guarding
   against collisions with PROJECTS_ROOT/config).
2. **Isolated Mode 0600 SecretStore:** Raw API keys, proxy master tokens, and
   generated service passwords live outside workspace mounts in mode 0700
   ~/.config/mxy/agent/secrets/ as mode 0600 per-scope JSON files managed by
   mxy.agent.core.SecretStore.
3. **Ephemeral Runtime State:** Rendered dotenv files, cluster DNS maps,
   compiled router JSON artifacts, container health stamps, and gateway
   session outputs are gitignored runtime state targeted for evacuation into
   METACLAW_PARENT/state/ so running containers mutate zero files inside
   PROJECTS_ROOT/agent.

## 3. Option 1B Python Package Layout

All production classes live under lib/python/mxy/agent/ with 1:1 Seatbelt
unit test parity under tests/python/mxy/agent/:

- **mxy.agent.core:** HostPaths (zero-CWD path resolution across nested and
  legacy layouts), SecretStore (atomic 0600 secret persistence and legacy
  .env.json migration), EnvInstantiator (dotenv template rendering and
  drifted-path self-healing), NodeOrchestrator (provider symlink creation,
  GPU/Vulkan env seeding, and .env.cluster DNS generation), and ClusterSyncer
  (tracked-only fast-forward Git sync, config rsync, 80-column TextTable
  reporting, and fail-closed cross-node HEAD SHA parity verification).
- **mxy.agent.hardware:** Device (base asset model for nodes, SSDs, switches,
  and smart power strips), ComputeNode (injectable Darwin and Linux CPU, UMA
  GPU, lsblk UUID, and USB speed probes), and HardwareRegistry (zero-CWD
  hardware JSON loading, atomic persistence, and hostname matching).
- **mxy.agent.taxonomy:** ServiceCatalog (modular .tiers.json, .planes.json,
  .service.json, and .provider.json assembly, validation, and .versions
  backups), ClusterPlanner (singleton plane eviction and tier/OS/priority
  provider matrix resolution), and DocCompiler (PLANES.md, TIERS.md,
  SERVICES.md, and dark-mode HTML guide compilation).
- **mxy.agent.services:** ServiceProbe (provider-agnostic Docker inspect/logs
  and bare-metal PID/logfile telemetry probes).

## 4. Service Tree, Feature Modules, and Build Inheritance

- **Split Makefile Inheritance:** Top-level agent/Makefile includes
  ../.Makefile.inherit for standard workspace targets (help, test, index,
  bundle, scan, build, clean) while delegating cluster lifecycle targets to
  zero-CWD Python CLIs in agent/bin/. All 41 service category and provider
  Makefiles under agent/services/ include services/.Makefile.service.
- **Tracked Versus Gitignored Classification:** Tracked artifacts include
  project.json, LICENSE, README.md, Makefile, .env.template, .tiers.json,
  .planes.json, lib/python/, tests/python/, bin/, docs/, features/, and
  provider templates/Makefiles/compose definitions under services/.
  Gitignored artifacts include .env, .env.*, .env.cluster, .env.json,
  profile.json, router.json, data/local/, agent_bundle*.txt, bin/.venv/,
  .logs/, .versions/, tmp/, *.bak, *.tmp, *.pid, .metal, .state_*, .start,
  .updated, .up_stamp, services/gateways/openclaw/config/,
  services/runners/ollama/bin/, and the 27 runtime singular-to-plural
  symlinks listed in services/.gitignore (keeping real provider directories
  services/ci/ and services/iam/ tracked).
