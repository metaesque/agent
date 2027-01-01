# WORKSPACE INVENTORY: projects
Scope: agent | Listed Files: 364 (1.48M)

## agent (6 files, 41.7K)
- .gitignore | 775B 59L
- LICENSE | 10.5K 190L
- Makefile | 25.9K 585L
- project.json | 253B 13L | json:dict(schema_version,name,version,+5)
- README.md | 4.2K 89L
- requirements.txt | 118B 5L

## agent/bin (35 files, 163.7K)
- .gitignore | 13B 1L
- audit_conduits.py | 4.9K 147L | cli; fn:emitProgress,formatNegotiated,classifyConduit,+4
- bootstrap_farm_env.py | 2.6K 84L | cli; fn:buildParser,main
- browser.py | 6.4K 177L | cli; fn:is_browser_running,kill_browser_on_port,get_system_chrome,+1
- cluster_exec.py | 3.6K 108L | cli; fn:isDumbTerminal,buildParser,main
- cluster_setup.py | 19.7K 520L | cli; fn:get_local_ip,is_tailscale_active,get_local_tailscale_ip,+8
- cluster_status.py | 2.1K 67L | cli; fn:buildParser,main
- compare_config.sh | 1.6K 51L
- compile_md.py | 3.4K 108L | cli; fn:buildParser,resolveInputPath,main
- create_modelfile.py | 4.7K 149L | cli; fn:buildParser,buildModelfile,main
- customize.py | 5.5K 144L | cli; fn:promptRoutingStrategy,promptHostPaths,buildParser,+1
- env_instantiate.py | 6.0K 201L | cli; fn:buildParser,main
- fetch_arena.py | 3.3K 90L | cli; fn:buildParser,fetchLeaderboard,main
- fetch_hardware_state.py | 3.6K 106L | cli; fn:getSshKey,buildParser,main
- gateway-logs.py | 2.9K 91L | cli; fn:buildParser,main
- highlight.py | 1.4K 49L | cli; fn:buildParser,main
- install_docker.sh | 3.5K 84L
- litellm_test.py | 9.2K 301L | cli; fn:loadDotenvFile,loadProxyEnv,buildParser,+2
- magent.py | 2.8K 94L | cli; fn:buildParser,runDoctor,runSecrets,+4
- Makefile | 1.5K 33L
- node_setup.py | 2.0K 60L | cli; fn:main
- openclaw_releases.py | 10.0K 294L | cli; fn:cleanBulletText,isRelevantChange,extractSections,+5
- openclaw_test.py | 6.1K 176L | cli; fn:loadLocalEnv,resolveTestPrompt,buildParser,+1
- orchestrate.py | 1.8K 58L | cli; fn:buildParser,main
- parse_prompts_gem.py | 5.8K 178L | cli; fn:buildParser,formatTimestamp,resolveSessionDir,+1
- postgres_analysis.py | 6.5K 194L | cli; fn:buildParser,main
- profile_ssd_clusters.py | 3.3K 96L | cli; fn:buildParser,buildTree,main
- pull_sync.py | 3.0K 94L | cli; fn:buildParser,main
- requirements.txt | 236B 19L
- setup_plane.sh | 7.2K 170L
- sync_cluster.py | 4.2K 140L | cli; fn:getLocalIp,buildParser,main
- sysprofile.py | 13.9K 432L | cli; fn:platform_details,main
- todo.py | 1.4K 48L | cli; fn:main
- verify_shutdown.py | 2.9K 92L | cli; fn:buildParser,main
- wizard_cluster.py | 6.5K 189L | cli; fn:buildParser,getRequiredSshKey,buildSshCmd,+2

## agent/bin/demos (1 files, 5.9K)
- competitor_research.py | 5.9K 141L | cli; fn:demo_searcher,demo_fetcher,demo_browser

## agent/docs (10 files, 148.3K)
- AGENTS.md | 4.8K 71L
- AUDIT_ARGON_P0.md | 7.7K 119L
- CHANGELOG.md | 15.1K 323L
- CLI.md | 15.4K 325L
- CORE.files | 1.2K bin
- DECISIONS.md | 20.7K 357L
- DESIGN.md | 13.5K 204L
- IMPLEMENTATION.md | 13.2K 226L
- INTERFACE.md | 56.4K 425L
- Makefile | 260B 12L

## agent/features (2 files, 4.1K)
- DECISIONS.md | 2.1K 36L
- DESIGN.md | 2.0K 23L

