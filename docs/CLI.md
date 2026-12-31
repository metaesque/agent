# agent CLI & Make Target Reference

Auto-generated Zero-CWD CLI and Make target index for agent.

## 1. Make Targets

- **make -C agent no_default**
- **make -C agent mc-update** - Pull latest Meta(Agent) main branch and reconcile local services
- **make -C agent customize** - Configure routing strategy and host directories interactively
- **make -C agent install-docker** - Install Docker Engine or OrbStack on the local host
- **make -C agent setup** - Profile cluster hardware, assign providers, and push secrets
- **make -C agent setup-local** - Instantiate state .env files across active local services
- **make -C agent wizard-cluster** - Deploy wizard-batch sequentially across all cluster nodes
- **make -C agent symlinks** - Reconcile service provider symlinks, secrets, and state/.env.cluster
- **make -C agent sync-cluster** - Rsync state/agent/profile.json across remote cluster nodes
- **make -C agent pushcfg-%** (pattern) - Rsync local METACLAW_CONFIG directory via HostPaths to host $*
- **make -C agent pull** - Fast-forward Git repos, sync config, and verify cluster SHA parity
- **make -C agent pullcfg** - Fetch remote node hardware JSON state into METACLAW_CONFIG
- **make -C agent bootstrap** - Initialize provider symlinks and shared Docker network
- **make -C agent network** - Create shared Docker bridge network if missing
- **make -C agent clean-network** - Remove shared Docker bridge network
- **make -C agent __undock**
- **make -C agent __undock_halt**
- **make -C agent apply** - Reconcile running services and storage mesh on the local node
- **make -C agent status** - Verify cross-cluster Git SHA parity across all nodes
- **make -C agent status-local** - Inspect managed Docker and bare-metal services on local host
- **make -C agent models** - List installed and active LLM runner models on local host
- **make -C agent sudo-nopasswd** - Configure passwordless sudo for current operator on local host
- **make -C agent gui** - Launch OpenClaw Gateway dashboard in host OS browser
- **make -C agent tui** - Launch OpenClaw Gateway terminal UI
- **make -C agent logurl** - Print centralized VictoriaLogs vmui URL
- **make -C agent logs** - Tail recent logs from Gateway, LiteLLM, Ollama, Fluent Bit, and Telegraf
- **make -C agent wizard** - Run interactive step-by-step service deployment wizard
- **make -C agent wizard-batch** - Run unattended batch service deployment sequence
- **make -C agent docs** - Compile root HTML documentation into state/agent when index.md exists
- **make -C agent wizard-run**
- **make -C agent clean-state** - Delete ephemeral service flags, rendered HTML, and verification logs
- **make -C agent clean-state-halt**
- **make -C agent factory-reset** - Default soft reset preserving SecretStore and external data
- **make -C agent halt** - Shut down workloads while keeping observability and Tailscale active
- **make -C agent factory-reset-soft** - Tear down all services and state .env files while preserving SecretStore
- **make -C agent factory-reset-hard** - Destroy containers, volumes, profile.json, state, and local .venv
- **make -C agent cluster-apply** - Reconcile service state across all cluster nodes
- **make -C agent cluster-models** - Query installed and active LLM runner models across all cluster nodes
- **make -C agent cluster-sudo-nopasswd** - Enable passwordless sudo across all cluster nodes
- **make -C agent cluster-halt** - Halt workloads across cluster while preserving observability
- **make -C agent cluster-down** - Execute soft factory reset across all cluster nodes
- **make -C agent verify-shutdown** - Verify all managed services are stopped on local host
- **make -C agent verify-halt** - Verify non-observability workloads are halted on local host
- **make -C agent cluster-verify-shutdown** - Verify full shutdown across all cluster nodes
- **make -C agent cluster-verify-halt** - Verify workload halt across all cluster nodes
- **make -C agent manifest** - Generate live tracked file manifest in state/agent
- **make -C agent zip** - Package tracked Meta(Agent) files into tmp/metaclaw.zip
- **make -C agent txt** - Pack tracked Meta(Agent) files into tmp/metaclaw.txt
- **make -C agent core** - Pack METACLAW_CONFIG and software agents into tmp/metacore.txt
- **make -C agent cw** - Pack workspace root Markdown and software agents into tmp/metacw.txt
- **make -C agent wksp** - Pack OpenClaw persona workspace files into tmp/workspace.txt
- **make -C agent wksplist** - Enumerate OpenClaw workspace files into state/agent/WORKSPACE.files
- **make -C agent cfg** - Pack non-secret METACLAW_CONFIG files into tmp/config.txt
- **make -C agent newcode**
- **make -C agent spend-%** (pattern) - Report LiteLLM PostgreSQL API spend over last $* hours
- **make -C agent jspend-%** (pattern) - Emit JSON LiteLLM PostgreSQL API spend over last $* hours
- **make -C agent todo** - Validate service taxonomy completeness and show roadmap
- **make -C agent meta-push**
- **make -C agent meta-cmp**
- **make -C agent meta-pull**
- **make -C agent meta-down**
- **make -C agent FORCE**
- **make -C agent tst**
- **Inherited (.Makefile.inherit):** help, test, index, bundle, bundle-dl, bundle-tests, scan, build, version-check, release-preflight, clean-temp, clean

