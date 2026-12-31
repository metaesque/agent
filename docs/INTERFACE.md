# agent Project Interface Index

Auto-generated interface index. Attach alongside CLI scripts or WORKSPACE_INTERFACE.md
so AI collaborators can pinpoint exact class files before requesting source.

## 1. CLI Entrypoints (bin/)

- See agent/docs/CLI.md and WORKSPACE_CLI.md for CLI flags, subcommands, and Make targets.
- Entrypoints (33): audit_conduits.py, browser.py, cluster_exec.py, cluster_setup.py, cluster_status.py, compile_md.py, create_modelfile.py, customize.py, destruct.py, env_instantiate.py, fetch_arena.py, fetch_hardware_state.py, gateway-logs.py, highlight.py, litellm_test.py, magent.py, newcode.py, newpwd.py, node_setup.py, openclaw_releases.py, openclaw_test.py, orchestrate.py, parse_prompts_gem.py, parse_prompts_oc.py, postgres_analysis.py, profile_ssd_clusters.py, pull_sync.py, render_templates.py, sync_cluster.py, sysprofile.py, todo.py, verify_shutdown.py, wizard_cluster.py

## 2. Python Library Classes (lib/python/mxy/)

### agent/lib/python/mxy/agent/core/ClusterRepoPlan.py (277 lines, 10,672 bytes | Test: OK (agent/tests/python/mxy/agent/core/TestClusterRepoPlan.py))

