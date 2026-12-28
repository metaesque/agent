# agent Project Directives

Agents modifying agent MUST enforce these project-specific invariants:

- **Uniform Multi-Host Geometry:** Anchor paths strictly via
  mxy.agent.core.HostPaths without relying on process working directory. All
  laptop, control, and compute hosts place metaxy at
  METACLAW_PARENT/workspace/src/projects and agent at
  METACLAW_PARENT/workspace/src/projects/agent.
- **Three-Tier Secret and State Isolation:** Store raw credentials and
  generated tokens strictly as mode 0600 per-scope JSON files under
  ~/.config/mxy/agent/secrets/ via mxy.agent.core.SecretStore. Keep private
  hardware overlays and personal docs in METACLAW_CONFIG or gitignored
  agent/data/local, and never write in-tree .env.json files inside workspace
  mounts.
- **Option 1B Subpackages and 1:1 Seatbelt Tests:** Partition library classes
  across mxy.agent.core, mxy.agent.hardware, mxy.agent.taxonomy, and
  mxy.agent.services using PascalCase classes, camelCase methods with
  TitleCase acronyms, relative imports for same-subpackage siblings, and
  enclosing-subpackage imports across subpackages and mxy.core. Maintain 1:1
  TestClass suites under agent/tests/python/mxy/agent/ using injected
  subprocess and TemporaryDirectory seams.
- **Split Makefile Inheritance and Port Assignment:** Top-level
  agent/Makefile includes ../.Makefile.inherit for workspace targets while
  all 41 service Makefiles under agent/services/ include
  services/.Makefile.service. Expose self-contained verb targets and
  %-pattern rules such as pushcfg-% and spend-% without variable wrappers.
  Bind local Meta(Agent) BorgWebServer endpoints to loopback port 7713 and
  route CLI subcommands through magent.
- **Cluster SHA Parity Gate:** Route distributed Git pulls and cluster status
  checks through mxy.agent.core.ClusterSyncer using tracked-only dirty checks
  (--untracked-files=no), separate untracked hygiene warnings, aligned
  80-column TextTable output, and fail-closed non-zero exit codes on SSH
  failure, skipped pull, or cross-node HEAD SHA skew.
- **Tracked Versus Gitignored Hygiene:** Update agent/.gitignore and
  agent/services/.gitignore alongside any new runtime stamp, rendered dotenv
  file, router output, or singular service symlink. Never add /ci or /iam to
  agent/services/.gitignore because both are real tracked provider category
  directories rather than runtime symlinks.
