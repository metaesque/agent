# WORKSPACE INVENTORY: projects
Scope: agent | Listed Files: 376 (3.19M)

## agent (5 files, 43.8K)
- .gitignore | 775B 59L
- LICENSE | 10.5K 190L
- Makefile | 28.1K 627L
- project.json | 253B 13L | json:dict(schema_version,name,version,+5)
- README.md | 4.2K 89L

## agent/bin (40 files, 232.9K)
- .gitignore | 13B 1L
- audit_conduits.py | 42.3K 1133L | cli; fn:emitProgress,formatNegotiated,formatUsbTier,+15
- browser.py | 5.6K 157L | cli; fn:is_browser_running,kill_browser_on_port,get_system_chrome,+1
- check_config.sh | 1.0K 22L
- cluster_exec.py | 3.6K 106L | cli; fn:isDumbTerminal,buildParser,main
- cluster_setup.py | 19.7K 520L | cli; fn:get_local_ip,is_tailscale_active,get_local_tailscale_ip,+8
- cluster_status.py | 2.1K 67L | cli; fn:buildParser,main
- compare_config.sh | 1.6K 51L
- compile_md.py | 3.4K 108L | cli; fn:buildParser,resolveInputPath,main
- create_modelfile.py | 3.4K 81L | cli; fn:main
- customize.py | 5.5K 144L | cli; fn:promptRoutingStrategy,promptHostPaths,buildParser,+1
- destruct.py | 2.2K 68L | cli; fn:buildParser,main
- env_instantiate.py | 6.0K 201L | cli; fn:buildParser,main
- fetch_arena.py | 3.3K 90L | cli; fn:buildParser,fetchLeaderboard,main
- fetch_hardware_state.py | 3.6K 106L | cli; fn:getSshKey,buildParser,main
- gateway-logs.py | 2.9K 91L | cli; fn:buildParser,main
- highlight.py | 1.4K 49L | cli; fn:buildParser,main
- install_docker.sh | 3.5K 84L
- litellm_test.py | 9.2K 301L | cli; fn:loadDotenvFile,loadProxyEnv,buildParser,+2
- magent.py | 22.1K 613L | cli; fn:buildParser,collectDoctorReport,runDoctor,+9
- Makefile | 1.5K 33L
- newcode.py | 11.1K 329L | cli; fn:diffFiles,processBlock,generateSetupOutput,+4
- newpwd.py | 758B 24L | cli; fn:generate_password,main
- node_setup.py | 2.0K 60L | cli; fn:main
- openclaw_releases.py | 8.0K 241L | cli; fn:clean_bullet_text,is_relevant_change,extract_sections_from_markdown,+2
- openclaw_test.py | 6.0K 169L | cli; fn:loadLocalEnv,resolveTestPrompt,buildParser,+1
- orchestrate.py | 1.8K 58L | cli; fn:buildParser,main
- parse_prompts_gem.py | 4.4K 132L | cli; fn:buildParser,formatTimestamp,main
- parse_prompts_oc.py | 8.0K 192L | cli; fn:wrap_markdown,main
- postgres_analysis.py | 6.5K 194L | cli; fn:buildParser,main
- profile_ssd_clusters.py | 3.3K 96L | cli; fn:buildParser,buildTree,main
- pull_sync.py | 2.3K 73L | cli; fn:buildParser,main
- render_templates.py | 1.4K 44L | cli; fn:main
- requirements.txt | 236B 19L
- setup_plane.sh | 7.1K 170L
- sync_cluster.py | 4.2K 134L | cli; fn:getLocalIp,buildParser,main
- sysprofile.py | 13.9K 432L | cli; fn:platform_details,main
- todo.py | 1.4K 48L | cli; fn:main
- verify_shutdown.py | 2.7K 84L | cli; fn:buildParser,main
- wizard_cluster.py | 4.2K 129L | cli; fn:buildParser,getRequiredSshKey,buildSshCmd,+1

## agent/bin/demos (1 files, 5.9K)
- competitor_research.py | 5.9K 141L | cli; fn:demo_searcher,demo_fetcher,demo_browser

## agent/bin/legacy (1 files, 8.6K)
- meta_sync.py | 8.6K 212L | cli; fn:get_manifest_files,do_push,do_pull,+1

