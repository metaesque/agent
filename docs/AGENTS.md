# agent Project Directives

Agents modifying agent MUST enforce these project-specific invariants:

- **Uniform Multi-Host Geometry:** Anchor paths strictly via
  mxy.agent.core.HostPaths without relying on process working directory. All
  laptop, control, and compute hosts place metaxy at
  METACLAW_PARENT/workspace/src/projects and agent at
  METACLAW_PARENT/workspace/src/projects/agent.
- **Three-Tier Secret and Runtime State Isolation:** Store raw credentials and
  generated tokens strictly as mode 0600 per-scope JSON files under
  ~/.config/mxy/agent/secrets/ via mxy.agent.core.SecretStore, with explicit
  age-encrypted disaster-recovery archives written to
  METACLAW_CONFIG/secrets.age via magent secrets. Keep private hardware
  overlays in METACLAW_CONFIG or gitignored agent/data/local, and route all
  rendered dotenv files, .env.cluster, profile.json, router.json,
  utterances-agents.yaml, service stamps, bare-metal PID/log files, and mutable
  OpenClaw config/ directories into METACLAW_PARENT/state/agent/.
- **Plane-Scoped Bindings and Multi-Node Tool Routing:** Bind internal-bridge
  and local-operator host ports to 127.0.0.1 (with Redis requirepass enforced)
  and cross-node mesh endpoints to NodeOrchestrator-resolved MESH_BIND_IP.
  Declare model_info supports_function_calling true on tool-capable ollama_chat
  tiers, intersect ToolCallInterceptor candidates against declared request
  tools, and distribute compute load across COMPUTE_RUNNER_URLS.
- **Option 1B Subpackages and 1:1 Seatbelt Tests:** Partition library classes
  across mxy.agent.core, mxy.agent.hardware, mxy.agent.taxonomy, and
  mxy.agent.services using PascalCase classes, camelCase methods with TitleCase
  acronyms, relative imports for same-subpackage siblings, and
  enclosing-subpackage imports across subpackages and mxy.core. Maintain 1:1
  TestClass suites under agent/tests/python/mxy/agent/ using injected
  subprocess and TemporaryDirectory seams.
- **Split Makefile Inheritance and Port Assignment:** Top-level agent/Makefile
  includes ../.Makefile.inherit for workspace targets while all 41 service
  Makefiles under agent/services/ include services/.Makefile.service. Expose
  self-contained verb targets and %-pattern rules without variable wrappers,
  bind local BorgWebServer endpoints to loopback port 7713, and route CLI
  subcommands through magent.
- **Cluster SHA Parity and Gitignore Hygiene:** Route distributed Git pulls and
  status checks through mxy.agent.core.ClusterSyncer with fail-closed HEAD SHA
  parity checks. Update agent/.gitignore and agent/services/.gitignore
  alongside new runtime artifacts, keeping real provider directories
  services/ci/ and services/iam/ tracked.
