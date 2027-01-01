# agent Project Interface Index

Auto-generated interface index. Attach alongside CLI scripts or WORKSPACE_INTERFACE.md
so AI collaborators can pinpoint exact class files before requesting source.

## 1. CLI Entrypoints (bin/)

- See agent/docs/CLI.md and WORKSPACE_CLI.md for CLI flags, subcommands, and Make targets.
- Entrypoints (29): audit_conduits.py, bootstrap_farm_env.py, browser.py, cluster_exec.py, cluster_setup.py, cluster_status.py, compile_md.py, create_modelfile.py, customize.py, env_instantiate.py, fetch_arena.py, fetch_hardware_state.py, gateway-logs.py, highlight.py, litellm_test.py, magent.py, node_setup.py, openclaw_releases.py, openclaw_test.py, orchestrate.py, parse_prompts_gem.py, postgres_analysis.py, profile_ssd_clusters.py, pull_sync.py, sync_cluster.py, sysprofile.py, todo.py, verify_shutdown.py, wizard_cluster.py

## 2. Python Library Classes (lib/python/mxy/)

### agent/lib/python/mxy/agent/core/AgentCli.py (623 lines, 27,796 bytes | Test: OK (agent/tests/python/mxy/agent/core/TestAgentCli.py))

- Summary: Zero-CWD Meta(Agent) CLI coordinator unifying diagnostics and subcommands.
- WMC Imports: mxy.agent (taxonomy), mxy.agent (services)
- Class AgentCli - Orchestrates magent CLI subcommands without importlib or sys.argv drift.
  - __init__(self, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None, stream: Optional[TextIO] = None, err_stream: Optional[TextIO] = None, script_runner: Optional[ScriptRunner] = None, python_exe: Optional[str] = None) -> None - Bind agent root, environment, output streams, and subprocess seam.
  - buildParser(cls) -> argparse.ArgumentParser - Build zero-CWD top-level argument parser for magent.
  - collectDoctorReport(self) -> Dict[str, Any] - Build zero-CWD HostPaths and local readiness dictionary.
  - runDoctor(self, argv: Sequence[str]) -> int - Execute magent doctor diagnostics and emit human or JSON output.
  - buildSecretsParser(cls) -> argparse.ArgumentParser - Build argument parser for magent secrets backup and restore.
  - runSecrets(self, argv: Sequence[str]) -> int - Execute age-encrypted SecretStore backup or restore subcommands.
  - buildTopologyParser(cls) -> argparse.ArgumentParser - Build argument parser for non-interactive profile reconciliation.
  - runTopology(self, argv: Sequence[str]) -> int - Update profile.json runner routing and recompute node providers.
  - buildHarnessParser(cls) -> argparse.ArgumentParser - Build argument parser for magent harness doctor, list, run, and runcmp.
  - runHarness(self, argv: Sequence[str]) -> int - Execute magent harness doctor, list, run, or runcmp subcommands.
  - buildGuiParser(cls) -> argparse.ArgumentParser - Build argument parser for one-command SSH-tunneled OpenClaw UI launch.
  - runGui(self, argv: Sequence[str]) -> int - Delegate dual-mode OpenClaw Control UI launch to GuiLauncher.
  - dispatchScript(self, subcommand: str, forwarded: Sequence[str]) -> int - Execute a sibling agent/bin script via subprocess without sys.argv drift.
  - run(self, argv: Optional[Sequence[str]] = None) -> int - Parse argv, dispatch requested magent subcommand, and return exit code.

### agent/lib/python/mxy/agent/core/ClusterRepoPlan.py (412 lines, 16,135 bytes | Test: OK (agent/tests/python/mxy/agent/core/TestClusterRepoPlan.py))

