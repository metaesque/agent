# Meta(Agent) Implementation and Operations Guide

This guide consolidates runtime mechanics, cluster lifecycle procedures,
routing verification workflows, and hardware troubleshooting across Meta(Agent)
and its managed service providers.

## 1. OpenClaw Agent Runtimes, Sessions, and Delegation

### Runtime Sub-Agents Versus Persistent Multi-Agent Personas

OpenClaw distinguishes ephemeral background workers from persistent domain
personas:

- **Runtime Sub-Agents (sessions_spawn and sessions_yield):** Spawned
  asynchronously inside the parent workspace with isolated (default) or fork
  transcript modes and configurable maxSpawnDepth (set to 2 for orchestrator
  fan-out). Runtime sub-agents load only AGENTS.md and TOOLS.md (omitting
  SOUL.md to conserve tokens) and report results upward via unidirectional
  announce events while the parent yields rather than polling.
- **Persistent Team Personas (sessions_send and sessions_list):** Defined as
  independent entries in openclaw.json agents.list with dedicated workspace
  directories under ~/.openclaw/workspace/agents/TEAM/NAME. Each persona loads
  its full bootstrap payload (AGENTS.md, SOUL.md, IDENTITY.md, USER.md,
  SECURITY.md, and private-session MEMORY.md) and supports bidirectional
  inter-agent dialogue.

### Providers, Runtimes, Context Assembly, and External Harnesses