- Summary: Zero-CWD cluster repository discovery, probe script, and OpenSSH builder.
- WMC Imports: mxy.core (platform)
- Class ClusterRepoPlan - Resolves multi-repo cluster sync targets and accept-new SSH commands.
  - __init__(self, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> None - Bind agent root and environment mapping for repo plan resolution.
  - loadRepoSpecs(self) -> List[Dict[str, str]] - Load sibling repo definitions from PROJECTS_ROOT/config/repos.json.
  - repoIds(self, include_workspace: bool = True) -> List[str] - Return ordered repository labels starting with optional workspace.
  - sshBaseCmd(cls, user: str, ip_addr: str, ssh_key: Optional[str] = None) -> List[str] - Build non-interactive OpenSSH argv using accept-new host key check.
  - rsyncSshCmd(cls, ssh_key: Optional[str] = None) -> str - Build quoted OpenSSH transport string for rsync -e.
  - buildRsyncCmd(cls, local_cfg: Path, user: str, ip_addr: str, ssh_key: Optional[str] = None) -> List[str] - Build rsync argv syncing local METACLAW_CONFIG to a remote host.
  - localSpecs(self) -> List[Tuple[str, Path]] - Resolve deduplicated local (label, Path) tuples for all repos.
  - remoteSpecs(self) -> List[Tuple[str, str]] - Build remote POSIX shell REPO_DIR assignments for all repos.
  - buildGitProbeCmd(cls, label: str, dir_expr: str, mode: str = 'status', force_hard: bool = False, dry_run: bool = False, fetch_remote: bool = False) -> str - Build POSIX sh subshell inspecting or fast-forwarding one worktree.
  - buildLocalScript(self, mode: str = 'status', force_hard: bool = False, dry_run: bool = False, fetch_remote: bool = False, probe_builder: Optional[Callable[..., str]] = None) -> str - Build combined local probe/sync shell script across all repos.
  - buildRemoteScript(self, mode: str = 'status', force_hard: bool = False, dry_run: bool = False, fetch_remote: bool = False, probe_builder: Optional[Callable[..., str]] = None) -> str - Build combined remote probe/sync shell script across all repos.

### agent/lib/python/mxy/agent/core/ClusterSyncer.py (536 lines, 22,364 bytes | Test: OK (agent/tests/python/mxy/agent/core/TestClusterSyncer.py))

- Summary: Zero-CWD distributed cluster Git fast-forward sync and SHA parity gate.
- WMC Imports: mxy.core (log, platform)
- Class ClusterSyncer - Synchronizes cluster Git worktrees and verifies cross-node SHA parity.
  - __init__(self, agent_root: Optional[str | Path] = None, hostname: Optional[str] = None, home_dir: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None, runner: Optional[SubprocessRunner] = None, stream: Optional[TextIO] = None, repo_plan: Optional[ClusterRepoPlan] = None) -> None - Bind agent root, host identity, output stream, and subprocess seam.
  - resolveSshKey(self) -> Optional[str] - Return optional deployment SSH private key path when present on disk.
  - loadProfile(self, profile_path: Optional[str | Path] = None) -> Dict[str, Any] - Read and validate cluster profile dictionary from state or legacy.
  - buildGitProbeCmd(cls, label: str, dir_expr: str, mode: str = 'status', force_hard: bool = False, dry_run: bool = False, fetch_remote: bool = False) -> str - Build POSIX sh subshell inspecting or fast-forwarding one worktree.
  - parseProbeOutput(cls, node_name: str, stdout_text: str) -> List[Dict[str, Any]] - Parse MXY_SYNC structured telemetry lines from node shell stdout.
  - probeNodeRepos(self, node: Mapping[str, Any], mode: str = 'status', ssh_key: Optional[str] = None, local_cfg: Optional[Path] = None, force_hard: bool = False, dry_run: bool = False, fetch_remote: bool = False, verbose: bool = False) -> Dict[str, Any] - Execute Git status or fast-forward pull across one local or remote node.
  - checkShaParity(cls, node_results: Sequence[Mapping[str, Any]], mode: str = 'status', repo_order: Optional[Sequence[str]] = None) -> Dict[str, Any] - Evaluate cross-cluster HEAD SHA parity, SSH health, and pull outcomes.
  - renderSummaryTable(cls, parity: Mapping[str, Any], title: str = 'Meta(Agent) Cluster Git Parity') -> str - Render aligned 80-column TextTable summarizing cluster repository parity.
  - syncCluster(self, profile_path: Optional[str | Path] = None, force_hard: bool = False, dry_run: bool = False, skip_config: bool = False, verbose: bool = False) -> Dict[str, Any] - Fast-forward cluster Git worktrees, rsync config, and enforce SHA parity.
  - statusCluster(self, profile_path: Optional[str | Path] = None, fetch_remote: bool = False, show_services: bool = False, verbose: bool = False) -> Dict[str, Any] - Verify cross-node Git SHA parity and optionally run service diagnostics.

### agent/lib/python/mxy/agent/core/EnvInstantiator.py (304 lines, 11,245 bytes | Test: OK (agent/tests/python/mxy/agent/core/TestEnvInstantiator.py))

- Summary: Zero-CWD .env template renderer backed by isolated SecretStore.
- WMC Imports: mxy.core (platform)
- Class EnvInstantiator - Renders .env files from .env.template and isolated 0600 secrets.
  - __init__(self, agent_root: Optional[str | Path] = None, secret_store: Optional[SecretStore] = None, environ: Optional[Mapping[str, str]] = None, input_fn: Optional[Callable[[str], str]] = None, keep_legacy_json: bool = False) -> None - Bind agent root, SecretStore, environment mapping, and prompt seam.
  - generatePassword(cls, length: int = 24, prefix: str = '') -> str - Generate cryptographic alphanumeric token with optional prefix.
  - resolveEnvPath(self, target_dir: Optional[str | Path] = None) -> Path - Return evacuated state/agent dotenv path for target_dir.
  - instantiateDir(self, target_dir: Optional[str | Path] = None, teardown: bool = False, verbose: bool = False, interactive: Optional[bool] = None) -> Dict[str, Any] - Render or tear down state/agent dotenv from target_dir/.env.template.
  - instantiateAll(self, teardown: bool = False, verbose: bool = False, interactive: Optional[bool] = None) -> Dict[str, Any] - Instantiate or tear down root and active service .env files.

### agent/lib/python/mxy/agent/core/HostPaths.py (318 lines, 12,512 bytes | Test: OK (agent/tests/python/mxy/agent/core/TestHostPaths.py))

- Summary: Zero-CWD path resolution across nested PROJECTS_ROOT and legacy layouts.
- Class HostPaths - Resolves zero-CWD MetaClaw umbrella, workspace, config, and state paths.
  - isNestedInProjects(cls, agent_root: str | Path) -> bool - Return True when agent_root sits under workspace/src/projects/<slug>.
  - inferAgentRoot(cls, anchor_file: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve the agent repository root from anchor_file, env, or module.
  - resolveParentDir(cls, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve METACLAW_PARENT directory across legacy and nested layouts.
  - resolveProjectsDir(cls, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve PROJECTS_ROOT containing metaxy core and sibling repositories.
  - resolveWorkspace(cls, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve METACLAW_WORKSPACE directory without symlink parent drift.
  - resolveConfigDir(cls, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve METACLAW_CONFIG directory preferring local overlays over config.
  - resolveExternalDir(cls, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve EXTERNAL_DRIVE_PATH storage directory under METACLAW_PARENT.
  - resolveSecretsDir(cls, home_dir: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve isolated 0700 host secrets directory outside workspace mounts.
  - resolveStateDir(cls, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve mutable runtime state directory outside git worktrees.
  - resolveAgentStateDir(cls, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve namespaced METACLAW_PARENT/state/agent runtime directory.
  - resolveTargetStateDir(cls, target_dir: Optional[str | Path] = None, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Map agent root or provider directory to its state/agent mirror path.
  - resolveProfilePath(cls, agent_root: Optional[str | Path] = None, profile_path: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve cluster profile.json in state/agent with legacy fallback.
  - resolveAutoPwd(cls, target_dir: str | Path, explicit_default: Optional[str] = None, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve AUTO_PWD template placeholders relative to parent or service dir.

### agent/lib/python/mxy/agent/core/NodeOrchestrator.py (440 lines, 18,011 bytes | Test: OK (agent/tests/python/mxy/agent/core/TestNodeOrchestrator.py))

- Summary: Zero-CWD node service symlink, provider secret, and cluster DNS enforcer.
- WMC Imports: mxy.core (platform)
- Class NodeOrchestrator - Reconciles node service symlinks, provider secrets, and cluster DNS.
  - __init__(self, agent_root: Optional[str | Path] = None, secret_store: Optional[SecretStore] = None, instantiator: Optional[EnvInstantiator] = None, hostname: Optional[str] = None, environ: Optional[Mapping[str, str]] = None, teardown_runner: Optional[Callable[[Path], None]] = None, cpuinfo_path: str | Path = '/proc/cpuinfo', seeder: Optional[RunnerEnvSeeder] = None) -> None - Bind agent root, SecretStore, EnvInstantiator, and RunnerEnvSeeder.
  - tierWeight(cls, raw_tier: Any) -> int - Translate numeric or string cluster tier into integer weight.
  - isAmdApuLinux(cls, hw_dict: Mapping[str, Any], cpuinfo_text: Optional[str] = None, cpuinfo_path: str | Path = '/proc/cpuinfo') -> bool - Return True when Linux node hardware requires Ollama Vulkan iGPU.
  - loadServicesMap(self) -> Dict[str, Dict[str, Any]] - Load service UID metadata from services/*/.service.json files.
  - resolveComputeUrls(cls, cluster_nodes: Sequence[Mapping[str, Any]], port: int = 11434) -> List[str] - Collect deduplicated Ollama base URLs across active compute nodes.
  - resolveTierUrls(cls, cluster_nodes: Sequence[Mapping[str, Any]], ollama_port: int = 11434, vllm_port: int = 8000) -> Dict[str, List[str]] - Resolve Dual-Spark vLLM primary URLs and Ollama compute URLs.
  - resolveMeshBindIp(cls, my_node: Mapping[str, Any], cluster_nodes: Sequence[Mapping[str, Any]]) -> str - Resolve host bind IP preferring Tailscale CGNAT/mesh IP over loopback.
  - writeClusterDns(self, profile: Mapping[str, Any], my_node: Mapping[str, Any]) -> Path - Render state/agent/.env.cluster ACTIVE_<SVC>_HOST and MESH_BIND_IP.
  - reconcile(self, profile_path: Optional[str | Path] = None) -> Dict[str, Any] - Reconcile symlinks, provider secrets, state .env files, and DNS.

### agent/lib/python/mxy/agent/core/RunnerEnvSeeder.py (396 lines, 16,057 bytes | Test: OK (agent/tests/python/mxy/agent/core/TestRunnerEnvSeeder.py))

- Summary: Provider-specific secret seeding for runners, LiteLLM, media, and OpenClaw.
- WMC Imports: mxy.core (platform)
- Class RunnerEnvSeeder - Seeds 0600 SecretStore parameters for runners, proxy, media, and gateway.
  - __init__(self, agent_root: Optional[str | Path] = None, secret_store: Optional[SecretStore] = None, environ: Optional[Mapping[str, str]] = None, cpuinfo_path: str | Path = '/proc/cpuinfo') -> None - Bind agent root, SecretStore, environment mapping, and cpuinfo path.
  - isAmdApuLinux(cls, hw_dict: Mapping[str, Any], cpuinfo_text: Optional[str] = None, cpuinfo_path: str | Path = '/proc/cpuinfo') -> bool - Return True when Linux node hardware requires Ollama Vulkan iGPU.
  - readDacIp(self, node: Mapping[str, Any]) -> str - Look up direct-attach ConnectX high-speed IP from node or config.
  - resolveVllmModel(self) -> str - Return configured or default primary Dual-Spark vLLM model tag.
  - seedOllama(self, env_data: Dict[str, Any], my_node: Mapping[str, Any], mesh_bind_ip: str, target_simple: str, target_medium: str, asymmetric_vllm: bool = False) -> None - Populate bare-metal Ollama bind IP, Vulkan flags, and hot models.
  - seedVllm(self, env_data: Dict[str, Any], my_node: Mapping[str, Any], cluster_nodes: Sequence[Mapping[str, Any]], mesh_bind_ip: str, default_model: str) -> str - Populate single- or multi-node Dual-Spark RoCE vLLM parameters.
  - seedLitellm(self, env_data: Dict[str, Any], tier_val: int, medium_urls: Sequence[str], complex_urls: Sequence[str], target_simple: str, target_medium: str, target_complex: str, local_bind_ip: str = '127.0.0.1') -> None - Populate Tier 0/1 cloud or Tier 2+ local runner URLs and cost-map flag.
  - seedMedia(provider: str, env_data: Dict[str, Any], my_node: Mapping[str, Any]) -> bool - Configure hardware-specific compose overrides for ComfyUI or Audio.
  - seedOpenclaw(self, env_data: Dict[str, Any]) -> bool - Mint dedicated OPENCLAW_GATEWAY_TOKEN distinct from ACTIVE_PROXY_KEY.
  - seedProvider(self, provider: str, env_data: Dict[str, Any], ctx: Mapping[str, Any]) -> bool - Dispatch provider-specific secret seeding using orchestration context.

### agent/lib/python/mxy/agent/core/SecretStore.py (393 lines, 14,449 bytes | Test: OK (agent/tests/python/mxy/agent/core/TestSecretStore.py))

- Summary: Isolated 0600 JSON secret store and age backup manager outside workspace.
- WMC Imports: mxy.core (platform)
- Class SecretStore - Manages 0600 per-service secret JSON files in ~/.config/mxy/agent.
  - __init__(self, agent_root: Optional[str | Path] = None, secrets_dir: Optional[str | Path] = None, home_dir: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None, age_runner: Optional[AgeRunner] = None) -> None - Bind agent root, isolated secrets directory, and subprocess seams.
  - scopeKey(self, target_dir: Optional[str | Path] = None) -> str - Map target_dir inside agent_root to a safe flat secret stem.
  - secretPath(self, target_dir: Optional[str | Path] = None) -> Path - Return resolved 0600 JSON file path for target_dir scope.
  - legacyPath(cls, target_dir: str | Path) -> Path - Return legacy in-tree .env.json path inside target_dir.
  - defaultArchivePath(self, archive_path: Optional[str | Path] = None) -> Path - Resolve encrypted secrets.age destination under METACLAW_CONFIG.
  - ensureDir(self) -> Path - Create isolated secrets store directory with 0700 permissions.
  - loadScope(self, target_dir: Optional[str | Path] = None, migrate_legacy: bool = False, delete_legacy: bool = False) -> Dict[str, Any] - Load secrets for target_dir, optionally migrating legacy .env.json.
  - saveScope(self, target_dir: Optional[str | Path], values: Mapping[str, Any], remove_legacy: bool = False) -> Path - Persist secrets atomically with 0600 mode and optional legacy cleanup.
  - deleteScope(self, target_dir: Optional[str | Path] = None, remove_legacy: bool = True) -> bool - Delete stored secrets for target_dir and optional legacy .env.json.
  - migrateTree(self, delete_legacy: bool = False) -> Dict[str, Any] - Migrate all in-tree .env.json files into isolated 0600 storage.
  - backupArchive(self, recipient: Optional[str] = None, recipients_file: Optional[str | Path] = None, archive_path: Optional[str | Path] = None) -> Dict[str, Any] - Encrypt all 0600 secret scopes via age into METACLAW_CONFIG.
  - restoreArchive(self, identity_file: Optional[str | Path] = None, archive_path: Optional[str | Path] = None, overwrite: bool = True) -> Dict[str, Any] - Decrypt an age archive back into mode 0600 per-scope secret files.

### agent/lib/python/mxy/agent/hardware/ComputeNode.py (257 lines, 10,139 bytes | Test: OK (agent/tests/python/mxy/agent/hardware/TestComputeNode.py))

- Summary: Compute host asset model with injectable OS, GPU, storage, and USB probes.
- Class ComputeNode(Device) - Host machine providing CPU, GPU, unified memory, and local storage.
  - __init__(self, uid: str, data: Optional[Mapping[str, Any]] = None, runner: Optional[ProbeRunner] = None, disk_usage_fn: Optional[DiskUsageFn] = None) -> None - Bind compute node record and optional subprocess/filesystem seams.
  - cpus(self) -> Optional[int] - Return logical CPU count from live telemetry or static processing map.
  - hardwareSpecs(self) -> Dict[str, Any] - Return processing, VRAM, and memory bandwidth specifications.
  - updateData(self, hostname: Optional[str] = None, os_name: Optional[str] = None, arch: Optional[str] = None, ram_bytes: Optional[int] = None) -> Dict[str, Any] - Refresh live OS, memory, storage, Tailscale, GPU, mount, and USB data.

### agent/lib/python/mxy/agent/hardware/Device.py (52 lines, 2,076 bytes | Test: OK (agent/tests/python/mxy/agent/hardware/TestDevice.py))

- Summary: Base hardware asset model covering nodes, storage, networking, and power.
- Class Device - Represents a physical or logical infrastructure asset from hardware JSON.
  - __init__(self, uid: str, data: Optional[Mapping[str, Any]] = None) -> None - Bind device UID and normalize hardware metadata dictionary.
  - ip(self) -> Optional[str] - Return configured IPv4 or Tailscale address when present.
  - info(self) -> Dict[str, str] - Return summary identity, type, and location metadata dictionary.
  - macAddress(self) -> Optional[str] - Return normalized uppercase colon-delimited MAC address if present.
  - plugs(self) -> Dict[str, str] - Return outlet index to device UID mapping for smart power strips.
  - mounts(self) -> List[Dict[str, Any]] - Return configured filesystem mount descriptors for storage assets.

### agent/lib/python/mxy/agent/hardware/HardwareRegistry.py (154 lines, 5,793 bytes | Test: OK (agent/tests/python/mxy/agent/hardware/TestHardwareRegistry.py))

- Summary: Zero-CWD hardware JSON registry loader, saver, and typed asset factory.
- WMC Imports: mxy.agent (core), mxy.core (platform)
- Class HardwareRegistry - Loads and persists hardware JSON records under METACLAW_CONFIG.
  - __init__(self, agent_root: Optional[str | Path] = None, config_dir: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> None - Bind agent root, optional explicit config directory, and env seam.
  - hardwareDir(self) -> Path - Resolve METACLAW_CONFIG hardware directory across nested/direct layouts.
  - loadRaw(self) -> Dict[str, Dict[str, Any]] - Load all valid hardware JSON records keyed by filename stem UID.
  - saveDevice(self, uid: str, data: Mapping[str, Any], create_missing: bool = False) -> Optional[Path] - Persist updated device dictionary back to its hardware JSON file.
  - buildDevice(cls, uid: str, data: Mapping[str, Any]) -> Device - Instantiate ComputeNode or base Device from a hardware record.
  - loadDevices(self) -> Dict[str, Device] - Instantiate typed Device and ComputeNode objects for all records.
  - findNode(self, host_or_uid: str) -> Optional[Device] - Match a device by UID, name, or short hostname case-insensitively.
  - mapProfileNodes(self, profile_nodes: Sequence[Mapping[str, Any]]) -> Dict[str, Dict[str, Any]] - Cross-reference profile.json nodes against static hardware JSON records.

### agent/lib/python/mxy/agent/services/HarnessComparator.py (646 lines, 26,055 bytes | Test: OK (agent/tests/python/mxy/agent/services/TestHarnessComparator.py))

- Summary: Side-by-side multi-provider harness evaluator in isolated project clones.
- WMC Imports: mxy.agent (core), mxy.core (log, platform)
- Class HarnessComparator - Runs declarative eval cases across 2..N providers in cloned sandboxes.
  - __init__(self, harness_service: Optional[HarnessService] = None, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None, cmd_runner: Optional[CmdRunner] = None, python_exe: Optional[str] = None, now_fn: Optional[Callable[[], datetime.datetime]] = None) -> None - Bind HarnessService, workspace paths, and subprocess/clock seams.
  - evalsRoot(self, project: str = 'canary') -> Path - Return declarative eval corpus directory inside project/data/evals.
  - listCases(self, project: str = 'canary') -> List[Dict[str, Any]] - Discover sorted declarative benchmark cases under data/evals.
  - loadCase(self, case_id: str, project: str = 'canary') -> Dict[str, Any] - Load case.json, prompt.md, and optional held-out contract path.
  - parseContenderSpec(cls, raw_spec: str, index: int = 1) -> Dict[str, Any] - Parse [label=]provider[:model][@effort] into a contender config.
  - stageSandbox(self, sandbox_root: Path, project: str = 'canary') -> Path - Materialize isolated sandbox_root with core link and project copy.
  - evaluateClone(self, sandbox_root: Path, case: Mapping[str, Any], timeout_sec: float = 60.0) -> Dict[str, Any] - Grade one contender sandbox across AST, unit tests, and contract.
  - runComparison(self, case_id: str = DEFAULT_CASE, contenders: Optional[Sequence[str]] = None, timeout_sec: Optional[float] = None, parallel: bool = False, cleanup: bool = False, stream: bool = True) -> Dict[str, Any] - Run case_id across 2..N contenders, score clones, and log JSONL.
  - formatComparisonTable(cls, results: Sequence[Mapping[str, Any]], max_width: int = 80) -> str - Render <= 80-column side-by-side contender comparison TextTable.
  - formatReportText(cls, report: Mapping[str, Any], max_width: int = 80) -> str - Format human-readable comparison header, table, and clone paths.

### agent/lib/python/mxy/agent/services/HarnessService.py (345 lines, 14,137 bytes | Test: OK (agent/tests/python/mxy/agent/services/TestHarnessService.py))

- Summary: Agent-level execution harness service resolving farm endpoints and secrets.
- WMC Imports: mxy.agent (core), mxy.core (harness), mxy.core (log)
- Class HarnessService - Wires mxy.core.harness to HostPaths state dotenvs and 0600 SecretStore.
  - __init__(self, agent_root: Optional[str | Path] = None, secrets_dir: Optional[str | Path] = None, home_dir: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None, endpoint: Optional[str] = None, api_key: Optional[str] = None, which_fn: Optional[Any] = None, runner: Optional[Any] = None, sdk_loader: Optional[Any] = None, http_opener: Optional[Any] = None) -> None - Bind agent root, isolated secret store, and injectable harness seams.
  - resolveFarmConfig(self) -> Dict[str, Any] - Return secret-free LiteLLM farm endpoint and credential readiness.
  - buildRunner(self) -> Any - Return cached or freshly constructed mxy.core.harness.HarnessRunner.
  - listProviders(self) -> List[Dict[str, Any]] - Return readiness rows across CLI and local-farm harness providers.
  - doctor(self) -> Dict[str, Any] - Return full provider readiness and secret-free farm diagnostics.
  - resolveTaskRequest(self, cli_args: Mapping[str, Any], stdin_text: Optional[str] = None) -> Dict[str, Any] - Merge optional --spec-file, --prompt-file, and CLI overrides.
  - runTask(self, request: Mapping[str, Any]) -> Dict[str, Any] - Execute one vendor-neutral harness request through HarnessRunner.
  - formatProvidersTable(cls, rows: Sequence[Mapping[str, Any]], max_width: int = DEFAULT_TABLE_WIDTH) -> str - Render provider readiness rows as a <= 80-column TextTable string.
  - formatDoctorText(cls, report: Mapping[str, Any], max_width: int = DEFAULT_TABLE_WIDTH) -> str - Format doctor verdict, farm summary, and provider table at <= 80 cols.

### agent/lib/python/mxy/agent/services/ServiceProbe.py (223 lines, 8,725 bytes | Test: OK (agent/tests/python/mxy/agent/services/TestServiceProbe.py))

- Summary: Provider-agnostic operational status and log probe for cluster services.
- WMC Imports: mxy.agent (core)
- Class ServiceProbe - Inspects operational status and logs for Docker or bare-metal services.
  - __init__(self, service_uid: str, provider_uid: str, is_dockerized: bool = True, agent_root: Optional[str | Path] = None, log_path: Optional[str | Path] = None, pid_path: Optional[str | Path] = None, container_name: Optional[str] = None, environ: Optional[Mapping[str, str]] = None, runner: Optional[ProbeRunner] = None) -> None - Bind service UID, provider UID, runtime mode, paths, and runner seam.
  - fromProviderSpec(cls, service_uid: str, spec: Mapping[str, Any] | str, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None, runner: Optional[ProbeRunner] = None) -> 'ServiceProbe' - Construct ServiceProbe from a profile.json provider mapping or UID.
  - resolveLogPath(self) -> Path - Return bare-metal log path under state/agent with legacy fallback.
  - resolvePidPath(self) -> Path - Return bare-metal PID path under state/agent with legacy fallback.
  - status(self) -> str - Return operational status string across Docker or bare-metal runners.
  - isRunning(self) -> bool - Return True when the underlying container or process is running.
  - logs(self, tail: int = 50) -> str - Retrieve the trailing N log lines from Docker or bare-metal log file.

### agent/lib/python/mxy/agent/taxonomy/ClusterPlanner.py (299 lines, 10,975 bytes | Test: OK (agent/tests/python/mxy/agent/taxonomy/TestClusterPlanner.py))

- Summary: Cluster plane-eviction and matrix-driven service provider assignment.
- WMC Imports: mxy.agent (core)
- Class ClusterPlanner - Reconciles cluster node planes and assigns matrix or fallback providers.
  - __init__(self, catalog: Optional[ServiceCatalog] = None, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> None - Bind ServiceCatalog instance used for plane and matrix lookups.
  - isSparkGb10(hw: Mapping[str, Any]) -> bool - Return True when node hardware identifies an NVIDIA GB10/Blackwell host.
  - reconcileProfile(self, profile: Dict[str, Any], routing_strategy: Optional[str] = None, semantic_granularity: Optional[str] = None, service_routing: Optional[Mapping[str, Any]] = None, default_order: Optional[Sequence[str]] = None) -> Dict[str, Any] - Re-evaluate providers across all existing profile nodes atomically.
  - updateCluster(self, profile: Dict[str, Any], current_hostname: str, tier: int | str, planes: Sequence[str], hardware_info: Mapping[str, Any], require_wan: bool, is_headless: bool, order_prefs: Sequence[str], service_routing: Optional[Mapping[str, Any]] = None) -> Dict[str, Any] - Reconcile cluster planes and assign service providers across all nodes.

### agent/lib/python/mxy/agent/taxonomy/DocCompiler.py (432 lines, 18,697 bytes | Test: OK (agent/tests/python/mxy/agent/taxonomy/TestDocCompiler.py))

- Summary: Zero-CWD Markdown registry generator and dark-themed HTML guide compiler.
- WMC Imports: mxy.core (platform)
- Class DocCompiler - Compiles service taxonomy Markdown registries and styled HTML guides.
  - __init__(self, catalog: Optional[ServiceCatalog] = None, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None, converter: Optional[MarkdownConverter] = None) -> None - Bind ServiceCatalog or agent_root for zero-CWD documentation builds.
  - normalizeLists(cls, raw_text: str) -> str - Indent 1-to-3-space Markdown list markers to 4 spaces for sane_lists.
  - parseAst(self, raw_text: str) -> bool - Validate Markdown text by converting it through the AST parser.
  - toHtml(self, raw_text: str, title: str = 'Generated') -> str - Render Markdown text into a standalone dark-themed HTML document.
  - compileFile(self, input_path: str | Path, write_html: bool = False, backup: bool = True, quiet: bool = False) -> Optional[Path] - Parse a Markdown file and optionally write its sibling HTML file.
  - compileCatalog(self, quiet: bool = False) -> List[Path] - Generate legacy PLANES, TIERS, SERVICES, and provider index files.

### agent/lib/python/mxy/agent/taxonomy/ServiceCatalog.py (339 lines, 12,769 bytes | Test: OK (agent/tests/python/mxy/agent/taxonomy/TestServiceCatalog.py))

- Summary: Zero-CWD service taxonomy loader, validator, destructurer, and file writer.
- WMC Imports: mxy.agent (core), mxy.core (platform)
- Class ServiceCatalog - Loads, validates, and persists modular service and plane taxonomy JSON.
  - __init__(self, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None, stream: Optional[TextIO] = None) -> None - Bind agent root, environment mapping, output stream, and mtime cache.
  - rootDir(self) -> Path - Return resolved agent repository root directory.
  - loadStructure(self, force_reload: bool = False) -> Dict[str, Any] - Reconstruct and cache tiers, planes, and services taxonomy fragments.
  - subpath(self, service: Optional[str] = None, provider: Optional[str] = None, subdir: Optional[str] = None, base: Optional[str] = None) -> Path - Resolve a service, provider, subdirectory, or file path in agent_root.
  - validate(self, emit: bool = True) -> Dict[str, Any] - Inspect loaded service taxonomy for missing required metadata fields.
  - destructure(self, struct_data: Mapping[str, Any], quiet: bool = False) -> List[Path] - Split a monolithic taxonomy mapping into modular JSON fragment files.
  - backupFile(self, file_path: str | Path, quiet: bool = False) -> Optional[Path] - Move an existing file into .versions/ with an mtime timestamp suffix.
  - saveFile(self, file_path: str | Path, content: str, backup: bool = True, quiet: bool = False) -> Path - Write UTF-8 text atomically to file_path with optional .versions backup.