## agent/docs (11 files, 115.3K)
- AGENTS.md | 4.1K 62L
- AUDIT_ARGON_P0.md | 5.6K 86L
- CHANGELOG.md | 7.4K 165L
- CLI.md | 18.0K 387L
- CORE.files | 1.2K bin
- DECISIONS.md | 15.7K 273L
- DESIGN.md | 8.6K 138L
- IMPLEMENTATION.md | 8.8K 154L
- INTERFACE.md | 29.8K 236L
- Makefile | 260B 12L
- MANIFEST.files | 15.7K bin

## agent/docs/legacy (13 files, 221.0K)
- AGENTS.md | 11.4K 246L
- ARCHITECTURE.md | 59.8K 1124L
- CHANGELOG.md | 14.9K 281L
- DEMOS.md | 1.7K 23L
- HOWTO.md | 23.4K 591L
- index.html | 8.2K 122L
- index.md | 4.4K 82L
- INFO.md | 909B 24L
- INSTALL.md | 61.8K 1195L
- LLM.md | 13.0K 234L
- PLANES.md | 10.4K 201L
- SERVICES.md | 8.5K 215L
- TIERS.md | 2.6K 55L

## agent/features (2 files, 4.1K)
- DECISIONS.md | 2.1K 36L
- DESIGN.md | 2.0K 23L

## agent/features/clawdisk/bin (2 files, 23.0K)
- clawdisk_setup.py | 17.0K 451L | cli; fn:setup_clawdisk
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

## agent/features/kasa/bin (9 files, 37.4K)
- disk_telemetry.py | 3.4K 106L | cli; fn:getAttachedUuids,main
- gpu_telemetry.py | 5.8K 158L | cli; fn:get_host_ram_mb,get_host_cpu_util,poll_nvidia,+1
- kasa_alert.sh | 1.3K 46L
- manage_electricity_price.py | 4.9K 133L | cli; fn:parse_args,dump_history,verify_write,+1
- power_kasa.py | 9.4K 262L | cli; cls:_FallbackDeviceType(0m),_FallbackModule(0m),+1; fn:get_hardware_registry,save_device_registry,emit_hardware_metadata,+4
- ssd_info.sh | 878B 28L
- stress.py | 5.4K 172L | cli; fn:getKasaWatts,getNodeCpuCount,buildCpuSteps,+2
- test_gpu_telemetry.py | 3.4K 83L | cli; cls:TestGpuTelemetry(3m:test_poll_nvidia,test_poll_nvidia_unified_memory,test_poll_amd_sysfs)
- test_power_kasa.py | 2.9K 97L | cli; cls:FakeEnergyModule(0m),FakePlug(0m),+4

## agent/features/kasa/data (1 files, 1.1K)
- alerts.yaml | 1.1K 30L

## agent/features/kasa/docs (4 files, 8.6K)
- AGENTS.md | 1.1K 34L
- DESIGN.md | 3.0K 69L
- IMPLEMENTATION.md | 2.5K 57L
- ROADMAP.md | 1.9K 47L

## agent/lib/python/mxy/agent/core (8 files, 103.1K)
- __init__.py | 230B 7L
- ClusterRepoPlan.py | 10.4K 277L | ✓test; cls:ClusterRepoPlan(10m:loadRepoSpecs,repoIds,sshBaseCmd,rsyncSshCmd,buildRsyncCmd,localSpecs,remoteSpecs,buildGitProbeCmd,+2)
- ClusterSyncer.py | 21.8K 536L | ✓test; cls:ClusterSyncer(9m:resolveSshKey,loadProfile,buildGitProbeCmd,parseProbeOutput,probeNodeRepos,checkShaParity,renderSummaryTable,syncCluster,+1)
- EnvInstantiator.py | 11.0K 304L | ✓test; cls:EnvInstantiator(4m:generatePassword,resolveEnvPath,instantiateDir,instantiateAll)
- HostPaths.py | 12.2K 318L | ✓test; cls:HostPaths(13m:isNestedInProjects,inferAgentRoot,resolveParentDir,resolveProjectsDir,resolveWorkspace,resolveConfigDir,resolveExternalDir,resolveSecretsDir,+5)
- NodeOrchestrator.py | 17.6K 440L | ✓test; cls:NodeOrchestrator(8m:tierWeight,isAmdApuLinux,loadServicesMap,resolveComputeUrls,resolveTierUrls,resolveMeshBindIp,writeClusterDns,reconcile)
- RunnerEnvSeeder.py | 15.7K 396L | ✓test; cls:RunnerEnvSeeder(9m:isAmdApuLinux,readDacIp,resolveVllmModel,seedOllama,seedVllm,seedLitellm,seedMedia,seedOpenclaw,+1)
- SecretStore.py | 14.1K 393L | ✓test; cls:SecretStore(11m:scopeKey,secretPath,legacyPath,defaultArchivePath,ensureDir,loadScope,saveScope,deleteScope,+3)