## 2. CLI Entrypoints (bin/)

### agent/bin/audit_conduits.py

- **Summary:** Zero-CWD 3-segment cable, switch, router, WAN, USB hub, and SSD auditor.
- **Invoke:** python3 agent/bin/audit_conduits.py
- **Options:**
  - --sample-mb
  - --wan-mbps
  - --details - Show 160-col 3-segment (END-A/CABLE/END-B) ratings and multi-queue benchmarks.
  - --no-progress
  - --skip-disk
  - --skip-net
  - --skip-wan
  - --local-only
  - --json
  - --json-local

### agent/bin/browser.py

- **Invoke:** python3 agent/bin/browser.py

### agent/bin/cluster_exec.py

- **Summary:** Zero-CWD CLI to execute a Make target across all configured cluster nodes.
- **Invoke:** python3 agent/bin/cluster_exec.py
- **Options:**
  - target - Target defined in agent/Makefile to invoke on each node.
  - --profile - Optional explicit path override for cluster profile.json.

### agent/bin/cluster_setup.py

- **Invoke:** python3 agent/bin/cluster_setup.py

### agent/bin/cluster_status.py

- **Summary:** Zero-CWD cluster Git SHA parity and optional service status CLI.
- **Invoke:** python3 agent/bin/cluster_status.py
- **Options:**
  - --profile - Override path to cluster profile.json.
  - --fetch - Run git fetch origin on each repository before comparing SHAs.
  - --services - Include per-node accessible disk and container status dumps.
  - -v, --verbose - Print raw SSH probe output and per-node service diagnostics.

### agent/bin/compile_md.py

- **Summary:** Zero-CWD CLI compiling service taxonomy Markdown catalogs and HTML guides.
- **Invoke:** python3 agent/bin/compile_md.py
- **Options:**
  - -i, --input - Input Markdown file path.
  - -o, --output - Optional explicit output HTML path outside tracked worktrees.
  - --html - Write styled HTML guide.
  - -s, --setup - Auto-generate PLANES.md, TIERS.md, SERVICES.md, and index.md.

### agent/bin/create_modelfile.py

- **Summary:** Create a custom Ollama Modelfile wrapper for MetaClaw models.
- **Invoke:** python3 agent/bin/create_modelfile.py
- **Options:**
  - -b, --base-model BASE_MODEL - Original model name (e.g., llama4-scout-q4:109b)
  - -n, --new-model NEW_MODEL - New custom model name (e.g., metaclaw-llama4-scout)
  - -s, --system SYSTEM - Path to a text file containing the system prompt, or a raw string
  - -t, --temperature TEMPERATURE - Temperature parameter override
  - -c, --num-ctx NUM_CTX - Context window size override
  - --stop STOP - Stop tokens (can be provided multiple times)
  - --template TEMPLATE - Path to a text file containing a custom Jinja chat template