- Summary: Zero-CWD cluster repository discovery, probe script, and OpenSSH builder.
- WMC Imports: mxy.core (platform)
- Class ClusterRepoPlan - Resolves multi-repo cluster sync targets and accept-new SSH commands.
  - __init__(self, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> None - Bind agent root and environment mapping for repo plan resolution.
  - loadRepoSpecs(self) -> List[Dict[str, str]] - Load sibling repo definitions from PROJECTS_ROOT/config/repos.json.
  - repoIds(self, include_workspace: bool = True, include_local: bool = True) -> List[str] - Return ordered repository labels with optional workspace and local.
  - sshBaseCmd(cls, user: str, ip_addr: str, ssh_key: Optional[str] = None) -> List[str] - Build non-interactive OpenSSH argv using accept-new host key check.
  - rsyncSshCmd(cls, ssh_key: Optional[str] = None) -> str - Build quoted OpenSSH transport string for rsync -e.
  - buildRsyncCmd(cls, local_cfg: Path, user: str, ip_addr: str, ssh_key: Optional[str] = None) -> List[str] - Build rsync argv syncing local METACLAW_CONFIG to a remote host.
  - localSpecs(self, include_local: bool = True) -> List[Tuple[str, Path]] - Resolve deduplicated local (label, Path) tuples for all repos.
  - remoteSpecs(self, include_local: bool = True) -> List[Tuple[str, str]] - Build remote POSIX shell REPO_DIR assignments for all repos.
  - buildGitProbeCmd(cls, label: str, dir_expr: str, mode: str = 'status', force_hard: bool = False, dry_run: bool = False, fetch_remote: bool = False) -> str - Build POSIX sh subshell inspecting or fast-forwarding one worktree.
  - buildLocalOverlayCmd(cls, dir_expr: str, mode: str = 'status', force_hard: bool = False, dry_run: bool = False, fetch_remote: bool = False, local_url: Optional[str] = None, sparse_dirs: Sequence[str] = DEFAULT_SPARSE_DIRS) -> str - Build POSIX sh subshell cloning (sparse) or syncing the local overlay.
  - buildLocalScript(self, mode: str = 'status', force_hard: bool = False, dry_run: bool = False, fetch_remote: bool = False, probe_builder: Optional[Callable[..., str]] = None, include_local: bool = True, local_url: Optional[str] = None, sparse_dirs: Sequence[str] = DEFAULT_SPARSE_DIRS) -> str - Build combined local probe/sync shell script across all repos.
  - buildRemoteScript(self, mode: str = 'status', force_hard: bool = False, dry_run: bool = False, fetch_remote: bool = False, probe_builder: Optional[Callable[..., str]] = None, include_local: bool = True, local_url: Optional[str] = None, sparse_dirs: Sequence[str] = DEFAULT_SPARSE_DIRS) -> str - Build combined remote probe/sync shell script across all repos.

### agent/lib/python/mxy/agent/core/ClusterSyncer.py (573 lines, 24,049 bytes | Test: OK (agent/tests/python/mxy/agent/core/TestClusterSyncer.py))

- Summary: Zero-CWD distributed cluster Git fast-forward sync and SHA parity gate.
- WMC Imports: mxy.core (log, platform)
- Class ClusterSyncer - Synchronizes cluster Git worktrees and verifies cross-node SHA parity.
  - __init__(self, agent_root: Optional[str | Path] = None, hostname: Optional[str] = None, home_dir: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None, runner: Optional[SubprocessRunner] = None, stream: Optional[TextIO] = None, repo_plan: Optional[ClusterRepoPlan] = None) -> None - Bind agent root, host identity, output stream, and subprocess seam.
  - resolveSshKey(self) -> Optional[str] - Return optional deployment SSH private key path when present on disk.
  - loadProfile(self, profile_path: Optional[str | Path] = None) -> Dict[str, Any] - Read and validate cluster profile dictionary from state or legacy.
  - buildGitProbeCmd(cls, label: str, dir_expr: str, mode: str = 'status', force_hard: bool = False, dry_run: bool = False, fetch_remote: bool = False) -> str - Build POSIX sh subshell inspecting or fast-forwarding one worktree.
  - parseProbeOutput(cls, node_name: str, stdout_text: str) -> List[Dict[str, Any]] - Parse MXY_SYNC structured telemetry lines from node shell stdout.
  - probeNodeRepos(self, node: Mapping[str, Any], mode: str = 'status', ssh_key: Optional[str] = None, local_cfg: Optional[Path] = None, force_hard: bool = False, dry_run: bool = False, fetch_remote: bool = False, verbose: bool = False, include_local: bool = True, local_url: Optional[str] = None, sparse_dirs: Sequence[str] = ClusterRepoPlan.DEFAULT_SPARSE_DIRS) -> Dict[str, Any] - Execute Git status or fast-forward pull across one local or remote node.
  - checkShaParity(cls, node_results: Sequence[Mapping[str, Any]], mode: str = 'status', repo_order: Optional[Sequence[str]] = None) -> Dict[str, Any] - Evaluate cross-cluster HEAD SHA parity, SSH health, and pull outcomes.
  - renderSummaryTable(cls, parity: Mapping[str, Any], title: str = 'Meta(Agent) Cluster Git Parity') -> str - Render aligned 80-column TextTable summarizing cluster repository parity.
  - syncCluster(self, profile_path: Optional[str | Path] = None, force_hard: bool = False, dry_run: bool = False, skip_config: bool = False, verbose: bool = False, local_url: Optional[str] = None, sparse_dirs: Sequence[str] = ClusterRepoPlan.DEFAULT_SPARSE_DIRS, skip_local: bool = False) -> Dict[str, Any] - Fast-forward cluster Git worktrees, rsync config, and enforce SHA parity.
  - statusCluster(self, profile_path: Optional[str | Path] = None, fetch_remote: bool = False, show_services: bool = False, verbose: bool = False, skip_local: bool = False) -> Dict[str, Any] - Verify cross-node Git SHA parity and optionally run service diagnostics.

### agent/lib/python/mxy/agent/core/EnvInstantiator.py (304 lines, 11,245 bytes | Test: OK (agent/tests/python/mxy/agent/core/TestEnvInstantiator.py))

- Summary: Zero-CWD .env template renderer backed by isolated SecretStore.
- WMC Imports: mxy.core (platform)
- Class EnvInstantiator - Renders .env files from .env.template and isolated 0600 secrets.
  - __init__(self, agent_root: Optional[str | Path] = None, secret_store: Optional[SecretStore] = None, environ: Optional[Mapping[str, str]] = None, input_fn: Optional[Callable[[str], str]] = None, keep_legacy_json: bool = False) -> None - Bind agent root, SecretStore, environment mapping, and prompt seam.
  - generatePassword(cls, length: int = 24, prefix: str = '') -> str - Generate cryptographic alphanumeric token with optional prefix.
  - resolveEnvPath(self, target_dir: Optional[str | Path] = None) -> Path - Return evacuated state/agent dotenv path for target_dir.
  - instantiateDir(self, target_dir: Optional[str | Path] = None, teardown: bool = False, verbose: bool = False, interactive: Optional[bool] = None) -> Dict[str, Any] - Render or tear down state/agent dotenv from target_dir/.env.template.
  - instantiateAll(self, teardown: bool = False, verbose: bool = False, interactive: Optional[bool] = None) -> Dict[str, Any] - Instantiate or tear down root and active service .env files.

### agent/lib/python/mxy/agent/core/FarmEnvBootstrapper.py (428 lines, 17,336 bytes | Test: OK (agent/tests/python/mxy/agent/core/TestFarmEnvBootstrapper.py))

- Summary: Zero-CWD transactional farm uv, bashrc, and workspace venv bootstrapper.
- WMC Imports: mxy.core (log, platform)
- Class FarmEnvBootstrapper - Bootstraps uv, ~/.bashrc METAXY_ROOT init, and venvs across farm nodes.
  - __init__(self, agent_root: Optional[str | Path] = None, hostname: Optional[str] = None, home_dir: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None, runner: Optional[SubprocessRunner] = None, stream: Optional[TextIO] = None) -> None - Bind agent root, host identity, output stream, and subprocess seam.
  - resolveSshKey(self) -> Optional[str] - Return optional deployment SSH private key path when present on disk.
  - loadProfile(self, profile_path: Optional[str | Path] = None) -> Dict[str, Any] - Read and validate cluster profile dictionary from state or legacy.
  - filterNodes(nodes: Sequence[Mapping[str, Any]], selected: Optional[Sequence[str]] = None) -> List[Dict[str, Any]] - Filter cluster nodes by optional case-insensitive short hostname.
  - buildRemoteScript(cls, node_name: str, apply: bool = False, metaxy_root_expr: Optional[str] = None) -> str - Build self-contained POSIX sh bootstrap script emitting MXY_BOOT.
  - parseTelemetry(cls, node_name: str, stdout_text: str) -> Optional[Dict[str, str]] - Parse trailing MXY_BOOT telemetry record from remote shell stdout.
  - bootstrapNode(self, node: Mapping[str, Any], apply: bool = False, ssh_key: Optional[str] = None, metaxy_root_expr: Optional[str] = None, verbose: bool = False) -> Dict[str, Any] - Execute dry-run audit or transactional bootstrap on one cluster node.
  - renderSummaryTable(cls, report: Mapping[str, Any], title: str = 'Meta(Agent) Farm Environment Bootstrap') -> str - Render aligned 80-column TextTable summarizing bootstrap outcomes.
  - bootstrapCluster(self, profile_path: Optional[str | Path] = None, apply: bool = False, nodes_filter: Optional[Sequence[str]] = None, metaxy_root_expr: Optional[str] = None, verbose: bool = False) -> Dict[str, Any] - Run dry-run audit or transactional bootstrap across cluster nodes.

### agent/lib/python/mxy/agent/core/HostPaths.py (376 lines, 14,592 bytes | Test: OK (agent/tests/python/mxy/agent/core/TestHostPaths.py))

- Summary: Zero-CWD path resolution across nested PROJECTS_ROOT and legacy layouts.
- Class HostPaths - Resolves zero-CWD MetaClaw umbrella, workspace, config, and state paths.
  - isNestedInProjects(cls, agent_root: str | Path) -> bool - Return True when agent_root sits under workspace/src/projects/<slug>.
  - inferAgentRoot(cls, anchor_file: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve the agent repository root from anchor_file, env, or module.
  - resolveParentDir(cls, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve METACLAW_PARENT directory across legacy and nested layouts.
  - resolveProjectsDir(cls, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve PROJECTS_ROOT containing metaxy core and sibling repositories.
  - resolveWorkspace(cls, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve METACLAW_WORKSPACE directory without symlink parent drift.
  - resolveConfigDir(cls, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve METACLAW_CONFIG directory preferring local overlays over config.
  - resolveLocalOverlayDir(cls, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve private local overlay repo preferring METAXY_ROOT/local.
  - resolveExternalDir(cls, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve EXTERNAL_DRIVE_PATH storage directory under METACLAW_PARENT.
  - resolveSecretsDir(cls, home_dir: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve isolated 0700 host secrets directory outside workspace mounts.
  - resolveStateDir(cls, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve mutable runtime state directory outside git worktrees.
  - resolveAgentStateDir(cls, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve namespaced METACLAW_PARENT/state/agent runtime directory.
  - resolveTargetStateDir(cls, target_dir: Optional[str | Path] = None, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Map agent root or provider directory to its state/agent mirror path.
  - resolveProfilePath(cls, agent_root: Optional[str | Path] = None, profile_path: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve cluster profile.json in state/agent with legacy fallback.
  - resolveAutoPwd(cls, target_dir: str | Path, explicit_default: Optional[str] = None, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> Path - Resolve AUTO_PWD template placeholders relative to parent or service dir.
  - resolveTsdbUrl(cls, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> str - Resolve VictoriaMetrics base URL from env or state dotenv files.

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

### agent/lib/python/mxy/agent/core/RunnerEnvSeeder.py (404 lines, 16,347 bytes | Test: OK (agent/tests/python/mxy/agent/core/TestRunnerEnvSeeder.py))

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

### agent/lib/python/mxy/agent/hardware/ClawDiskManager.py (572 lines, 23,741 bytes | Test: OK (agent/tests/python/mxy/agent/hardware/TestClawDiskManager.py))

- Summary: Zero-CWD ClawDisk local mount, /32 NFS export, and AutoFS mesh manager.
- WMC Imports: mxy.agent (core)
- Class ClawDiskManager - Configures local mounts, /32-scoped NFS exports, and hard AutoFS maps.
  - __init__(self, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None, registry: Optional[HardwareRegistry] = None, runner: Optional[SubprocessRunner] = None, which_fn: Optional[WhichFn] = None, os_name: Optional[str] = None, stream: Optional[TextIO] = None, net_root: str | Path = '/sys/class/net', ismount_fn: Optional[IsMountFn] = None, stat_uid_fn: Optional[StatUidFn] = None) -> None - Bind agent root, hardware registry, and injectable host seams.
  - loadProfileIps(self, profile_path: Optional[str | Path] = None) -> Dict[str, str] - Load lowercase hostname-to-IPv4 mapping from cluster profile.json.
  - detectDacIface(self) -> Optional[str] - Locate a Mellanox ConnectX or >=100Gbps point-to-point NIC.
  - scanLsblkUuids(self) -> Tuple[Set[str], Dict[str, str]] - Return attached block-device UUID set and uppercase UUID->/dev map.
  - resolveExportPaths(cls, uid: str, local_mounts: Sequence[Mapping[str, Any]], shared_subdirs: Optional[Sequence[str]] = None) -> List[str] - Return deduplicated safe NFS export paths excluding /home/metaclaw.
  - buildExportsLines(cls, export_paths: Sequence[str], allowed_ips: Sequence[str]) -> List[str] - Render /etc/exports lines scoped strictly to /32 peer IPv4 hosts.
  - mountDrive(self, mount_cfg: Mapping[str, Any], uuid_to_dev: Mapping[str, str]) -> bool - Mount one local drive without recursive chmod 0777 or chown -R.
  - applyNfsExports(self, export_lines: Sequence[str]) -> bool - Install /etc/exports.d/metaclaw.exports and reload via exportfs -ra.
  - buildAutofsLines(self, my_device: Device, all_devices: Mapping[str, Device], attached_uuids: Set[str], profile_ips: Mapping[str, str], shared_subdirs: Optional[Sequence[str]] = None) -> List[str] - Build hard NFSv4 AutoFS direct-map entries for shared subdirs and SSDs.
  - setupNode(self, my_uid: str, shared_subdirs: Optional[Sequence[str]] = None) -> Dict[str, Any] - Execute full ClawDisk mount, /32 NFS export, and AutoFS setup.

### agent/lib/python/mxy/agent/hardware/ComputeNode.py (257 lines, 10,139 bytes | Test: OK (agent/tests/python/mxy/agent/hardware/TestComputeNode.py))

- Summary: Compute host asset model with injectable OS, GPU, storage, and USB probes.
- Class ComputeNode(Device) - Host machine providing CPU, GPU, unified memory, and local storage.
  - __init__(self, uid: str, data: Optional[Mapping[str, Any]] = None, runner: Optional[ProbeRunner] = None, disk_usage_fn: Optional[DiskUsageFn] = None) -> None - Bind compute node record and optional subprocess/filesystem seams.
  - cpus(self) -> Optional[int] - Return logical CPU count from live telemetry or static processing map.
  - hardwareSpecs(self) -> Dict[str, Any] - Return processing, VRAM, and memory bandwidth specifications.
  - updateData(self, hostname: Optional[str] = None, os_name: Optional[str] = None, arch: Optional[str] = None, ram_bytes: Optional[int] = None) -> Dict[str, Any] - Refresh live OS, memory, storage, Tailscale, GPU, mount, and USB data.

### agent/lib/python/mxy/agent/hardware/ConduitAuditor.py (628 lines, 27,058 bytes | Test: OK (agent/tests/python/mxy/agent/hardware/TestConduitAuditor.py))

- Summary: Zero-CWD 3-segment farm conduit classifier, cluster orchestrator, and renderer.
- WMC Imports: mxy.agent (core), mxy.core (log)
- Class ConduitAuditor - Assembles 3-segment conduit telemetry rows and renders TextTable audits.
  - __init__(self, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None, prober: Optional[ConduitProber] = None, registry: Optional[HardwareRegistry] = None, hostname: Optional[str] = None, home_dir: Optional[str | Path] = None) -> None - Bind agent root, prober, hardware registry, and host identity seams.
  - emitProgress(stream: Optional[Any], label: str, elapsed_s: float) -> None - Write one TERM=dumb-safe progress line with elapsed seconds.
  - formatNegotiated(speed_mbps: Optional[int], kind: str = 'net', mtu: Optional[int] = None) -> str - Format physical-layer negotiated link speed for 10-char table cells.
  - formatUsbTier(speed_mbps: Optional[int]) -> str - Format a USB bus/device Mb/s capability as a compact tier tag.
  - resolveTheoreticalMbs(kind: str, spec: Mapping[str, Any]) -> float - Compute theoretical decimal MB/s (1e6 B/s) from hardware specs.
  - classifyConduit(actual_mbs: Optional[float], theo_mbs: float, neg_mbps: Optional[int] = None, mtu: Optional[int] = None, end_a_mbs: Optional[float] = None, end_b_mbs: Optional[float] = None) -> str - Classify conduit health across 3-segment caps, PHY/USB speed, and MTU.
  - makeRow(conduit: str, path: str, end_a_desc: str, end_a_mbs: float, cable_desc: str, cable_mbs: float, end_b_desc: str, end_b_mbs: float, negotiated: str, neg_mbs: Optional[float], actual_mbs: Optional[float], method: str, status: str) -> Dict[str, Any] - Construct a normalized 3-segment conduit row dictionary.
  - collectClusterRows(self, sample_mb: int = 256, skip_disk: bool = False, skip_net: bool = False, skip_wan: bool = False, local_only: bool = False, wan_mbps: int = 1000, details: bool = False, pstream: Optional[Any] = None) -> List[Dict[str, Any]] - Assemble 3-segment DAC, switch, router, WAN, USB hub, and SSD rows.
  - renderConduitTable(cls, rows: Sequence[Mapping[str, Any]], details: bool = False) -> str - Render 80-col compact or 160-col 3-segment TextTable audit.

### agent/lib/python/mxy/agent/hardware/ConduitProber.py (571 lines, 22,964 bytes | Test: OK (agent/tests/python/mxy/agent/hardware/TestConduitProber.py))

- Summary: Zero-CWD hardware conduit prober for NICs, RoCEv2, USB, NVMe, and peer links.
- Class ConduitProber - Probes local NICs, USB trees, block reads, WAN, and accept-new SSH peers.
  - __init__(self, runner: Optional[SubprocessRunner] = None, popen_fn: Optional[PopenFactory] = None, url_opener: Optional[UrlOpener] = None, sleep_fn: Optional[SleepFn] = None, net_root: str | Path = '/sys/class/net', ib_root: str | Path = '/sys/class/infiniband', usb_root: str | Path = '/sys/bus/usb/devices', block_root: str | Path = '/sys/class/block') -> None - Bind subprocess, HTTP, sleep, and Linux sysfs root seams.
  - sshCmd(self, ip: str, user: str, key: Optional[str], remote_sh: str) -> subprocess.CompletedProcess[str] - Run a non-TTY remote shell command via native accept-new OpenSSH.
  - inspectUsbAncestry(cls, sys_block_dir: Path) -> Tuple[Optional[int], bool, Optional[int], Optional[int]] - Return (neg_mbps, via_hub, host_port_mbps, hub_mbps) from sysfs.
  - probeLocalUsbHubs(self, usb_root: Optional[Path] = None) -> List[Dict[str, Any]] - Discover external USB hubs, collapsing USB2/USB3 companion nodes.
  - resolveRoceEndpoint(self, iface: str, ips: Sequence[str], net_root: Optional[Path] = None, ib_root: Optional[Path] = None) -> Optional[Dict[str, Any]] - Map an IPv4 NIC to its active RoCEv2 InfiniBand HCA and GID index.
  - measureBlockReadMbs(self, dev_path: str, sample_mb: int, workers: int = 1) -> Optional[float] - Measure uncached sequential read MB/s via 1..N direct dd workers.
  - probeLocalNics(self) -> Tuple[List[Dict[str, Any]], Optional[Dict[str, str]]] - Inspect IPv4-addressed Linux NICs, RoCEv2 GIDs, and default gateway.
  - probeLocalStorage(self, sample_mb: int, skip_bench: bool = False, details: bool = False) -> List[Dict[str, Any]] - Inspect local NVMe/LVM and USB mounts, port ceilings, and direct MB/s.
  - measureGatewayRttMs(self, gw_ip: str) -> Optional[float] - Measure default gateway ICMP round-trip time in milliseconds.
  - measureWanDownMbs(self, sample_mb: int = 32, details: bool = False) -> Tuple[Optional[float], str] - Measure Router-to-Internet downlink MB/s (multi-stream under details).
  - measurePeerNetworkMbs(self, src_ip: Optional[str], dst_bind_ip: str, dst_ssh_ip: str, user: str, key: Optional[str], streams: int = 4, duration: int = 2, roce_src: Optional[Mapping[str, Any]] = None, roce_dst: Optional[Mapping[str, Any]] = None) -> Tuple[Optional[float], str] - Benchmark peer link via RoCEv2 ib_write_bw, iperf3, or Python TCP.
  - probeLocalPayload(self, sample_mb: int, skip_disk: bool = False, details: bool = False) -> Dict[str, Any] - Collect complete local NIC, gateway, USB hub, and storage telemetry.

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

### agent/lib/python/mxy/agent/hardware/KasaTelemetry.py (303 lines, 12,462 bytes | Test: OK (agent/tests/python/mxy/agent/hardware/TestKasaTelemetry.py))

- Summary: Zero-CWD Kasa HS300 power strip and host metadata exporter for Telegraf.
- WMC Imports: mxy.agent (core)
- Class _FallbackDeviceType - Fallback Kasa DeviceType enum stub when python-kasa is uninstalled.
- Class _FallbackModule - Fallback Kasa Module enum stub when python-kasa is uninstalled.
- Class _FallbackDiscover - Fallback Kasa Discover stub allowing offline unit-test mocking.
  - async discover(*_args: Any, **_kwargs: Any) -> Dict[str, Any] - Raise RuntimeError if live broadcast discovery runs without kasa.
  - async discover_single(*_args: Any, **_kwargs: Any) -> Any - Raise RuntimeError if live single-host discovery runs without kasa.
- Class KasaTelemetry - Polls Kasa HS300 strips on the control plane and emits Influx lines.
  - __init__(self, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None, registry: Optional[HardwareRegistry] = None, hostname: Optional[str] = None, hostfs_root: str | Path = '/hostfs', arp_paths: Optional[Sequence[str | Path]] = None, discover_cls: Optional[Any] = None, device_type_cls: Optional[Any] = None, module_cls: Optional[Any] = None, stream: Optional[TextIO] = None, err_stream: Optional[TextIO] = None) -> None - Bind agent root, hardware registry, Kasa SDK, and host seams.
  - buildRegistry(self) -> HardwareRegistry - Resolve HardwareRegistry across native host and /hostfs paths.
  - loadRawDevices(self) -> Dict[str, Dict[str, Any]] - Load raw hardware JSON records from METACLAW_CONFIG or /hostfs.
  - saveDevice(self, uid: str, data: Mapping[str, Any]) -> Optional[Path] - Persist an updated device record back to HardwareRegistry.
  - emitHardwareMetadata(self, devices: Mapping[str, Any]) -> List[str] - Emit host_metadata active=1i lines for purchased compute nodes.
  - isControlPlane(self, profile_path: Optional[str | Path] = None) -> bool - Return True only when profile.json assigns control plane to this host.
  - findIpInArpTable(self, target_mac: str) -> Optional[str] - Look up an IPv4 address in Linux ARP tables by normalized MAC.
  - async sweepSubnet(self, subnet_prefix: str = '10.0.0.') -> Dict[str, Any] - Run bounded concurrent /24 unicast discovery for Kasa power strips.
  - async discoverStrips(self, devices: Mapping[str, Any]) -> Dict[str, Any] - Resolve Kasa strips via ARP cache, static IP, broadcast, and sweep.
  - async exportMetrics(self) -> List[str] - Poll Kasa HS300 strips on control plane and emit Influx power lines.

### agent/lib/python/mxy/agent/services/DiaryRouteGuard.py (227 lines, 7,960 bytes | Test: OK (agent/tests/python/mxy/agent/services/TestDiaryRouteGuard.py))

- Summary: Fail-closed local-farm LiteLLM proxy route guard for private diary sessions.
- WMC Imports: mxy.agent (core)
- Class DiaryRouteGuard - Resolves local-farm litellm-proxy routes and blocks cloud endpoints/models.
  - __init__(self, agent_root: Optional[str | Path] = None, *, environ: Optional[Mapping[str, str]] = None) -> None - Bind zero-CWD HostPaths anchor and optional environment mapping.
  - isLocalHost(cls, host: str) -> bool - Return True strictly for loopback, RFC1918 LAN, or Tailscale hosts.
  - isCloudModel(cls, model: str) -> bool - Return True when model slug maps to a hosted cloud LLM provider.
  - validateEndpoint(cls, url: str, *, allow_cloud: bool = False) -> Dict[str, Any] - Validate proxy URL and fail closed on non-LAN destinations.
  - validateModel(cls, model: str, *, allow_cloud: bool = False) -> Dict[str, Any] - Validate model route and fail closed on cloud upstream prefixes.
  - resolveLocalProxyUrl(self, explicit_url: Optional[str] = None, *, allow_cloud: bool = False) -> str - Resolve local-farm litellm-proxy /v1 URL via HostPaths and validate.
  - guardRoute(self, model: str, *, explicit_url: Optional[str] = None, allow_cloud: bool = False) -> Dict[str, Any] - Resolve and validate both local proxy URL and model route atomically.

### agent/lib/python/mxy/agent/services/GatewayConfigPatcher.py (606 lines, 23,621 bytes | Test: OK (agent/tests/python/mxy/agent/services/TestGatewayConfigPatcher.py))

- Summary: Zero-CWD OpenClaw gateway config, plugin, and scratch state patcher.
- WMC Imports: mxy.agent (core)
- Class GatewayConfigPatcher - Patches OpenClaw state config, evacuated plugins, and agent scratch.
  - __init__(self, agent_root: Optional[str | Path] = None, secret_store: Optional[core.SecretStore] = None, environ: Optional[Mapping[str, str]] = None, tailscale_runner: Optional[TailscaleRunner] = None) -> None - Bind agent root, SecretStore, environment, and subprocess seam.
  - resolveAgentTools(cls, raw_tools: Any, enabled_plugins: Sequence[str] = ('searxng',)) -> tuple[Dict[str, Any], List[str]] - Map YAML tools to callable OpenClaw IDs or minimal profile.
  - resolveGatewayToken(cls, settings: Mapping[str, str]) -> str - Validate dedicated OPENCLAW_GATEWAY_TOKEN or raise ValueError.
  - loadRuntimeSettings(self) -> Dict[str, str] - Merge process environment, evacuated state dotenvs, and secrets.
  - resolveRoutingProfile(self) -> tuple[str, str] - Return active OpenClaw plugin strategy and semantic granularity.
  - provisionPlugin(self, strategy: str, config_dir: Path) -> Path - Install routing hook strictly under state config_dir/extensions.
  - applyBaselineConfig(self, data: MutableMapping[str, Any], settings: Mapping[str, str]) -> None - Configure gateway auth, TLS policy, plugins, and LiteLLM proxy.
  - discoverAgents(self, data: MutableMapping[str, Any], workspace_dir: Path, plugin_dir: Path, litellm_state_dir: Path, scratch_dir: Path, granularity: str = 'flat') -> int - Populate agents.list, evacuated scratch dirs, routing_meta, and YAML.
  - scrubLegacyPluginPaths(cls, data: MutableMapping[str, Any], settings: Mapping[str, str]) -> None - Remove obsolete openclaw.config.js load paths from plugins.load.
  - patch(self, config_dir: Optional[str | Path] = None) -> Dict[str, Any] - Patch evacuated OpenClaw config, state plugins, and scratch dirs.

### agent/lib/python/mxy/agent/services/GuiLauncher.py (338 lines, 13,408 bytes | Test: OK (agent/tests/python/mxy/agent/services/TestGuiLauncher.py))

- Summary: Dual-mode OpenClaw Control UI launcher with Tier-2 farm tunnel fallback.
- WMC Imports: mxy.agent (core)
- Class GuiLauncher - Resolves local vs. farm control hosts, tokens, and SSH tunnels for GUI.
  - __init__(self, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None, secrets_dir: Optional[str | Path] = None, script_runner: Optional[ScriptRunner] = None, port_probe: Optional[PortProbe] = None, browser_opener: Optional[BrowserOpener] = None, hostname_fn: Optional[HostnameFn] = None) -> None - Bind agent root, secret store, and injectable network/UI seams.
  - isLoopbackOpen(port: int) -> bool - Return True when 127.0.0.1:port accepts a TCP connection.
  - resolveTarget(self, explicit_host: Optional[str] = None, force_farm: bool = False, force_local: bool = False) -> Tuple[str, bool, str] - Resolve (host_ip, is_local, source) honoring --farm, --local, and Tier-0.
  - resolveToken(self, host_ip: str, is_local: bool, ssh_user: str = DEFAULT_SSH_USER) -> str - Read OPENCLAW_GATEWAY_TOKEN locally or from remote control over SSH.
  - ensureTunnel(self, host_ip: str, ssh_user: str = DEFAULT_SSH_USER, remote_port: int = DEFAULT_PORT) -> Tuple[int, bool] - Ensure SSH loopback forward, falling back to 18790 when 18789 is busy.
  - launch(self, explicit_host: Optional[str] = None, ssh_user: str = DEFAULT_SSH_USER, port: int = DEFAULT_PORT, force_farm: bool = False, force_local: bool = False, no_open: bool = False) -> Dict[str, Any] - Resolve host, fetch token, establish optional SSH tunnel, and open UI.

### agent/lib/python/mxy/agent/services/HarnessComparator.py (695 lines, 28,194 bytes | Test: OK (agent/tests/python/mxy/agent/services/TestHarnessComparator.py))

- Summary: Side-by-side multi-provider harness evaluator in isolated project clones.
- WMC Imports: mxy.agent (core), mxy.core (log, platform)
- Class HarnessComparator - Runs declarative eval cases across 2..N providers in cloned sandboxes.
  - __init__(self, harness_service: Optional[HarnessService] = None, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None, cmd_runner: Optional[CmdRunner] = None, python_exe: Optional[str] = None, now_fn: Optional[Callable[[], datetime.datetime]] = None, err_stream: Optional[Any] = None) -> None - Bind HarnessService, workspace paths, and subprocess/clock seams.
  - evalsRoot(self, project: str = 'canary') -> Path - Return declarative eval corpus directory inside project/data/evals.
  - listCases(self, project: str = 'canary') -> List[Dict[str, Any]] - Discover sorted declarative benchmark cases under data/evals.
  - loadCase(self, case_id: str, project: str = 'canary') -> Dict[str, Any] - Load case.json, prompt.md, and optional held-out contract path.
  - parseContenderSpec(cls, raw_spec: str, index: int = 1) -> Dict[str, Any] - Parse [label=]provider[:model][@effort] into a contender config.
  - stageSandbox(self, sandbox_root: Path, project: str = 'canary') -> Path - Materialize isolated sandbox_root with core/.venv links and project copy.
  - evaluateClone(self, sandbox_root: Path, case: Mapping[str, Any], timeout_sec: float = 60.0) -> Dict[str, Any] - Grade one contender sandbox across AST, unit tests, and contract.
  - runComparison(self, case_id: str = DEFAULT_CASE, contenders: Optional[Sequence[str]] = None, timeout_sec: Optional[float] = None, parallel: bool = False, cleanup: bool = False, stream: bool = True, skip_missing: bool = False) -> Dict[str, Any] - Run case_id across 2..N contenders, score clones, and log JSONL.
  - formatComparisonTable(cls, results: Sequence[Mapping[str, Any]], max_width: int = 80) -> str - Render <= 80-column side-by-side contender comparison TextTable.
  - formatReportText(cls, report: Mapping[str, Any], max_width: int = 80) -> str - Format human-readable comparison header, table, and clone paths.

### agent/lib/python/mxy/agent/services/HarnessService.py (505 lines, 20,915 bytes | Test: OK (agent/tests/python/mxy/agent/services/TestHarnessService.py))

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

### agent/lib/python/mxy/agent/services/LitellmRuntimePatcher.py (655 lines, 25,777 bytes | Test: OK (agent/tests/python/mxy/agent/services/TestLitellmRuntimePatcher.py))

- Summary: Zero-side-effect LiteLLM cost-map, compute expansion, and tool hook patcher.
- Class LitellmRuntimePatcher - Provides deterministic LiteLLM proxy patches with zero import side effects.
  - chunkedEncodeQueries(cls, encoder: Any, docs: Sequence[str], environ: Optional[Mapping[str, str]] = None, **kwargs: Any) -> List[Any] - Encode router utterances in bounded <=100-item embedding batches.
  - extractDeclaredTools(cls, data: Mapping[str, Any]) -> Set[str] - Extract active function tool names declared on the request.
  - parseToolPayload(cls, content: Any, declared_tools: Set[str]) -> Optional[Tuple[str, str]] - Parse stringified JSON tool call strictly matching declared_tools.
  - coerceToolCallResponse(cls, data: Mapping[str, Any], response: Any, tool_call_cls: Optional[Any] = None, function_cls: Optional[Any] = None) -> Any - Transform stringified JSON into tool_calls when declared in request.
  - buildInterceptorClass(cls, base_cls: type = object, tool_call_cls: Optional[Any] = None, function_cls: Optional[Any] = None) -> type - Construct a CustomLogger subclass delegating tool-call coercion.
  - expandComputeDeployments(cls, cfg: Mapping[str, Any], environ: Mapping[str, str]) -> Dict[str, Any] - Expand asymmetric tier runner URLs and sanitize provider params.
  - buildLocalTierCostEntries(cls, environ: Mapping[str, str]) -> Dict[str, Dict[str, Any]] - Build zero-cost local tier entries and active runner metadata.
  - buildFilteredCostMap(cls, raw_map: Optional[Mapping[str, Any]] = None, environ: Optional[Mapping[str, str]] = None, max_bytes: int = MAX_COST_MAP_BYTES) -> Dict[str, Dict[str, Any]] - Filter LiteLLM backup pricing below 500 KB with local zero-cost tiers.
  - writeFilteredCostMap(cls, output_path: str | Path, environ: Optional[Mapping[str, str]] = None, raw_map: Optional[Mapping[str, Any]] = None, max_bytes: int = MAX_COST_MAP_BYTES) -> Path - Compile and persist deterministic <500 KB model_cost_map.json.
  - applyFilteredCostMap(cls, environ: Mapping[str, str], litellm_mod: Optional[Any] = None, cost_map_cls: Optional[Any] = None, invalidate_fn: Optional[Callable[[], Any]] = None) -> Dict[str, Dict[str, Any]] - Bind filtered cost map into litellm.model_cost and reload hooks.
  - prepareRuntimeArgs(cls, argv: Sequence[str], environ: Mapping[str, str], runtime_cfg_path: str | Path = '/tmp/litellm_runtime_config.yaml') -> List[str] - Handle --write-cost-map CLI or write expanded runtime proxy config.
  - installRuntimeHooks(cls, environ: Mapping[str, str], litellm_mod: Optional[Any] = None, encoder_cls: Optional[Any] = None, logger_base: type = object, tool_call_cls: Optional[Any] = None, function_cls: Optional[Any] = None, cost_map_cls: Optional[Any] = None, invalidate_fn: Optional[Callable[[], Any]] = None) -> Dict[str, Any] - Explicitly attach chunked encoder, cost map, local models, and hook.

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

### agent/lib/python/mxy/agent/services/VllmPuller.py (613 lines, 23,467 bytes | Test: OK (agent/tests/python/mxy/agent/services/TestVllmPuller.py))

- Summary: Zero-CWD Docker layer and Hugging Face shard puller for distributed vLLM.
- WMC Imports: mxy.agent (core)
- Class _UnixDockerConnection(http.client.HTTPConnection) - HTTPConnection speaking over the local /var/run/docker.sock UNIX socket.
  - __init__(self, sock_path: str = '/var/run/docker.sock', timeout: int = 3600) -> None - Bind UNIX domain socket path and stream timeout.
  - connect(self) -> None - Open AF_UNIX stream connection to the local Docker daemon.
- Class _CrossHostAuthRedirect(urllib.request.HTTPRedirectHandler) - Strip Authorization headers when Hugging Face redirects to S3/CDN hosts.
  - redirect_request(self, req, fp, code, msg, headers, newurl) - Build redirected request without leaking HF Bearer tokens to CDN.
- Class VllmPuller - Stages vLLM Docker images and Hugging Face shards with peer sync.
  - __init__(self, agent_root: Optional[Path] = None, environ: Optional[Mapping[str, str]] = None, stream: Optional[Any] = None) -> None - Initialize puller anchored to agent_root with optional env/stream.
  - formatBytes(num_bytes: float) -> str - Format a raw byte count into human-readable KB, MB, or GB units.
  - formatEta(seconds: float) -> str - Format remaining seconds into compact h/m/s ETA notation.
  - parseImageRef(image_ref: str) -> Tuple[str, str] - Split a Docker image reference into repository and tag components.
  - loadConfig(self) -> Dict[str, str] - Merge process env, state/agent dotenvs, and vLLM SecretStore.
  - formatShellEnv(cls, cfg: Mapping[str, str]) -> str - Emit POSIX sh export statements with shell-quoted values.
  - parseDockerEvent(cls, evt: Mapping[str, Any], layers: Dict[str, Dict[str, Any]], now: float) -> Optional[str] - Update per-layer byte state from a Docker JSON event.
  - pullDockerImage(self, image_ref: str, sock_path: str = '/var/run/docker.sock', log_interval: float = 3.0) -> None - Pull image_ref via Docker socket API with per-layer throughput logs.
  - discoverPeerRoots(cls, cluster_root: Path = Path('/mnt/cluster')) -> List[Path] - Discover peer hub_local shard roots under /mnt/cluster/ext first.
  - copyFromPeerCache(self, repo_id: str, dest_dir: Path, peer_roots: Sequence[Path], log_interval: float = 2.0) -> bool - Mirror a completed peer snapshot over ClawDisk with MB/s logs.
  - fetchHfManifest(self, repo_id: str, token: str = '') -> Tuple[str, List[Tuple[str, int]]] - Fetch commit SHA and per-file byte sizes from Hugging Face Hub API.
  - pullHfModel(self, repo_id: str, hf_root: Path, token: str = '', peer_roots: Optional[Sequence[Path]] = None, log_interval: float = 3.0) -> Path - Stage repo_id under hf_root/hub_local via local, peer, or WAN.
  - stageAll(self, image_only: bool = False, models_only: bool = False, interval: float = 3.0) -> int - Stage configured vLLM container image and Hugging Face shards.

### agent/lib/python/mxy/agent/taxonomy/ClusterPlanner.py (305 lines, 11,203 bytes | Test: OK (agent/tests/python/mxy/agent/taxonomy/TestClusterPlanner.py))

- Summary: Cluster plane-eviction and matrix-driven service provider assignment.
- WMC Imports: mxy.agent (core)
- Class ClusterPlanner - Reconciles cluster node planes and assigns matrix or fallback providers.
  - __init__(self, catalog: Optional[ServiceCatalog] = None, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None) -> None - Bind ServiceCatalog instance used for plane and matrix lookups.
  - isSparkGb10(hw: Mapping[str, Any]) -> bool - Return True when node hardware identifies an NVIDIA GB10/Blackwell host.
  - reconcileProfile(self, profile: Dict[str, Any], routing_strategy: Optional[str] = None, semantic_granularity: Optional[str] = None, service_routing: Optional[Mapping[str, Any]] = None, default_order: Optional[Sequence[str]] = None) -> Dict[str, Any] - Re-evaluate providers across all existing profile nodes atomically.
  - updateCluster(self, profile: Dict[str, Any], current_hostname: str, tier: int | str, planes: Sequence[str], hardware_info: Mapping[str, Any], require_wan: bool, is_headless: bool, order_prefs: Sequence[str], service_routing: Optional[Mapping[str, Any]] = None) -> Dict[str, Any] - Reconcile cluster planes and assign service providers across all nodes.

### agent/lib/python/mxy/agent/taxonomy/DocCompiler.py (438 lines, 18,975 bytes | Test: OK (agent/tests/python/mxy/agent/taxonomy/TestDocCompiler.py))

- Summary: Zero-CWD Markdown registry generator and dark-themed HTML guide compiler.
- WMC Imports: mxy.agent (core), mxy.core (platform)
- Class DocCompiler - Compiles service taxonomy Markdown registries and styled HTML guides.
  - __init__(self, catalog: Optional[ServiceCatalog] = None, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None, converter: Optional[MarkdownConverter] = None) -> None - Bind ServiceCatalog or agent_root for zero-CWD documentation builds.
  - normalizeLists(cls, raw_text: str) -> str - Indent 1-to-3-space Markdown list markers to 4 spaces for sane_lists.
  - parseAst(self, raw_text: str) -> bool - Validate Markdown text by converting it through the AST parser.
  - toHtml(self, raw_text: str, title: str = 'Generated') -> str - Render Markdown text into a standalone dark-themed HTML document.
  - compileFile(self, input_path: str | Path, write_html: bool = False, backup: bool = True, quiet: bool = False) -> Optional[Path] - Parse a Markdown file and optionally write its sibling HTML file.
  - compileCatalog(self, quiet: bool = False) -> List[Path] - Generate PLANES, TIERS, SERVICES, and index files in state/agent/.

### agent/lib/python/mxy/agent/taxonomy/ServiceCatalog.py (342 lines, 12,879 bytes | Test: OK (agent/tests/python/mxy/agent/taxonomy/TestServiceCatalog.py))

- Summary: Zero-CWD service taxonomy loader, validator, destructurer, and file writer.
- WMC Imports: mxy.agent (core), mxy.core (platform)
- Class ServiceCatalog - Loads, validates, and persists modular service and plane taxonomy JSON.
  - __init__(self, agent_root: Optional[str | Path] = None, environ: Optional[Mapping[str, str]] = None, stream: Optional[TextIO] = None) -> None - Bind agent root, environment mapping, output stream, and mtime cache.
  - rootDir(self) -> Path - Return resolved agent repository root directory.
  - loadStructure(self, force_reload: bool = False) -> Dict[str, Any] - Reconstruct and cache tiers, planes, and services taxonomy fragments.
  - subpath(self, service: Optional[str] = None, provider: Optional[str] = None, subdir: Optional[str] = None, base: Optional[str] = None) -> Path - Resolve a service, provider, subdirectory, or file path in agent_root.
  - validate(self, emit: bool = True) -> Dict[str, Any] - Inspect loaded service taxonomy for missing required metadata fields.
  - destructure(self, struct_data: Mapping[str, Any], quiet: bool = False) -> List[Path] - Split a monolithic taxonomy mapping into modular JSON fragment files.
  - backupFile(self, file_path: str | Path, quiet: bool = False) -> Optional[Path] - Move an existing file into state/agent/.versions/ with mtime suffix.
  - saveFile(self, file_path: str | Path, content: str, backup: bool = True, quiet: bool = False) -> Path - Write UTF-8 text atomically to file_path with optional .versions backup.