## agent/lib/python/mxy/agent/hardware (4 files, 17.8K)
- __init__.py | 234B 7L
- ComputeNode.py | 9.9K 257L | ✓test; cls:ComputeNode(3m:cpus,hardwareSpecs,updateData)
- Device.py | 2.0K 52L | ✓test; cls:Device(5m:ip,info,macAddress,plugs,mounts)
- HardwareRegistry.py | 5.7K 154L | ✓test; cls:HardwareRegistry(7m:hardwareDir,loadRaw,saveDevice,buildDevice,loadDevices,findNode,mapProfileNodes)

## agent/lib/python/mxy/agent/services (4 files, 48.0K)
- __init__.py | 234B 7L
- HarnessComparator.py | 25.4K 646L | ✓test; cls:HarnessComparator(9m:evalsRoot,listCases,loadCase,parseContenderSpec,stageSandbox,evaluateClone,runComparison,formatComparisonTable,+1)
- HarnessService.py | 13.8K 345L | ✓test; cls:HarnessService(8m:resolveFarmConfig,buildRunner,listProviders,doctor,resolveTaskRequest,runTask,formatProvidersTable,formatDoctorText)
- ServiceProbe.py | 8.5K 223L | ✓test; cls:ServiceProbe(6m:fromProviderSpec,resolveLogPath,resolvePidPath,status,isRunning,logs)

## agent/lib/python/mxy/agent/taxonomy (4 files, 41.7K)
- __init__.py | 234B 7L
- ClusterPlanner.py | 10.7K 299L | ✓test; cls:ClusterPlanner(3m:isSparkGb10,reconcileProfile,updateCluster)
- DocCompiler.py | 18.3K 432L | ✓test; cls:DocCompiler(5m:normalizeLists,parseAst,toHtml,compileFile,compileCatalog)
- ServiceCatalog.py | 12.5K 339L | ✓test; cls:ServiceCatalog(7m:rootDir,loadStructure,subpath,validate,destructure,backupFile,saveFile)

## agent/services (1 files, 474B)
- .gitignore | 474B 30L

## agent/services/acoustic-runners (1 files, 252B)
- Makefile | 252B 9L

## agent/services/acoustic-runners/stableaudio (4 files, 2.4K)
- docker-compose.amd.yml | 196B 7L
- docker-compose.nvidia.yml | 199B 9L
- docker-compose.yml | 706B 24L
- Makefile | 1.3K 31L

## agent/services/browsers (2 files, 1.5K)
- index.md | 1.2K 35L
- Makefile | 247B 9L

## agent/services/browsers/agentbrowser (1 files, 874B)
- index.md | 874B 18L

## agent/services/browsers/browseruse (3 files, 3.1K)
- docker-compose.yml | 827B 27L
- index.md | 1.1K 22L
- Makefile | 1.2K 29L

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
- docker-compose.yml | 784B 31L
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

## agent/services/collectors/telegraf (5 files, 5.4K)
- docker-compose.yml | 1.3K 35L
- Dockerfile | 747B 19L
- index.md | 555B 13L
- Makefile | 1.2K 28L
- telegraf.conf | 1.5K 47L

## agent/services/collectors/vector (1 files, 30B)
- index.md | 30B 3L

## agent/services/diffusion-runners (1 files, 254B)
- Makefile | 254B 9L

## agent/services/diffusion-runners/comfyui (4 files, 2.7K)
- docker-compose.amd.yml | 193B 7L
- docker-compose.nvidia.yml | 196B 9L
- docker-compose.yml | 1008B 28L
- Makefile | 1.4K 33L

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