- **Provider Versus Runtime Selection:** Model providers (openai, litellm)
  govern authentication and endpoint discovery, whereas agent runtimes
  (openclaw, codex, acp) execute the turn loop. Because openai/* models default
  to the Codex app-server thread owner unless overridden, set agentRuntime id
  to openclaw when OpenClaw must own dynamic tool wiring directly.
- **Bootstrap Context and Compaction:** OpenClaw injects bootstrap files on turn
  1 using continuation-skip on follow-up turns (default ceilings: 20,000 chars
  per file via bootstrapMaxChars and 60,000 total via bootstrapTotalMaxChars),
  appends a compact available-skills manifest (read on demand via the read
  tool), and exposes /context map and /context detail for token inspection.
- **Goals, Steering, Swarm, and ACP:** Operators manage stateful token-budgeted
  objectives via /goal start, guide active runs via /steer (across steer,
  followup, collect, or interrupt queue modes), trigger CLI turns via openclaw
  agent --message, run schema-typed leaf collectors via experimental Code Mode
  swarm APIs, or bind host-level external coding harnesses (Claude Code, Gemini
  CLI, Cursor) through the acpx Agent Client Protocol plugin with explicit
  non-interactive permissionMode policies (blocked inside sandboxed sessions).

## 2. Cluster Provisioning, Expansion, and Lifecycle Runbooks

### Bare-Metal Headless Node Bootstrap

1. Install Ubuntu 24.04 LTS Server (with OpenSSH server enabled, upgrading to
   linux-generic-hwe-24.04 on bleeding-edge AMD RDNA 3.5 silicon).
2. Install bare-metal Tailscale and authenticate with Tailscale SSH enabled so
   container resets cannot sever remote management access.
3. Install Docker Engine via make -C agent install-docker (refreshing user
   group permissions) and configure passwordless sudo via make -C agent
   sudo-nopasswd when unattended remote orchestration is required.

### Farm Environment Bootstrap and Local Overlay Sync

Two complementary cluster CLIs manage host Python environments and private
overlay repositories over native accept-new OpenSSH:

- **Entrypoint Mapping:** Git synchronization is exposed at all three layers
  (make -C agent pull, magent pull, and python3 agent/bin/pull_sync.py). Farm
  environment bootstrapping is currently invoked directly via python3
  agent/bin/bootstrap_farm_env.py (no Make target or magent subcommand yet).
- **When to Run bootstrap_farm_env.py:** Run once when migrating legacy
  ~/repo and bin/.venv farm nodes onto PROJECTS_ROOT/.venv and config/init.sh,
  when onboarding a new or rebuilt Linux node, or after adding a new sibling
  project or m* CLI wrapper. It is a host-provisioning tool and is NOT part of
  the day-to-day Meta(Agent) edit-and-test loop (pushcfg-control -> make pull
  -> make apply).
- **Transactional Bootstrap Procedure:** Audit all nodes first in safe
  dry-run mode, then apply:
  1. Run python3 agent/bin/bootstrap_farm_env.py --dry-run -v on control (or
     pass --profile PATH on a Tier 0 laptop pointing to a copy of the Tier 2
     farm profile.json, plus optional --nodes host1,host2 or --metaxy-root).
  2. Run python3 agent/bin/bootstrap_farm_env.py --apply -v to verify or
     install uv, save a one-time ~/.bashrc.pre-mxy backup, atomically replace
     legacy source bin/.venv/bin/activate lines in ~/.bashrc with a managed
     METAXY_ROOT export plus $METAXY_ROOT/config/init.sh sourcing block, and
     execute make -C "$METAXY_ROOT" install-env && make -C "$METAXY_ROOT"
     check-env remotely.
- **Private Local Overlay Sparse-Checkout Sync:** Initialize the optional
  private local overlay repository at METAXY_ROOT/local (falling back to
  $HOME/workspace/src/projects/local or $HOME/local) across headless farm
  nodes with cone sparse-checkout limited to config and agent directories via
  python3 agent/bin/pull_sync.py --local-url REPO_URL --sparse-dirs
  config,agent. Once cloned, routine make -C agent pull runs fast-forward the
  overlay and enforce cross-node HEAD SHA parity automatically (pass
  --skip-local to omit overlay checks).

### Headless Development and Stable-Tag Recovery

- **Terminal SSH and Emacs TRAMP:** Perform cluster edits directly on nodes
  over Tailscale SSH via terminal editors or remotely from a laptop using Emacs
  TRAMP (C-x C-f /ssh:operator@100.x.y.z:/path/to/file) without duplicating
  local .emacs.d configurations across hosts.
- **Git Stable-Tag Rollback:** Inspect a known-good release via git fetch
  --tags and git checkout TAG, branch cleanly via git checkout -b fix-branch
  TAG, or rewind a broken branch deliberately via git reset --hard TAG.

### Hardware Expansion Workflow (Pullcfg -> Profile -> Topology -> Pull -> Apply)

1. **Pull Discovered Hardware State:** Run make -C agent pullcfg on the laptop
   to sync discovered remote hardware JSON updates into METACLAW_CONFIG.
2. **Profile or Re-Route Topology:** Profile newly added nodes via
   bin/sysprofile.py or update multi-node runner delegation and routing
   strategy non-interactively on control via magent topology --runners
   compute,spark1,spark2 --routing-strategy lexical_predictive followed by
   make -C agent sync-cluster.
3. **Push Config and Enforce Git Parity:** Push unpushed local config overlays
   with make -C agent pushcfg-control when edited on the laptop, then execute
   make -C agent pull on control to fast-forward all cluster repositories
   (including any initialized private local overlay repo) and verify
   cross-node SHA parity.
4. **Reconcile Services and Storage Mesh:** Run make -C agent cluster-apply (or
   make -C agent wizard-cluster on initial turn-up) to update symlinks, render
   state/agent dotenvs, mount ClawDisk AutoFS/NFS shares, and reconcile
   containers and bare-metal daemons.

### State Resets, Secret Backups, and Controlled Upgrades

- **Halt Versus Soft and Hard Resets:** make -C agent cluster-halt stops
  inference and execution workloads while keeping Tailscale and observability
  online; make -C agent factory-reset-soft archives OpenClaw transcripts to
  EXTERNAL_DRIVE_PATH and scrubs ephemeral state/agent dotenvs while preserving
  0600 SecretStore files and databases; make -C agent factory-reset-hard wipes
  volumes, state, and bin/.venv.
- **SecretStore Disaster Recovery:** Encrypt all mode 0600 secret scopes to
  METACLAW_CONFIG/secrets.age via magent secrets backup and restore on rebuilt
  hosts via magent secrets restore.
- **Pinned Image Upgrades and Common Docker Pitfalls:** Upgrade pinned
  LITELLM_VERSION or OPENCLAW_VERSION tags only for security CVEs, required new
  model schemas, or verified bug fixes. Audit upstream OpenClaw breaking
  changes beforehand via bin/openclaw_releases.py -b, recreate LiteLLM gently
  with docker compose up -d --force-recreate rather than destructive bridge
  teardowns, always include the /v1 suffix on OpenAI-compatible base URLs, and
  ensure bind-mounted config files exist on disk before container creation so
  Docker never initializes empty directories in their place.

## 3. Routing Verification, GPU Diagnostics, and Service Checks

### Prompt Complexity Methodologies and Router Compilation

Meta(Agent) evaluates five complementary routing mechanisms: pre-cognitive
deterministic rules (PII sovereignty, context-window ceilings, budget guards),
sub-millisecond lexical heuristics, embedding cosine-similarity matching,
local LLM-as-a-Judge complexity scoring, and reactive fallback chains:

1. **Compile Utterances and Router Index:** Run make -C agent/services/gateway
   patch to extract workspace skill_signature entries into
   state/agent/services/proxies/litellm/utterances-agents.yaml, then compile
   router.json via services/proxies/litellm/advanced/generate_router.py -k
   agents.
2. **Audit Vector Separation and Thresholds:** Render t-SNE cluster plots to
   disk via advanced/plot_clusters.py and verify >0.70 domain confidence via
   advanced/test_thresholds.py.
3. **Verify End-to-End Routing and Zero Cloud Leak:** Run bin/litellm_test.py
   --tool-test across tiers, exercise persona test blocks via
   bin/openclaw_test.py -t simple -a openclaw/software_pm (with METACLAW_ADMIN
   enabled when testing /v1/chat/completions), and audit API spend via make -C
   agent spend-1.

### GPU Acceleration and Telemetry Troubleshooting

- **AMD APU Vulkan Fallback (library=cpu in ollama.log):** Confirm Linux HWE
  kernel drivers expose /dev/dri/renderD128, verify libvulkan1 and
  mesa-vulkan-drivers are installed, ensure the service user belongs to render
  and video groups (auto-healed by services/runners/ollama/install.sh and
  activated via sg render in ollama/Makefile), and keep OLLAMA_VULKAN=1,
  OLLAMA_IGPU_ENABLE=1, and ROCR_VISIBLE_DEVICES=none set without ever setting
  HIP_VISIBLE_DEVICES=-1.
- **Dual-Spark RoCEv2 Tensor-Parallel vLLM:** Verify sub-millisecond ping over
  the 10.99.0.x ConnectX-7 QSFP56 DAC interface, confirm /dev/infiniband/uverbs*
  character devices exist on both nodes, and run make -C
  agent/services/runners/vllm models or wait-api to check rank-0 health on
  MESH_BIND_IP:8000 and rank-1 headless peer rendezvous.
- **Docker DNS Aliases and Kasa/Grafana Telemetry:** Inspect container network
  aliases directly via docker inspect CONTAINER --format
  '{{json .NetworkSettings.Networks}}' (docker network inspect omits aliases),
  collapse duplicate multi-node metrics in Grafana using max by (device),
  assign static DHCP reservations for unicast Kasa HS300 polling, and inspect
  live service health programmatically via mxy.agent.services.ServiceProbe.

### Managed Service Endpoints, Runbooks, and New-Service Checklist

- **Three-Stage External Interaction Pipeline:** bin/demos/competitor_research.py
  separates three distinct Execution Plane roles: (1) Searcher (searxng on
  127.0.0.1:9003, /search?q=...&format=json) discovers where information lives
  without paid tracking APIs; (2) Fetcher (crawl4ai on 127.0.0.1:11235,
  /health, requiring CRAWL4AI_API_TOKEN) reads pages and strips HTML/nav noise
  into clean Markdown; and (3) Browser (browseruse on 127.0.0.1:8080, POST
  /tasks) acts inside real Chromium to click interactive controls such as
  Annual/Monthly pricing toggles, observable live at
  http://TAILSCALE_IP:8080/vnc.html.
- **Telemetry and Gateway CLI Runbooks:**
  - **Tailscale Serve/Funnel:** Inspect mesh IPs with tailscale status and
    publish HTTPS Secure Contexts via tailscale serve --bg 18789.
  - **VictoriaLogs LogsQL:** Query raw logs via curl -s
    http://localhost:9428/select/logsql/query?query=_stream_id:* or browse
    http://TAILSCALE_IP:9428/select/vmui.
  - **VictoriaMetrics MetricsQL:** Query metrics via curl -s
    http://localhost:8428/api/v1/query?query=system_uptime or configure Grafana
    (http://TAILSCALE_IP:3000) with Prometheus datasource
    http://active-tsdb:8428.
  - **Telegraf Dry-Run and Direct Script Test:** Validate collector parsing
    without writing live metrics via docker exec telegraf-collector telegraf
    --config /etc/telegraf/telegraf.conf --test, or inspect raw Influx lines
    via docker exec telegraf-collector /opt/venv/bin/python
    /metaclaw/features/kasa/bin/power_kasa.py.
  - **Core Service Shells:** Attach to OpenClaw TUI via docker exec -it
    openclaw-gateway openclaw tui, PostgreSQL via docker exec -it
    postgres-memory psql -U postgres -d openclaw_db, Redis via docker exec -it
    redis-cache redis-cli, and bare-metal Ollama via
    services/runners/ollama/bin/ollama run MODEL.
- **Adding a New Service Category:**
  1. Create services/PLURAL_UID/.service.json defining uid, uids, name, names,
     category, and purpose, plus provider folders with .provider.json,
     .env.template, docker-compose.yml (including healthcheck), and a Makefile
     including services/.Makefile.service.
  2. Register the service in .planes.json and root agent/Makefile boot order
     without adding legacy -include .env lines.
  3. Run bin/compile_md.py --setup to compile updated PLANES, TIERS, SERVICES,
     and provider index documentation into METACLAW_PARENT/state/agent/.