### agent/bin/customize.py

- **Summary:** Zero-CWD interactive CLI to customize routing strategy and host paths.
- **Invoke:** python3 agent/bin/customize.py
- **Options:**
  - --profile - Override profile.json path.

### agent/bin/destruct.py

- **Summary:** Zero-CWD CLI splitting monolithic structure.json into taxonomy fragments.
- **Invoke:** python3 agent/bin/destruct.py
- **Options:**
  - -i, --input - Override path to monolithic structure.json.

### agent/bin/env_instantiate.py

- **Summary:** Zero-CWD CLI to render .env files and migrate .env.json secrets.
- **Invoke:** python3 agent/bin/env_instantiate.py
- **Options:**
  - --dir - Target service or root directory containing .env.template.
  - --set KEY=VAL - Upsert KEY=VAL into SecretStore for target directory.
  - --set-stdin - Read JSON object of KEY/VALUE pairs from stdin into SecretStore.
  - --all - Instantiate root and all active symlinked service directories.
  - --teardown - Remove rendered .env files instead of creating them.
  - --migrate-secrets - Migrate in-tree .env.json secrets into ~/.config/mxy/agent.
  - --delete-legacy - Delete legacy in-tree .env.json files during secret migration.
  - --keep-legacy - Preserve legacy in-tree .env.json files when writing secrets.
  - -v, --verbose - Print generated variables to stdout.

### agent/bin/fetch_arena.py