## agent/services/fetchers/crawl4ai (3 files, 3.0K)
- docker-compose.yml | 891B 31L
- index.md | 969B 19L
- Makefile | 1.2K 30L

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

## agent/services/forwarders/fluentbit (4 files, 4.1K)
- docker-compose.yml | 711B 20L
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

## agent/services/gateways/openclaw (7 files, 40.4K)
- .gitignore | 8B 1L
- auto_approve.py | 5.2K 169L | cli; fn:buildParser,isHeadless,getPendingUuids,+1
- docker-compose.yml | 1.1K 32L
- index.md.fixme | 4.9K bin
- index.template.md | 344B 12L
- Makefile | 8.6K 161L
- patch_routing.py | 20.3K 597L | cli; fn:resolveAgentTools,buildParser,setdefaultPath,+7

## agent/services/gateways/openclaw/bin (1 files, 8B)
- .gitignore | 8B 1L

## agent/services/gateways/openclaw/modules/routing (4 files, 17.7K)
- lexical_predictive.js | 10.3K 275L | fn:logLine,clearJudgeCache,extractPromptText,+6
- package.json | 23B 3L | json:dict(type)
- pass_through.js | 553B 12L
- semantic_predictive.js | 6.9K 185L | fn:cosineSimilarity,clearEmbeddingCache,getSkillEmbeddings,+1

## agent/services/gateways/picoclaw (1 files, 1.1K)
- index.md | 1.1K 20L

## agent/services/gateways/trustclaw (1 files, 1.2K)
- index.md | 1.2K 22L

## agent/services/gateways/zeroclaw (1 files, 1.2K)
- index.md | 1.2K 23L

## agent/services/graphdbs (1 files, 243B)
- Makefile | 243B 9L

## agent/services/graphdbs/neo4j (2 files, 2.2K)
- docker-compose.yml | 1.1K 34L
- Makefile | 1.1K 29L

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

## agent/services/loggers/victorialogs (3 files, 3.3K)
- docker-compose.yml | 651B 22L
- index.md | 1.5K 28L
- Makefile | 1.2K 26L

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

## agent/services/proxies/litellm (8 files, 47.9K)
- .gitignore | 13B 1L
- config.yaml | 5.7K 183L
- docker-compose.yml | 1.7K 39L
- index.md | 1.7K 31L
- Makefile | 3.0K 61L
- utterances-agents.yaml | 9.7K 222L
- utterances-interests.yaml | 12.8K 175L
- utterances-tiers.yaml | 13.4K 184L

## agent/services/proxies/litellm/advanced (6 files, 45.9K)
- entrypoint.sh | 434B 12L
- generate_router.py | 4.8K 162L | cli; fn:buildParser,resolvePaths,main
- patch_entrypoint.py | 24.0K 681L | cli; cls:ToolCallInterceptor(1m:async_post_call_success_hook); fn:chunked_encode_queries,extractDeclaredTools,parseToolPayload,+7
- plot_clusters.py | 8.0K 242L | cli; fn:buildParser,loadProxySettings,resolveProxyEndpoints,+3
- test_thresholds.py | 7.2K 191L | cli; fn:buildParser,loadProxySettings,resolveProxyEndpoints,+3
- upgrade_proxy.sh | 1.5K 55L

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
- docker-compose.yml | 959B 30L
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

## agent/services/runners/ollama (5 files, 26.8K)
- .gitignore | 11B 3L
- index.md | 1.2K 22L
- install.sh | 6.5K 184L
- Makefile | 7.8K 165L
- pull_models.py | 11.2K 331L | cli; fn:buildParser,loadRunnerConfig,resolveProbeEndpoint,+7

## agent/services/runners/textgenwebui (1 files, 980B)
- index.md | 980B 19L

## agent/services/runners/vllm (4 files, 31.7K)
- docker-compose.yml | 6.4K 163L
- index.md | 1.1K 22L
- Makefile | 4.6K 103L
- pull_models.py | 19.5K 561L | cli; cls:UnixDockerConnection(1m:connect),_CrossHostAuthRedirect(1m); fn:formatBytes,formatEta,parseImageRef,+10

## agent/services/sandboxes (1 files, 672B)
- index.md | 672B 24L

## agent/services/sandboxes/docker (1 files, 1.2K)
- index.md | 1.2K 23L