## agent/features/clawdisk/bin (2 files, 7.1K)
- clawdisk_setup.py | 1.1K 36L | cli; fn:setup_clawdisk
- scandisk.py | 6.0K 164L | cli; cls:ScanTimeout(0m); fn:get_dir_size,find_large_directories,main

## agent/features/clawdisk/docs (2 files, 5.8K)
- DECISIONS.md | 3.4K 36L
- DESIGN.md | 2.3K 30L

## agent/features/kasa/assets/collectors/telegraf (1 files, 1012B)
- kasa.conf | 1012B 32L

## agent/features/kasa/assets/visualizers/grafana/dashboards (1 files, 242B)
- dashboards.yaml | 242B 12L

## agent/features/kasa/assets/visualizers/grafana/dashboards/kasa (1 files, 17.5K)
- dashboard.json | 17.5K 748L | json:dict(__elements,__requires,annotations,+18)

## agent/features/kasa/assets/visualizers/grafana/datasources (1 files, 207B)
- datasources.yaml | 207B 12L

## agent/features/kasa/bin (7 files, 25.7K)
- disk_telemetry.py | 3.4K 106L | cli; fn:getAttachedUuids,main
- gpu_telemetry.py | 5.8K 158L | cli; fn:get_host_ram_mb,get_host_cpu_util,poll_nvidia,+1
- kasa_alert.sh | 1.8K 57L
- manage_electricity_price.py | 6.2K 181L | cli; fn:parse_args,dump_history,verify_write,+1
- power_kasa.py | 1.5K 47L | cli; fn:is_control_plane,get_hardware_registry,save_device_registry,+1
- ssd_info.sh | 878B 28L
- stress.py | 6.1K 209L | cli; fn:getKasaWatts,getNodeCpuCount,buildCpuSteps,+2

## agent/features/kasa/data (1 files, 1.1K)
- alerts.yaml | 1.1K 30L

## agent/features/kasa/docs (4 files, 8.3K)
- AGENTS.md | 1.1K 34L
- DESIGN.md | 2.8K 51L
- IMPLEMENTATION.md | 2.5K 53L
- ROADMAP.md | 1.9K 47L

## agent/lib/python/mxy/agent/core (10 files, 156.4K)
- __init__.py | 230B 7L
- AgentCli.py | 27.1K 623L | ✓test; cls:AgentCli(13m:buildParser,collectDoctorReport,runDoctor,buildSecretsParser,runSecrets,buildTopologyParser,runTopology,buildHarnessParser,+5)
- ClusterRepoPlan.py | 15.8K 412L | ✓test; cls:ClusterRepoPlan(11m:loadRepoSpecs,repoIds,sshBaseCmd,rsyncSshCmd,buildRsyncCmd,localSpecs,remoteSpecs,buildGitProbeCmd,+3)
- ClusterSyncer.py | 23.5K 573L | ✓test; cls:ClusterSyncer(9m:resolveSshKey,loadProfile,buildGitProbeCmd,parseProbeOutput,probeNodeRepos,checkShaParity,renderSummaryTable,syncCluster,+1)
- EnvInstantiator.py | 11.0K 304L | ✓test; cls:EnvInstantiator(4m:generatePassword,resolveEnvPath,instantiateDir,instantiateAll)
- FarmEnvBootstrapper.py | 16.9K 428L | ✓test; cls:FarmEnvBootstrapper(8m:resolveSshKey,loadProfile,filterNodes,buildRemoteScript,parseTelemetry,bootstrapNode,renderSummaryTable,bootstrapCluster)
- HostPaths.py | 14.2K 376L | ✓test; cls:HostPaths(15m:isNestedInProjects,inferAgentRoot,resolveParentDir,resolveProjectsDir,resolveWorkspace,resolveConfigDir,resolveLocalOverlayDir,resolveExternalDir,+7)
- NodeOrchestrator.py | 17.6K 440L | ✓test; cls:NodeOrchestrator(8m:tierWeight,isAmdApuLinux,loadServicesMap,resolveComputeUrls,resolveTierUrls,resolveMeshBindIp,writeClusterDns,reconcile)
- RunnerEnvSeeder.py | 16.0K 404L | ✓test; cls:RunnerEnvSeeder(9m:isAmdApuLinux,readDacIp,resolveVllmModel,seedOllama,seedVllm,seedLitellm,seedMedia,seedOpenclaw,+1)
- SecretStore.py | 14.1K 393L | ✓test; cls:SecretStore(11m:scopeKey,secretPath,legacyPath,defaultArchivePath,ensureDir,loadScope,saveScope,deleteScope,+3)