- **Summary:** Zero-CWD headless Playwright scraper for LMArena leaderboard Gradio state.
- **Invoke:** python3 agent/bin/fetch_arena.py
- **Options:**
  - --url URL (default: https://arena.ai/leaderboard) - Target leaderboard URL to render in headless Chromium.

### agent/bin/fetch_hardware_state.py

- **Summary:** Zero-CWD CLI to pull per-node hardware JSON files back into METACLAW_CONFIG.
- **Invoke:** python3 agent/bin/fetch_hardware_state.py
- **Options:**
  - --profile - Override path to profile.json.
  - --dry-run - Print rsync commands only.

### agent/bin/gateway-logs.py

- **Summary:** Zero-CWD OpenClaw Gateway container JSONL log formatter.
- **Invoke:** python3 agent/bin/gateway-logs.py
- **Options:**
  - -n, --lines LINES (default: 15) - Number of trailing log lines to read from the gateway container.
  - --container CONTAINER (default: openclaw-gateway) - Docker container name hosting OpenClaw Gateway.
  - --date DATE - Optional UTC YYYY-MM-DD override for the daily log filename.

### agent/bin/highlight.py

- **Summary:** Zero-CWD ANSI terminal substring highlighter for plain-text log files.
- **Invoke:** python3 agent/bin/highlight.py
- **Options:**
  - LOGFILE - Path to the log file to print.
  - TOKEN - Optional substrings to highlight in ANSI orange.

### agent/bin/litellm_test.py

- **Summary:** Zero-CWD LiteLLM proxy routing tester backed by isolated SecretStore.
- **Invoke:** python3 agent/bin/litellm_test.py
- **Options:**
  - -t, --type - Prompt complexity tier to dispatch through LiteLLM.
  - -w, --timeout - Override HTTP read timeout in seconds.
  - --host - Override proxy host IP (defaults to LITELLM_HOST, MESH_BIND_IP, or 127.0.0.1).
  - --tool-test - Run a two-turn OpenAI function-calling round-trip check.

### agent/bin/magent.py

- **Summary:** Zero-CWD Meta(Agent) CLI entrypoint for cluster sync, setup, and diagnostics.
- **Invoke:** python3 agent/bin/magent.py
- **Options:**
  - --agent-root - Optional explicit override for the Meta(Agent) project directory.
  - subcommand - Target subcommand (doctor, secrets, topology, harness, conduits, status, pull, setup, orchestrate, env, todo).
  - args - Trailing arguments forwarded to the selected subcommand.
  - --json - Emit machine-readable JSON diagnostics.
  - -r, --recipient - Explicit age recipient public key (or METACLAW_AGE_RECIPIENT).
  - -R, --recipients-file - Path to age recipients file (or METACLAW_AGE_RECIPIENTS_FILE).
  - -o, --archive - Override destination secrets.age path outside tracked repo.
  - -i, --identity - Path to age private identity key (defaults to ~/.config/mxy/agent/age.key).
  - -a, --archive - Override source secrets.age path.
  - --no-overwrite - Preserve existing local mode 0600 scope files without overwriting.
  - --runners - Comma-separated compute hostnames assigned to LLM runner service.
  - --routing-strategy - Update OpenClaw gateway prompt routing strategy in profile.json.
  - --granularity - Optional semantic routing granularity when using semantic_predictive.
  - --profile - Optional explicit override path for cluster profile.json.
  - --spec-file - JSON task spec path.
  - --prompt-file - UTF-8 prompt path or '-'.
  - --provider - Target provider id.
  - --transport - Transport (acp, print, openai_http).
  - --prompt - Task prompt text.
  - --model - Optional model override.
  - --effort - Optional effort override.
  - --mode - Optional mode override.
  - --cwd - Optional working directory.
  - --add-dir - Extra allowed directory.
  - --sandbox - Enable CLI sandbox flag.
  - -q, --quiet - Suppress stderr progress.
  - --timeout - Timeout in seconds.
  - --verify - Run PostRunVerifier after success.
  - --changed-file - Workspace-relative file to verify.
  - --case - Eval case id in canary/data/evals.
  - -c, --contender - Contender spec [label=]provider[:model][@effort] (repeatable).
  - --list-cases - List available eval cases.
  - --parallel - Run contenders concurrently.
  - --cleanup - Remove clones after scoring.
- **Subcommands:**
  - **backup** - Encrypt mode 0600 secret scopes into METACLAW_CONFIG/secrets.age.
  - **restore** - Decrypt secrets.age back into mode 0600 SecretStore scopes.
  - **doctor** - Inspect CLI and local-farm readiness.
  - **list** - List available providers and transports.
  - **run** - Execute one bounded harness task.
  - **runcmp** - Compare 2..N providers side-by-side in isolated canary clones.

### agent/bin/newcode.py

- **Summary:** Zero-CWD legacy manifest packager and delimited file block applier.
- **Invoke:** python3 agent/bin/newcode.py
- **Options:**
  - input_file
  - -s, --setup
  - -b, --batch
  - -o, --output
  - -l, --lines

### agent/bin/newpwd.py

- **Invoke:** python3 agent/bin/newpwd.py

### agent/bin/node_setup.py

- **Summary:** Zero-CWD local node hardware profile matcher and ClawDisk mesh launcher.
- **Invoke:** python3 agent/bin/node_setup.py

### agent/bin/openclaw_releases.py

- **Summary:** Parse OpenClaw GitHub releases via the GitHub REST API.
- **Invoke:** python3 agent/bin/openclaw_releases.py
- **Options:**
  - -t, --term TERM (default: v2026.6.8) - Stopping version term (e.g., 'v2026.6.8'). Script stops once it reaches this version.
  - -u, --until UNTIL - Optional upper-bound version term (e.g., 'v2026.10.3'). Skips releases newer than this version.
  - --include-betas - Include beta and pre-release versions (excluded by default to save context tokens).
  - -b, --breaking - Filter output to Breaking changes and MetaClaw-relevant architectural changes only.

### agent/bin/openclaw_test.py

- **Summary:** Zero-CWD OpenClaw Gateway routing tester backed by HostPaths and SecretStore.
- **Invoke:** python3 agent/bin/openclaw_test.py
- **Options:**
  - -t, --type - Complexity tier prompt to simulate.
  - -p, --prompt - Optional explicit user prompt overriding YAML tier test prompts.
  - -a, --agent - Target agent ID (defaults to global openclaw entry).
  - --host - Override gateway host IP (defaults to 127.0.0.1).
  - --timeout - HTTP completion timeout in seconds (defaults to 180).

### agent/bin/orchestrate.py

- **Summary:** Zero-CWD CLI entrypoint for Meta(Agent) node service orchestration.
- **Invoke:** python3 agent/bin/orchestrate.py
- **Options:**
  - --profile - Optional explicit path to profile.json.

### agent/bin/parse_prompts_gem.py

- **Summary:** Zero-CWD viewer for OpenClaw Gateway per-agent JSONL session transcripts.
- **Invoke:** python3 agent/bin/parse_prompts_gem.py
- **Options:**
  - AGENT_NAME - Agent persona slug under OpenClaw gateway config.

### agent/bin/parse_prompts_oc.py

- **Summary:** Parse OpenClaw prompts
- **Invoke:** python3 agent/bin/parse_prompts_oc.py
- **Options:**
  - agent_name - Name of the agent
  - --raw - Print raw .jsonl files but cleaned up

### agent/bin/postgres_analysis.py

- **Summary:** Zero-CWD LiteLLM PostgreSQL spend-log query and summary CLI.
- **Invoke:** python3 agent/bin/postgres_analysis.py
- **Options:**
  - --spend - Fetch recent spend log records from LiteLLM PostgreSQL tables.
  - --hours - Lookback window in hours for spend log queries.
  - -j, --json - Emit machine-readable JSON array output.

### agent/bin/profile_ssd_clusters.py

- **Summary:** Zero-CWD directory size aggregator for multi-SSD find -ls inventory dumps.
- **Invoke:** python3 agent/bin/profile_ssd_clusters.py
- **Options:**
  - CLUSTER_FILE - Path to the find -ls dump file containing # host or SSD headers.
  - threshold (default: 250) - Minimum directory size in MiB to display (default: 250).

### agent/bin/pull_sync.py

- **Summary:** Zero-CWD cluster Git fast-forward, config rsync, and SHA parity CLI.
- **Invoke:** python3 agent/bin/pull_sync.py
- **Options:**
  - --profile - Override path to cluster profile.json.
  - --hard - Force git reset --hard to origin branch on each node.
  - --dry-run - Probe cluster worktrees without pulling or running rsync.
  - --skip-config - Skip rsyncing METACLAW_CONFIG directory to remote nodes.
  - -v, --verbose - Print per-node raw SSH, Git, and rsync command output.

### agent/bin/render_templates.py

- **Invoke:** python3 agent/bin/render_templates.py

### agent/bin/sync_cluster.py

- **Summary:** Zero-CWD CLI synchronizing state/agent/profile.json across cluster nodes.
- **Invoke:** python3 agent/bin/sync_cluster.py
- **Options:**
  - --profile - Optional explicit override path to profile.json.
  - --dry-run - Print rsync commands without executing them.

### agent/bin/sysprofile.py

- **Invoke:** python3 agent/bin/sysprofile.py
- **Options:**
  - -t, --tier
  - -p, --planes
  - -w, --wan
  - -hl, --headless
  - -o, --order

### agent/bin/todo.py

- **Summary:** Zero-CWD roadmap viewer and service taxonomy metadata validator.
- **Invoke:** python3 agent/bin/todo.py

### agent/bin/verify_shutdown.py

- **Summary:** Zero-CWD verifier confirming managed containers and runners have stopped.
- **Invoke:** python3 agent/bin/verify_shutdown.py
- **Options:**
  - mode (choices: down|halt; default: down) - Verification mode: full down or observability-preserving halt.

### agent/bin/wizard_cluster.py

- **Summary:** Zero-CWD distributed cluster wizard-batch deployment runner.
- **Invoke:** python3 agent/bin/wizard_cluster.py
- **Options:**
  - --profile - Optional explicit path override for cluster profile.json.
