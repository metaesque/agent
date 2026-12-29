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