## agent/lib/python/mxy/agent/hardware (8 files, 102.0K)
- __init__.py | 234B 7L
- ClawDiskManager.py | 23.2K 572L | ✓test; cls:ClawDiskManager(9m:loadProfileIps,detectDacIface,scanLsblkUuids,resolveExportPaths,buildExportsLines,mountDrive,applyNfsExports,buildAutofsLines,+1)
- ComputeNode.py | 9.9K 257L | ✓test; cls:ComputeNode(3m:cpus,hardwareSpecs,updateData)
- ConduitAuditor.py | 26.4K 628L | ✓test; cls:ConduitAuditor(8m:emitProgress,formatNegotiated,formatUsbTier,resolveTheoreticalMbs,classifyConduit,makeRow,collectClusterRows,renderConduitTable)
- ConduitProber.py | 22.4K 571L | ✓test; cls:ConduitProber(11m:sshCmd,inspectUsbAncestry,probeLocalUsbHubs,resolveRoceEndpoint,measureBlockReadMbs,probeLocalNics,probeLocalStorage,measureGatewayRttMs,+3)
- Device.py | 2.0K 52L | ✓test; cls:Device(5m:ip,info,macAddress,plugs,mounts)
- HardwareRegistry.py | 5.7K 154L | ✓test; cls:HardwareRegistry(7m:hardwareDir,loadRaw,saveDevice,buildDevice,loadDevices,findNode,mapProfileNodes)
- KasaTelemetry.py | 12.2K 303L | ✓test; cls:_FallbackDeviceType(0m),_FallbackModule(0m),+2

## agent/lib/python/mxy/agent/services (9 files, 148.8K)
- __init__.py | 281B 7L
- DiaryRouteGuard.py | 7.8K 227L | ✓test; cls:DiaryRouteGuard(6m:isLocalHost,isCloudModel,validateEndpoint,validateModel,resolveLocalProxyUrl,guardRoute)
- GatewayConfigPatcher.py | 23.1K 606L | ✓test; cls:GatewayConfigPatcher(9m:resolveAgentTools,resolveGatewayToken,loadRuntimeSettings,resolveRoutingProfile,provisionPlugin,applyBaselineConfig,discoverAgents,scrubLegacyPluginPaths,+1)
- GuiLauncher.py | 13.1K 338L | ✓test; cls:GuiLauncher(5m:isLoopbackOpen,resolveTarget,resolveToken,ensureTunnel,launch)
- HarnessComparator.py | 27.5K 695L | ✓test; cls:HarnessComparator(9m:evalsRoot,listCases,loadCase,parseContenderSpec,stageSandbox,evaluateClone,runComparison,formatComparisonTable,+1)
- HarnessService.py | 20.4K 505L | ✓test; cls:HarnessService(8m:resolveFarmConfig,buildRunner,listProviders,doctor,resolveTaskRequest,runTask,formatProvidersTable,formatDoctorText)
- LitellmRuntimePatcher.py | 25.2K 655L | ✓test; cls:LitellmRuntimePatcher(12m:chunkedEncodeQueries,extractDeclaredTools,parseToolPayload,coerceToolCallResponse,buildInterceptorClass,expandComputeDeployments,buildLocalTierCostEntries,buildFilteredCostMap,+4)
- ServiceProbe.py | 8.5K 223L | ✓test; cls:ServiceProbe(6m:fromProviderSpec,resolveLogPath,resolvePidPath,status,isRunning,logs)
- VllmPuller.py | 22.9K 613L | ✓test; cls:_UnixDockerConnection(1m),_CrossHostAuthRedirect(1m),+1

## agent/lib/python/mxy/agent/taxonomy (4 files, 42.3K)
- __init__.py | 234B 7L
- ClusterPlanner.py | 10.9K 305L | ✓test; cls:ClusterPlanner(3m:isSparkGb10,reconcileProfile,updateCluster)
- DocCompiler.py | 18.5K 438L | ✓test; cls:DocCompiler(5m:normalizeLists,parseAst,toHtml,compileFile,compileCatalog)
- ServiceCatalog.py | 12.6K 342L | ✓test; cls:ServiceCatalog(7m:rootDir,loadStructure,subpath,validate,destructure,backupFile,saveFile)

