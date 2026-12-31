# agent Project Directives

Agents modifying agent MUST enforce these project-specific invariants:

- **Uniform Multi-Host Geometry:** Anchor paths strictly via
  mxy.agent.core.HostPaths without relying on process working directory. All
  laptop, control, and headless compute hosts place metaxy at
  METACLAW_PARENT/workspace/src/projects and agent at
  METACLAW_PARENT/workspace/src/projects/agent.
- **Three-Tier Secret and Runtime State Isolation:** Store raw credentials and
  generated passwords strictly as mode 0600 per-scope JSON files under
  ~/.config/mxy/agent/secrets/ via mxy.agent.core.SecretStore, with explicit
  age-encrypted disaster-recovery archives at METACLAW_CONFIG/secrets.age via
  magent secrets. Keep private hardware overlays in METACLAW_CONFIG, route all
  rendered dotenv files, .env.cluster, profile.json, router.json,
  model_cost_map.json, utterances-agents.yaml, compiled catalog docs, .versions
  backups, service stamps, bare-metal PID/log files, and mutable OpenClaw
  config/ directories into METACLAW_PARENT/state/agent/, mount AGENT_STATE_DIR
  read-only into telemetry containers, and forbid agents from mutating gateway
  configuration directly at runtime.
- **Plane-Scoped Bindings, Container Hygiene, and Immutable Templates:** Bind
  internal-bridge and local-operator ports to 127.0.0.1 (with Redis requirepass
  enforced) and cross-node mesh endpoints to NodeOrchestrator-resolved
  MESH_BIND_IP. Name managed Docker containers PROVIDER-SERVICE (such as
  telegraf-collector or searxng-searcher), define explicit healthcheck
  directives in every docker-compose.yml, pin explicit release tags in
  .env.template files with inline educational commentary (what the setting
  does, why the minimal default was chosen, and how to scale), verify that
  OPENCLAW_VERSION matches an existing ghcr.io container image tag rather than
  only a GitHub release page, and localize bare-metal binaries inside their
  provider tree (such as services/runners/ollama/bin/ollama).
- **Asymmetric Multi-Node Runners, Pure Complexity Tiers, and APU Vulkan:**
  Keep the low-latency Judge (judge-model) and simple-model hot on control via
  bare-metal Ollama, assign containerized multi-node RoCEv2 vLLM across Linux
  NVIDIA GB10 compute nodes for concurrent PagedAttention serving of
  medium-model (fast non-thinking budget) and complex-model (extended token and
  reasoning budget) across four pure complexity tiers (simple, medium, complex,
  frontier), and dedicate APU media hosts to hot ComfyUI, Stable Audio, and
  Kokoro TTS without auto-staging retired checkpoint-named tiers. On Linux AMD
  APUs, preserve OLLAMA_VULKAN=1, OLLAMA_IGPU_ENABLE=1,
  ROCR_VISIBLE_DEVICES=none, libvulkan1, mesa-vulkan-drivers, and render/video
  group membership; never set HIP_VISIBLE_DEVICES=-1.
- **Registered-Tool Intersection, Hook Access, and Offline Cost Maps:**
  Reference workspace agents strictly by canonical TEAM_MEMBER IDs (such as
  software_dev or finance_lead). In GatewayConfigPatcher and patch_routing.py,
  enable plugins.entries.metaclaw-routing.hooks.allowConversationAccess and
  gateway.trustedProxies, map workspace tool aliases, and intersect declared
  YAML tools against registered OpenClaw core and enabled-plugin tools,
  downgrading zero-match personas to minimal profile rather than failing open
  to coding tools. In LiteLLM v1.82.3, keep LITELLM_LOCAL_MODEL_COST_MAP=True
  paired with a < 500 KB filtered model_cost_map.json in state/agent/.
- **Hardened Storage, Fail-Closed Telemetry, and Option 1B Parity:** Never
  export /home/metaclaw over NFS or run recursive chmod 0777 or chown -R in
  ClawDiskManager; export only explicit shared subdirectories and external
  mounts to /32 peer IPs from profile.json with hard,noatime,timeo=150,retrans=3
  AutoFS options. Fail closed to False in KasaTelemetry.isControlPlane() when
  profile.json is absent. Query hardware capabilities via
  mxy.agent.hardware.HardwareRegistry and service health via
  mxy.agent.services.ServiceProbe rather than hardcoding hostnames or provider
  CLIs. Partition classes across mxy.agent.core, mxy.agent.hardware,
  mxy.agent.taxonomy, and mxy.agent.services with 1:1 Python unit tests under
  agent/tests/python/mxy/agent/ and Node tests under agent/tests/javascript/.
- **Split Makefile Inheritance, Accept-New OpenSSH, and Gitignore Hygiene:**
  Top-level agent/Makefile includes ../.Makefile.inherit while all service
  Makefiles include services/.Makefile.service without legacy -include .env
  lines. Invoke host OpenSSH ssh and scp binaries via subprocess with
  StrictHostKeyChecking=accept-new (never paramiko, fabric, or
  StrictHostKeyChecking=no), enforce cross-node SHA parity via
  mxy.agent.core.ClusterSyncer, bind local BorgWebServer UIs to port 7713, and
  keep real directories services/ci/ and services/iam/ tracked in
  services/.gitignore.