## agent/services/sandboxes/docker-dood (4 files, 3.9K)
- docker-compose.yml | 685B 23L
- index.md | 1.2K 22L
- index.md.fixme | 1.1K bin
- Makefile | 991B 24L

## agent/services/sandboxes/e2b (1 files, 24B)
- index.md | 24B 3L

## agent/services/sandboxes/firecracker (1 files, 40B)
- index.md | 40B 3L

## agent/services/sandboxes/gvisor (2 files, 676B)
- index.md | 30B 3L
- Makefile | 646B 18L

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
- docker-compose.yml | 800B 27L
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
- docker-compose.yml | 662B 22L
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

## agent/services/tsdbs/victoriametrics (3 files, 2.7K)
- docker-compose.yml | 701B 22L
- index.md | 890B 18L
- Makefile | 1.2K 26L

## agent/services/vcses (2 files, 289B)
- index.md | 48B 3L
- Makefile | 241B 9L

## agent/services/vectordbs (1 files, 245B)
- Makefile | 245B 9L

## agent/services/vectordbs/qdrant (2 files, 1.5K)
- docker-compose.yml | 500B 19L
- Makefile | 998B 27L

## agent/services/visualizers (2 files, 1.3K)
- index.md | 1.0K 30L
- Makefile | 247B 9L

## agent/services/visualizers/chronograf (1 files, 38B)
- index.md | 38B 3L

## agent/services/visualizers/grafana (3 files, 3.5K)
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

## agent/tests/javascript (1 files, 8.3K)
- TestOpenclawRouting.test.mjs | 8.3K 252L

## agent/tests/python (1 files, 7.8K)
- TestMagentHarness.py | 7.8K 212L | cli; cls:_MockHarnessService(6m),TestMagentHarness(4m)

## agent/tests/python/mxy/agent/core (7 files, 100.6K)
- TestClusterRepoPlan.py | 6.0K 139L | cli; cls:TestClusterRepoPlan(8m)
- TestClusterSyncer.py | 16.6K 424L | cli; cls:TestClusterSyncer(13m)
- TestEnvInstantiator.py | 15.8K 361L | cli; cls:TestEnvInstantiator(11m)
- TestHostPaths.py | 10.8K 264L | cli; cls:TestHostPaths(15m)
- TestNodeOrchestrator.py | 24.8K 577L | cli; cls:TestNodeOrchestrator(13m)
- TestRunnerEnvSeeder.py | 14.9K 317L | cli; cls:TestRunnerEnvSeeder(10m)
- TestSecretStore.py | 11.7K 273L | cli; cls:TestSecretStore(11m)

## agent/tests/python/mxy/agent/hardware (3 files, 19.5K)
- TestComputeNode.py | 6.7K 183L | cli; cls:TestComputeNode(6m)
- TestDevice.py | 2.7K 82L | cli; cls:TestDevice(5m)
- TestHardwareRegistry.py | 10.0K 208L | cli; cls:TestHardwareRegistry(8m)

## agent/tests/python/mxy/agent/services (3 files, 34.2K)
- TestHarnessComparator.py | 9.8K 234L | cli; cls:_FakeEvalHarnessService(1m),TestHarnessComparator(4m)
- TestHarnessService.py | 10.7K 262L | cli; cls:_FakeRunner(3m),TestHarnessService(8m)
- TestServiceProbe.py | 13.7K 345L | cli; cls:TestServiceProbe(11m)

## agent/tests/python/mxy/agent/taxonomy (3 files, 28.9K)
- TestClusterPlanner.py | 14.0K 353L | cli; cls:TestClusterPlanner(8m)
- TestDocCompiler.py | 7.3K 182L | cli; cls:TestDocCompiler(7m)
- TestServiceCatalog.py | 7.6K 183L | cli; cls:TestServiceCatalog(8m)

## agent/tmp (9 files, 1.74M)
- metaclaw.txt | 257.9K 6441L
- metaclaw2.txt | 293.9K 6758L
- metaclaw3.txt | 265.3K 6453L
- metaclaw4.txt | 268.1K 6109L
- metaclaw5.txt | 277.4K 6257L
- metaclaw6.txt | 199.5K 4858L
- metaclaw6.txt~ | 207.1K bin
- metaclaw7.txt | 7.7K 184L
- metaclaw7.txt~ | 7.7K bin