## agent/services (1 files, 474B)
- .gitignore | 474B 30L

## agent/services/acoustic-runners (1 files, 252B)
- Makefile | 252B 9L

## agent/services/acoustic-runners/stableaudio (4 files, 2.7K)
- docker-compose.amd.yml | 279B 9L
- docker-compose.nvidia.yml | 199B 9L
- docker-compose.yml | 713B 24L
- Makefile | 1.5K 35L

## agent/services/browsers (2 files, 1.5K)
- index.md | 1.2K 35L
- Makefile | 247B 9L

## agent/services/browsers/agentbrowser (1 files, 874B)
- index.md | 874B 18L

## agent/services/browsers/browseruse (3 files, 3.0K)
- docker-compose.yml | 826B 27L
- index.md | 1.1K 22L
- Makefile | 1.1K 23L

## agent/services/browsers/hyperbrowser (1 files, 816B)
- index.md | 816B 18L

## agent/services/browsers/lavague (1 files, 892B)
- index.md | 892B 19L

## agent/services/browsers/skyvern (1 files, 875B)
- index.md | 875B 17L

## agent/services/browsers/stagehand (1 files, 844B)
- index.md | 844B 17L

## agent/services/browsers/steel (1 files, 880B)
- index.md | 880B 19L

## agent/services/caches (1 files, 2.2K)
- index.md | 2.2K 45L

## agent/services/caches/context-lakes (1 files, 1.1K)
- index.md | 1.1K 22L

## agent/services/caches/convex (1 files, 1.0K)
- index.md | 1.0K 20L

## agent/services/caches/memcached (1 files, 1.1K)
- index.md | 1.1K 21L

## agent/services/caches/memori (1 files, 1.1K)
- index.md | 1.1K 21L

## agent/services/caches/redis (3 files, 3.4K)
- docker-compose.yml | 787B 31L
- index.md | 1.4K 27L
- Makefile | 1.2K 28L

## agent/services/caches/turso (1 files, 1.1K)
- index.md | 1.1K 20L

## agent/services/ci (2 files, 427B)
- index.md | 182B 24L
- Makefile | 245B 9L

## agent/services/ci/bitbucket-pipelines (1 files, 56B)
- index.md | 56B 3L

## agent/services/ci/buildkite (1 files, 36B)
- index.md | 36B 3L

## agent/services/ci/drone (1 files, 34B)
- index.md | 34B 3L

## agent/services/ci/github-actions (1 files, 46B)
- index.md | 46B 3L

## agent/services/ci/gitlab-ci (1 files, 39B)
- index.md | 39B 3L

## agent/services/ci/jenkins (1 files, 32B)
- index.md | 32B 3L

## agent/services/ci/woodpecker (1 files, 41B)
- index.md | 41B 3L

## agent/services/collectors (2 files, 1.1K)
- index.md | 918B 28L
- Makefile | 248B 9L

## agent/services/collectors/datadog-agent (1 files, 44B)
- index.md | 44B 3L

## agent/services/collectors/grafana-alloy (1 files, 44B)
- index.md | 44B 3L

## agent/services/collectors/opentelemetry-collector (1 files, 64B)
- index.md | 64B 3L

## agent/services/collectors/prometheus-agent (1 files, 50B)
- index.md | 50B 3L

## agent/services/collectors/telegraf (5 files, 5.6K)
- docker-compose.yml | 1.6K 43L
- Dockerfile | 747B 19L
- index.md | 555B 13L
- Makefile | 1.2K 28L
- telegraf.conf | 1.5K 47L

## agent/services/collectors/vector (1 files, 30B)
- index.md | 30B 3L

## agent/services/diffusion-runners (1 files, 254B)
- Makefile | 254B 9L

## agent/services/diffusion-runners/comfyui (4 files, 3.5K)
- docker-compose.amd.yml | 276B 9L
- docker-compose.nvidia.yml | 196B 9L
- docker-compose.yml | 1.3K 30L
- Makefile | 1.7K 38L

## agent/services/events (2 files, 334B)
- index.md | 94B 12L
- Makefile | 240B 9L

## agent/services/events/hookdeck (1 files, 34B)
- index.md | 34B 3L

## agent/services/events/ngrok (1 files, 45B)
- index.md | 45B 3L

## agent/services/events/svix (1 files, 26B)
- index.md | 26B 3L

## agent/services/fetchers (2 files, 1.5K)
- index.md | 1.2K 33L
- Makefile | 240B 9L

## agent/services/fetchers/browseai (1 files, 786B)
- index.md | 786B 17L

## agent/services/fetchers/crawl4ai (3 files, 2.9K)
- docker-compose.yml | 888B 31L
- index.md | 969B 19L
- Makefile | 1.1K 24L

## agent/services/fetchers/firecrawl (1 files, 889B)
- index.md | 889B 18L

## agent/services/fetchers/jinareader (1 files, 854B)
- index.md | 854B 18L

## agent/services/fetchers/octoparse (1 files, 812B)
- index.md | 812B 17L

## agent/services/fetchers/scrapegraphai (1 files, 840B)
- index.md | 840B 18L

## agent/services/fetchers/zyte (1 files, 851B)
- index.md | 851B 18L

## agent/services/forwarders (2 files, 560B)
- index.md | 360B 13L
- Makefile | 200B 7L

## agent/services/forwarders/fluentbit (4 files, 4.4K)
- docker-compose.yml | 947B 27L
- fluent-bit.conf | 2.0K 54L
- index.md | 347B 9L
- Makefile | 1.1K 27L

## agent/services/forwarders/logstash (1 files, 44B)
- index.md | 44B 3L

## agent/services/forwarders/vector (1 files, 39B)
- index.md | 39B 3L

## agent/services/gateways (1 files, 2.9K)
- index.md | 2.9K 72L

## agent/services/gateways/claudecode (1 files, 1.2K)
- index.md | 1.2K 22L

## agent/services/gateways/knolliai (1 files, 1.1K)
- index.md | 1.1K 21L

## agent/services/gateways/manisai (1 files, 1.0K)
- index.md | 1.0K 21L

## agent/services/gateways/moltis (1 files, 1.3K)
- index.md | 1.3K 24L

## agent/services/gateways/n8n (1 files, 1.2K)
- index.md | 1.2K 22L

## agent/services/gateways/nanobot (1 files, 1.1K)
- index.md | 1.1K 21L

## agent/services/gateways/nanoclaw (1 files, 1.2K)
- index.md | 1.2K 23L

## agent/services/gateways/nullclaw (1 files, 1.1K)
- index.md | 1.1K 21L

## agent/services/gateways/openclaw (6 files, 20.1K)
- .gitignore | 8B 1L
- auto_approve.py | 5.8K 188L | cli; fn:buildParser,isHeadless,getPendingUuids,+3
- docker-compose.yml | 1.6K 37L
- index.template.md | 344B 12L
- Makefile | 7.8K 148L
- patch_routing.py | 4.6K 153L | cli; fn:resolveAgentTools,buildParser,loadRuntimeSettings,+6

## agent/services/gateways/openclaw/bin (1 files, 8B)
- .gitignore | 8B 1L

## agent/services/gateways/openclaw/modules/routing (4 files, 19.3K)
- lexical_predictive.js | 11.7K 309L | fn:logLine,clearJudgeCache,extractPromptText,+7
- package.json | 23B 3L | json:dict(type)
- pass_through.js | 553B 12L
- semantic_predictive.js | 7.0K 195L | fn:cosineSimilarity,clearEmbeddingCache,getSkillEmbeddings,+1

## agent/services/gateways/picoclaw (1 files, 1.1K)
- index.md | 1.1K 20L

## agent/services/gateways/trustclaw (1 files, 1.2K)
- index.md | 1.2K 22L

## agent/services/gateways/zeroclaw (1 files, 1.2K)
- index.md | 1.2K 23L

## agent/services/graphdbs (1 files, 243B)
- Makefile | 243B 9L

## agent/services/graphdbs/neo4j (2 files, 2.3K)
- docker-compose.yml | 1.2K 36L
- Makefile | 1.1K 25L

## agent/services/iam (2 files, 327B)
- index.md | 100B 12L
- Makefile | 227B 9L

## agent/services/iam/authelia (1 files, 34B)
- index.md | 34B 3L

## agent/services/iam/authentik (1 files, 36B)
- index.md | 36B 3L

## agent/services/iam/keycloak (1 files, 34B)
- index.md | 34B 3L

## agent/services/ingresses (1 files, 237B)
- Makefile | 237B 9L

## agent/services/loggers (1 files, 853B)
- index.md | 853B 24L

## agent/services/loggers/graylog (1 files, 1.1K)
- index.md | 1.1K 22L

## agent/services/loggers/loki (1 files, 1.1K)
- index.md | 1.1K 21L

## agent/services/loggers/opensearch (1 files, 1.1K)
- index.md | 1.1K 22L

## agent/services/loggers/quickwit (1 files, 1.4K)
- index.md | 1.4K 26L

## agent/services/loggers/signoz (1 files, 1.4K)
- index.md | 1.4K 25L

## agent/services/loggers/victorialogs (3 files, 4.2K)
- docker-compose.yml | 859B 28L
- index.md | 1.5K 28L
- Makefile | 1.9K 40L

## agent/services/networks (1 files, 1.4K)
- index.md | 1.4K 27L

## agent/services/networks/cloudflare-tunnels (1 files, 1.4K)
- index.md | 1.4K 25L

## agent/services/networks/tailscale (3 files, 6.9K)
- docker-compose.yml | 1.9K 40L
- index.md | 2.8K 49L
- Makefile | 2.2K 46L

## agent/services/networks/zerotier (1 files, 1.5K)
- index.md | 1.5K 28L

## agent/services/proxies (1 files, 1.4K)
- index.md | 1.4K 37L

## agent/services/proxies/bifrost (1 files, 1.4K)
- index.md | 1.4K 26L

## agent/services/proxies/helicone (1 files, 1.4K)
- index.md | 1.4K 26L

## agent/services/proxies/litellm (7 files, 35.8K)
- .gitignore | 13B 1L
- config.yaml | 6.1K 198L
- docker-compose.yml | 2.0K 48L
- index.md | 1.7K 31L
- Makefile | 2.9K 58L
- utterances-agents.yaml | 9.7K 222L
- utterances-tiers.yaml | 13.4K 184L

## agent/services/proxies/litellm/advanced (5 files, 27.8K)
- entrypoint.sh | 434B 12L
- generate_router.py | 4.8K 162L | cli; fn:buildParser,resolvePaths,main
- patch_entrypoint.py | 7.4K 213L | cli; cls:ToolCallInterceptor(1m:async_post_call_success_hook); fn:chunked_encode_queries,extractDeclaredTools,parseToolPayload,+8
- plot_clusters.py | 8.0K 242L | cli; fn:buildParser,loadProxySettings,resolveProxyEndpoints,+3
- test_thresholds.py | 7.2K 191L | cli; fn:buildParser,loadProxySettings,resolveProxyEndpoints,+3

## agent/services/proxies/manifest (1 files, 1.5K)
- index.md | 1.5K 26L

## agent/services/proxies/openrouter (1 files, 1.5K)
- index.md | 1.5K 26L

## agent/services/proxies/portkey (1 files, 1.4K)
- index.md | 1.4K 25L

## agent/services/proxies/truefoundry (1 files, 1.4K)
- index.md | 1.4K 24L

## agent/services/queues (2 files, 344B)
- index.md | 104B 15L
- Makefile | 240B 9L

## agent/services/queues/kafka (1 files, 35B)
- index.md | 35B 3L

## agent/services/queues/nats (1 files, 26B)
- index.md | 26B 3L

## agent/services/queues/rabbitmq (1 files, 34B)
- index.md | 34B 3L

## agent/services/queues/redis-streams (1 files, 44B)
- index.md | 44B 3L

## agent/services/reldbs/postgres (3 files, 3.8K)
- docker-compose.yml | 962B 30L
- init-roles.sh | 1.2K 29L
- Makefile | 1.7K 37L

## agent/services/runners (1 files, 3.2K)
- index.md | 3.2K 66L

## agent/services/runners/gpt4all (1 files, 998B)
- index.md | 998B 18L

## agent/services/runners/jan (1 files, 913B)
- index.md | 913B 19L

## agent/services/runners/koboldcpp (1 files, 1012B)
- index.md | 1012B 18L

## agent/services/runners/llamacpp (1 files, 1.1K)
- index.md | 1.1K 22L

## agent/services/runners/lmstudio (1 files, 1.0K)
- index.md | 1.0K 20L

## agent/services/runners/localai (1 files, 1.1K)
- index.md | 1.1K 21L

## agent/services/runners/msty (1 files, 888B)
- index.md | 888B 19L

## agent/services/runners/ollama (5 files, 27.1K)
- .gitignore | 11B 3L
- index.md | 1.2K 22L
- install.sh | 6.3K 180L
- Makefile | 8.3K 176L
- pull_models.py | 11.2K 331L | cli; fn:buildParser,loadRunnerConfig,resolveProbeEndpoint,+7

## agent/services/runners/textgenwebui (1 files, 980B)
- index.md | 980B 19L

## agent/services/runners/vllm (4 files, 18.0K)
- docker-compose.yml | 6.8K 176L
- index.md | 1.1K 22L
- Makefile | 4.9K 110L
- pull_models.py | 5.1K 186L | cli; fn:formatBytes,formatEta,parseImageRef,+10

## agent/services/sandboxes (1 files, 672B)
- index.md | 672B 24L

## agent/services/sandboxes/docker (1 files, 1.2K)
- index.md | 1.2K 23L

## agent/services/sandboxes/docker-dood (3 files, 4.5K)
- docker-compose.yml | 776B 27L
- index.md | 1.2K 22L
- Makefile | 2.6K 50L

## agent/services/sandboxes/e2b (1 files, 24B)
- index.md | 24B 3L

## agent/services/sandboxes/firecracker (1 files, 40B)
- index.md | 40B 3L

## agent/services/sandboxes/gvisor (2 files, 1.7K)
- index.md | 30B 3L
- Makefile | 1.7K 50L

## agent/services/searchers (2 files, 378B)
- index.md | 138B 21L
- Makefile | 240B 9L

## agent/services/searchers/brave (1 files, 39B)
- index.md | 39B 3L

## agent/services/searchers/exa (1 files, 24B)
- index.md | 24B 3L

## agent/services/searchers/linkup (1 files, 30B)
- index.md | 30B 3L

## agent/services/searchers/parallelai (1 files, 46B)
- index.md | 46B 3L

## agent/services/searchers/searxng (3 files, 3.0K)
- docker-compose.yml | 803B 27L
- index.md | 32B 3L
- Makefile | 2.2K 33L

## agent/services/searchers/searxng/config (1 files, 90B)
- settings.yml | 90B 7L

## agent/services/searchers/tavily (1 files, 30B)
- index.md | 30B 3L

## agent/services/secrets (2 files, 371B)
- index.md | 125B 15L
- Makefile | 246B 9L

## agent/services/secrets/bitwarden (1 files, 52B)
- index.md | 52B 3L

## agent/services/secrets/doppler (1 files, 32B)
- index.md | 32B 3L

## agent/services/secrets/infisical (1 files, 36B)
- index.md | 36B 3L

## agent/services/secrets/vault (1 files, 38B)
- index.md | 38B 3L

## agent/services/speech-runners (1 files, 248B)
- Makefile | 248B 9L

## agent/services/speech-runners/kokoro (2 files, 1.7K)
- docker-compose.yml | 669B 22L
- Makefile | 1.0K 24L

## agent/services/tracers (2 files, 372B)
- index.md | 125B 15L
- Makefile | 247B 9L

## agent/services/tracers/langfuse (1 files, 34B)
- index.md | 34B 3L

## agent/services/tracers/opentelemetry (1 files, 63B)
- index.md | 63B 3L

## agent/services/tracers/phoenix (1 files, 32B)
- index.md | 32B 3L

## agent/services/tracers/signoz (1 files, 30B)
- index.md | 30B 3L

## agent/services/tsdbs (2 files, 1.4K)
- index.md | 1.1K 32L
- Makefile | 246B 9L

## agent/services/tsdbs/greptimedb (1 files, 387B)
- index.md | 387B 10L

## agent/services/tsdbs/influxdb (1 files, 353B)
- index.md | 353B 10L

## agent/services/tsdbs/m3db (1 files, 26B)
- index.md | 26B 3L

## agent/services/tsdbs/prometheus (1 files, 454B)
- index.md | 454B 11L

## agent/services/tsdbs/questdb (1 files, 423B)
- index.md | 423B 11L

## agent/services/tsdbs/timescaledb (1 files, 490B)
- index.md | 490B 12L

## agent/services/tsdbs/victoriametrics (3 files, 3.0K)
- docker-compose.yml | 909B 28L
- index.md | 890B 18L
- Makefile | 1.2K 26L

## agent/services/vcses (2 files, 289B)
- index.md | 48B 3L
- Makefile | 241B 9L

## agent/services/vectordbs (1 files, 245B)
- Makefile | 245B 9L

## agent/services/vectordbs/qdrant (2 files, 1.8K)
- docker-compose.yml | 904B 27L
- Makefile | 944B 23L

## agent/services/visualizers (2 files, 1.3K)
- index.md | 1.0K 30L
- Makefile | 247B 9L

## agent/services/visualizers/chronograf (1 files, 38B)
- index.md | 38B 3L

## agent/services/visualizers/grafana (3 files, 3.6K)
- docker-compose.yml | 1.9K 45L
- index.md | 575B 13L
- Makefile | 1.1K 27L

## agent/services/visualizers/kibana (1 files, 30B)
- index.md | 30B 3L

## agent/services/visualizers/openobserve (1 files, 40B)
- index.md | 40B 3L

## agent/services/visualizers/perses (1 files, 30B)
- index.md | 30B 3L

## agent/services/visualizers/signoz (1 files, 30B)
- index.md | 30B 3L

## agent/tests/javascript (1 files, 11.3K)
- TestOpenclawRouting.test.mjs | 11.3K 328L

## agent/tests/python/mxy/agent/core (10 files, 145.3K)
- TestAgentCli.py | 16.9K 429L | cli; cls:_FakeHarnessSvc(6m),_FakeComparator(3m),+1
- TestClusterRepoPlan.py | 8.2K 184L | cli; cls:TestClusterRepoPlan(11m)
- TestClusterSyncer.py | 21.2K 535L | cli; cls:TestClusterSyncer(16m)
- TestEnvInstantiator.py | 20.2K 440L | cli; cls:TestEnvInstantiator(12m)
- TestFarmEnvBootstrapper.py | 10.1K 248L | cli; cls:TestFarmEnvBootstrapper(10m)
- TestHostPaths.py | 12.6K 308L | cli; cls:TestHostPaths(16m)
- TestNodeOrchestrator.py | 25.9K 603L | cli; cls:TestNodeOrchestrator(13m)
- TestRunnerEnvSeeder.py | 15.2K 322L | cli; cls:TestRunnerEnvSeeder(10m)
- TestSecretStore.py | 11.7K 273L | cli; cls:TestSecretStore(11m)
- TestWizardCluster.py | 3.3K 75L | cli; cls:TestWizardCluster(5m)

## agent/tests/python/mxy/agent/hardware (7 files, 54.2K)
- TestClawDiskManager.py | 10.4K 254L | cli; cls:_FakeRunner(0m),TestClawDiskManager(10m)
- TestComputeNode.py | 6.7K 183L | cli; cls:TestComputeNode(6m)
- TestConduitAuditor.py | 7.3K 179L | cli; cls:_FakeProber(3m),TestConduitAuditor(8m)
- TestConduitProber.py | 12.0K 282L | cli; cls:_FakeProc(1m),_FakeResponse(1m),+1
- TestDevice.py | 2.7K 82L | cli; cls:TestDevice(5m)
- TestHardwareRegistry.py | 6.8K 144L | cli; cls:TestHardwareRegistry(7m)
- TestKasaTelemetry.py | 8.3K 233L | cli; cls:_FakeEnergy(0m),_FakePlug(0m),+5

## agent/tests/python/mxy/agent/services (8 files, 101.6K)
- TestDiaryRouteGuard.py | 4.4K 106L | cli; cls:TestDiaryRouteGuard(5m)
- TestGatewayConfigPatcher.py | 15.0K 348L | cli; cls:TestGatewayConfigPatcher(11m)
- TestGuiLauncher.py | 10.5K 261L | cli; cls:TestGuiLauncher(6m)
- TestHarnessComparator.py | 14.8K 346L | cli; cls:_FakeEvalHarnessService(2m),TestHarnessComparator(7m)
- TestHarnessService.py | 20.8K 501L | cli; cls:_FakeRunner(3m),TestHarnessService(14m)
- TestLitellmRuntimePatcher.py | 14.0K 321L | cli; cls:TestLitellmRuntimePatcher(14m)
- TestServiceProbe.py | 13.7K 345L | cli; cls:TestServiceProbe(11m)
- TestVllmPuller.py | 8.5K 187L | cli; cls:TestVllmPuller(10m)

## agent/tests/python/mxy/agent/taxonomy (3 files, 31.2K)
- TestClusterPlanner.py | 15.7K 396L | cli; cls:TestClusterPlanner(9m)
- TestDocCompiler.py | 7.7K 190L | cli; cls:TestDocCompiler(7m)
- TestServiceCatalog.py | 7.8K 185L | cli; cls:TestServiceCatalog(8m)
