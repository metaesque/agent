# WORKSPACE INVENTORY: projects
Scope: agent | Listed Files: 350 (1.09M)

## agent (5 files, 41.5K)
- .gitignore | 728B 56L 12-28
- LICENSE | 10.5K 190L 12-28
- Makefile | 25.9K 610L 12-28
- project.json | 253B 13L 12-28 | json:dict(schema_version,name,version,+5)
- README.md | 4.2K 89L 12-28

## agent/bin (39 files, 162.8K)
- .gitignore | 13B 1L 06-25
- browser.py | 5.6K 157L 06-25 | cli; fn:is_browser_running,kill_browser_on_port,get_system_chrome,+1
- check_config.sh | 1.0K 22L 06-25
- cluster_exec.py | 2.7K 87L 12-28 | cli; fn:buildParser,main
- cluster_setup.py | 18.7K 471L 12-28 | cli; fn:get_local_ip,is_tailscale_active,get_local_tailscale_ip,+8
- cluster_status.py | 2.1K 67L 12-28 | cli; fn:buildParser,main
- compare_config.sh | 1.1K 29L 06-25
- compile_md.py | 2.1K 70L 12-28 | cli; fn:buildParser,main
- create_modelfile.py | 3.4K 81L 07-28 | cli; fn:main
- customize.py | 5.2K 138L 12-28 | cli; fn:promptRoutingStrategy,promptHostPaths,buildParser,+1
- destruct.py | 2.2K 68L 12-28 | cli; fn:buildParser,main
- env_instantiate.py | 4.7K 157L 12-28 | cli; fn:buildParser,main
- fetch_arena.py | 3.3K 90L 12-28 | cli; fn:buildParser,fetchLeaderboard,main
- fetch_hardware_state.py | 3.5K 91L 12-28 | cli; fn:get_ssh_key,build_parser,main
- gateway-logs.py | 2.9K 91L 12-28 | cli; fn:buildParser,main
- highlight.py | 1.4K 49L 12-28 | cli; fn:buildParser,main
- install_docker.sh | 3.5K 84L 06-27
- litellm_test.py | 5.4K 180L 12-28 | cli; fn:loadDotenvFile,loadProxyEnv,buildParser,+1
- magent.py | 8.1K 243L 12-28 | cli; fn:buildParser,collectDoctorReport,runDoctor,+3
- Makefile | 1.1K 30L 12-28
- newcode.py | 11.1K 329L 12-28 | cli; fn:diffFiles,processBlock,generateSetupOutput,+4
- newpwd.py | 758B 24L 06-25 | cli; fn:generate_password,main
- node_setup.py | 2.0K 60L 12-28 | cli; fn:main
- openclaw_releases.py | 8.0K 241L 10-15 | cli; fn:clean_bullet_text,is_relevant_change,extract_sections_from_markdown,+2
- openclaw_test.py | 5.0K 131L 12-28 | cli; fn:loadLocalEnv,resolveTestPrompt,buildParser,+1
- orchestrate.py | 1.8K 58L 12-28 | cli; fn:buildParser,main
- parse_prompts_gem.py | 4.4K 132L 12-28 | cli; fn:buildParser,formatTimestamp,main
- parse_prompts_oc.py | 8.0K 192L 10-14 | cli; fn:wrap_markdown,main
- postgres_analysis.py | 5.6K 170L 12-28 | cli; fn:buildParser,main
- profile_ssd_clusters.py | 3.3K 96L 12-28 | cli; fn:buildParser,buildTree,main
- pull_sync.py | 2.3K 73L 12-28 | cli; fn:buildParser,main
- render_templates.py | 1.4K 44L 08-06 | cli; fn:main
- requirements.txt | 236B 19L 07-31
- setup_plane.sh | 7.1K 170L 12-28
- sync_cluster.py | 2.5K 77L 06-25 | cli; fn:main
- sysprofile.py | 13.7K 428L 12-28 | cli; fn:platform_details,main
- todo.py | 1.4K 48L 12-28 | cli; fn:main
- verify_shutdown.py | 2.7K 84L 12-28 | cli; fn:buildParser,main
- wizard_cluster.py | 3.8K 117L 12-28 | cli; fn:buildParser,getRequiredSshKey,main

## agent/bin/demos (1 files, 5.9K)
- competitor_research.py | 5.9K 141L 06-25 | cli; fn:demo_searcher,demo_fetcher,demo_browser

## agent/bin/legacy (1 files, 8.6K)
- meta_sync.py | 8.6K 212L 06-25 | cli; fn:get_manifest_files,do_push,do_pull,+1

## agent/docs (9 files, 65.4K)
- AGENTS.md | 2.3K 39L 12-28
- AUDIT_ARGON_P0.md | 5.1K 80L 12-28
- CLI.md | 14.5K 327L 12-28
- CORE.files | 824B bin 08-15
- DECISIONS.md | 5.6K 106L 12-28
- DESIGN.md | 4.9K 84L 12-28
- INTERFACE.md | 18.7K 159L 12-28
- Makefile | 286B 9L 07-06
- MANIFEST.files | 13.3K bin 10-15

## agent/docs/legacy (13 files, 221.0K)
- AGENTS.md | 11.4K 246L 07-30
- ARCHITECTURE.md | 59.8K 1124L 10-14
- CHANGELOG.md | 14.9K 281L 09-18
- DEMOS.md | 1.7K 23L 06-25
- HOWTO.md | 23.4K 591L 09-18
- index.html | 8.2K 122L 12-27
- index.md | 4.4K 82L 07-05
- INFO.md | 909B 24L 06-26
- INSTALL.md | 61.8K 1195L 12-28
- LLM.md | 13.0K 234L 08-06
- PLANES.md | 10.4K 201L 08-02
- SERVICES.md | 8.5K 215L 08-02
- TIERS.md | 2.6K 55L 08-02

## agent/features (2 files, 4.1K)
- DECISIONS.md | 2.1K 36L 08-07
- DESIGN.md | 2.0K 23L 08-07

## agent/features/clawdisk/bin (2 files, 23.0K)
- clawdisk_setup.py | 17.0K 451L 12-28 | cli; fn:setup_clawdisk
- scandisk.py | 6.0K 164L 09-16 | cli; cls:ScanTimeout(0m); fn:get_dir_size,find_large_directories,main

## agent/features/clawdisk/docs (2 files, 5.8K)
- DECISIONS.md | 3.4K 36L 08-07
- DESIGN.md | 2.3K 30L 08-07

## agent/features/kasa/assets/collectors/telegraf (1 files, 1012B)
- kasa.conf | 1012B 32L 08-07

## agent/features/kasa/assets/visualizers/grafana/dashboards (1 files, 242B)
- dashboards.yaml | 242B 12L 08-04

## agent/features/kasa/assets/visualizers/grafana/dashboards/kasa (1 files, 17.5K)
- dashboard.json | 17.5K 748L 08-07 | json:dict(__elements,__requires,annotations,+18)

## agent/features/kasa/assets/visualizers/grafana/datasources (1 files, 207B)
- datasources.yaml | 207B 12L 08-04

## agent/features/kasa/bin (9 files, 37.2K)
- disk_telemetry.py | 3.4K 106L 12-28 | cli; fn:getAttachedUuids,main
- gpu_telemetry.py | 5.8K 158L 08-06 | cli; fn:get_host_ram_mb,get_host_cpu_util,poll_nvidia,+1
- kasa_alert.sh | 1.3K 46L 08-04
- manage_electricity_price.py | 4.9K 133L 08-07 | cli; fn:parse_args,dump_history,verify_write,+1
- power_kasa.py | 9.2K 259L 12-28 | cli; cls:_FallbackDeviceType(0m),_FallbackModule(0m),+1; fn:get_hardware_registry,save_device_registry,emit_hardware_metadata,+4
- ssd_info.sh | 878B 28L 08-10
- stress.py | 5.4K 172L 12-28 | cli; fn:getKasaWatts,getNodeCpuCount,buildCpuSteps,+2
- test_gpu_telemetry.py | 3.4K 83L 08-05 | cli; cls:TestGpuTelemetry(3m:test_poll_nvidia,test_poll_nvidia_unified_memory,test_poll_amd_sysfs)
- test_power_kasa.py | 2.9K 97L 08-05 | cli; cls:FakeEnergyModule(0m),FakePlug(0m),+4

## agent/features/kasa/data (1 files, 1.1K)
- alerts.yaml | 1.1K 30L 08-04

## agent/features/kasa/docs (4 files, 8.6K)
- AGENTS.md | 1.1K 34L 08-04
- DESIGN.md | 3.0K 69L 08-04
- IMPLEMENTATION.md | 2.5K 57L 08-08
- ROADMAP.md | 1.9K 47L 08-05

## agent/lib/python/mxy/agent/core (6 files, 72.5K)
- __init__.py | 230B 7L 12-28
- ClusterSyncer.py | 27.8K 736L 12-28 | ✓test; cls:ClusterSyncer(9m:resolveSshKey,loadProfile,buildGitProbeCmd,parseProbeOutput,probeNodeRepos,checkShaParity,renderSummaryTable,syncCluster,+1)
- EnvInstantiator.py | 9.1K 250L 12-28 | ✓test; cls:EnvInstantiator(3m:generatePassword,instantiateDir,instantiateAll)
- HostPaths.py | 10.0K 258L 12-28 | ✓test; cls:HostPaths(10m:isNestedInProjects,inferAgentRoot,resolveParentDir,resolveProjectsDir,resolveWorkspace,resolveConfigDir,resolveExternalDir,resolveSecretsDir,+2)
- NodeOrchestrator.py | 18.3K 462L 12-28 | ✓test; cls:NodeOrchestrator(5m:tierWeight,isAmdApuLinux,loadServicesMap,writeClusterDns,reconcile)
- SecretStore.py | 7.1K 200L 12-28 | ✓test; cls:SecretStore(8m:scopeKey,secretPath,legacyPath,ensureDir,loadScope,saveScope,deleteScope,migrateTree)

## agent/lib/python/mxy/agent/hardware (4 files, 17.8K)
- __init__.py | 234B 7L 12-28
- ComputeNode.py | 9.9K 257L 12-28 | ✓test; cls:ComputeNode(3m:cpus,hardwareSpecs,updateData)
- Device.py | 2.0K 52L 12-28 | ✓test; cls:Device(5m:ip,info,macAddress,plugs,mounts)
- HardwareRegistry.py | 5.7K 154L 12-28 | ✓test; cls:HardwareRegistry(7m:hardwareDir,loadRaw,saveDevice,buildDevice,loadDevices,findNode,mapProfileNodes)

## agent/lib/python/mxy/agent/services (2 files, 6.6K)
- __init__.py | 234B 7L 12-28
- ServiceProbe.py | 6.4K 179L 12-28 | ✓test; cls:ServiceProbe(5m:fromProviderSpec,resolveLogPath,status,isRunning,logs)

## agent/lib/python/mxy/agent/taxonomy (4 files, 39.7K)
- __init__.py | 234B 7L 12-28
- ClusterPlanner.py | 8.7K 256L 12-28 | ✓test; cls:ClusterPlanner(1m:updateCluster)
- DocCompiler.py | 18.2K 432L 12-28 | ✓test; cls:DocCompiler(5m:normalizeLists,parseAst,toHtml,compileFile,compileCatalog)
- ServiceCatalog.py | 12.5K 339L 12-28 | ✓test; cls:ServiceCatalog(7m:rootDir,loadStructure,subpath,validate,destructure,backupFile,saveFile)

## agent/services (1 files, 474B)
- .gitignore | 474B 30L 12-28

## agent/services/acoustic-runners (1 files, 252B)
- Makefile | 252B 9L 12-28

## agent/services/acoustic-runners/stableaudio (4 files, 2.3K)
- docker-compose.amd.yml | 196B 7L 09-13
- docker-compose.nvidia.yml | 199B 9L 09-13
- docker-compose.yml | 762B 25L 09-13
- Makefile | 1.2K 31L 12-28

## agent/services/browsers (2 files, 1.5K)
- index.md | 1.2K 35L 08-02
- Makefile | 247B 9L 12-28

## agent/services/browsers/agentbrowser (1 files, 874B)
- index.md | 874B 18L 08-02

## agent/services/browsers/browseruse (3 files, 4.6K)
- docker-compose.yml | 2.3K 45L 08-04
- index.md | 1.1K 22L 08-02
- Makefile | 1.2K 29L 12-28

## agent/services/browsers/hyperbrowser (1 files, 816B)
- index.md | 816B 18L 08-02

## agent/services/browsers/lavague (1 files, 892B)
- index.md | 892B 19L 08-02

## agent/services/browsers/skyvern (1 files, 875B)
- index.md | 875B 17L 08-02

## agent/services/browsers/stagehand (1 files, 844B)
- index.md | 844B 17L 08-02

## agent/services/browsers/steel (1 files, 880B)
- index.md | 880B 19L 08-02

## agent/services/caches (1 files, 2.2K)
- index.md | 2.2K 45L 08-02

## agent/services/caches/context-lakes (1 files, 1.1K)
- index.md | 1.1K 22L 08-02

## agent/services/caches/convex (1 files, 1.0K)
- index.md | 1.0K 20L 08-02

## agent/services/caches/memcached (1 files, 1.1K)
- index.md | 1.1K 21L 08-02

## agent/services/caches/memori (1 files, 1.1K)
- index.md | 1.1K 21L 08-02

## agent/services/caches/redis (3 files, 4.1K)
- docker-compose.yml | 1.5K 30L 06-25
- index.md | 1.4K 27L 08-02
- Makefile | 1.2K 28L 12-28

## agent/services/caches/turso (1 files, 1.1K)
- index.md | 1.1K 20L 08-02

## agent/services/ci (2 files, 427B)
- index.md | 182B 24L 08-02
- Makefile | 245B 9L 12-28

## agent/services/ci/bitbucket-pipelines (1 files, 56B)
- index.md | 56B 3L 08-02

## agent/services/ci/buildkite (1 files, 36B)
- index.md | 36B 3L 08-02

## agent/services/ci/drone (1 files, 34B)
- index.md | 34B 3L 08-02

## agent/services/ci/github-actions (1 files, 46B)
- index.md | 46B 3L 08-02

## agent/services/ci/gitlab-ci (1 files, 39B)
- index.md | 39B 3L 08-02

## agent/services/ci/jenkins (1 files, 32B)
- index.md | 32B 3L 08-02

## agent/services/ci/woodpecker (1 files, 41B)
- index.md | 41B 3L 08-02

## agent/services/collectors (2 files, 1.1K)
- index.md | 918B 28L 08-02
- Makefile | 248B 9L 12-28

## agent/services/collectors/datadog-agent (1 files, 44B)
- index.md | 44B 3L 08-02

## agent/services/collectors/grafana-alloy (1 files, 44B)
- index.md | 44B 3L 08-02

## agent/services/collectors/opentelemetry-collector (1 files, 64B)
- index.md | 64B 3L 08-02

## agent/services/collectors/prometheus-agent (1 files, 50B)
- index.md | 50B 3L 08-02

## agent/services/collectors/telegraf (5 files, 5.4K)
- docker-compose.yml | 1.3K 35L 12-28
- Dockerfile | 747B 19L 08-07
- index.md | 555B 13L 08-02
- Makefile | 1.2K 28L 12-28
- telegraf.conf | 1.5K 47L 08-07

## agent/services/collectors/vector (1 files, 30B)
- index.md | 30B 3L 08-02

## agent/services/diffusion-runners (1 files, 254B)
- Makefile | 254B 9L 12-28

## agent/services/diffusion-runners/comfyui (4 files, 3.0K)
- docker-compose.amd.yml | 193B 7L 09-13
- docker-compose.nvidia.yml | 196B 9L 09-13
- docker-compose.yml | 1.3K 33L 09-13
- Makefile | 1.3K 33L 12-28

## agent/services/events (2 files, 334B)
- index.md | 94B 12L 08-02
- Makefile | 240B 9L 12-28

## agent/services/events/hookdeck (1 files, 34B)
- index.md | 34B 3L 08-02

## agent/services/events/ngrok (1 files, 45B)
- index.md | 45B 3L 08-02

## agent/services/events/svix (1 files, 26B)
- index.md | 26B 3L 08-02

## agent/services/fetchers (2 files, 1.5K)
- index.md | 1.2K 33L 08-02
- Makefile | 240B 9L 12-28

## agent/services/fetchers/browseai (1 files, 786B)
- index.md | 786B 17L 08-02

## agent/services/fetchers/crawl4ai (3 files, 4.4K)
- docker-compose.yml | 2.2K 49L 08-04
- index.md | 969B 19L 08-02
- Makefile | 1.2K 30L 12-28

## agent/services/fetchers/firecrawl (1 files, 889B)
- index.md | 889B 18L 08-02

## agent/services/fetchers/jinareader (1 files, 854B)
- index.md | 854B 18L 08-02

## agent/services/fetchers/octoparse (1 files, 812B)
- index.md | 812B 17L 08-02

## agent/services/fetchers/scrapegraphai (1 files, 840B)
- index.md | 840B 18L 08-02

## agent/services/fetchers/zyte (1 files, 851B)
- index.md | 851B 18L 08-02

## agent/services/forwarders (2 files, 560B)
- index.md | 360B 13L 08-02
- Makefile | 200B 7L 12-28

## agent/services/forwarders/fluentbit (4 files, 4.1K)
- docker-compose.yml | 711B 20L 12-28
- fluent-bit.conf | 2.0K 54L 08-04
- index.md | 347B 9L 08-02
- Makefile | 1.1K 27L 12-28

## agent/services/forwarders/logstash (1 files, 44B)
- index.md | 44B 3L 08-02

## agent/services/forwarders/vector (1 files, 39B)
- index.md | 39B 3L 08-02

## agent/services/gateways (1 files, 2.9K)
- index.md | 2.9K 72L 08-02

## agent/services/gateways/claudecode (1 files, 1.2K)
- index.md | 1.2K 22L 08-02

## agent/services/gateways/knolliai (1 files, 1.1K)
- index.md | 1.1K 21L 08-02

## agent/services/gateways/manisai (1 files, 1.0K)
- index.md | 1.0K 21L 08-02

## agent/services/gateways/moltis (1 files, 1.3K)
- index.md | 1.3K 24L 08-02

## agent/services/gateways/n8n (1 files, 1.2K)
- index.md | 1.2K 22L 08-02

## agent/services/gateways/nanobot (1 files, 1.1K)
- index.md | 1.1K 21L 08-02

## agent/services/gateways/nanoclaw (1 files, 1.2K)
- index.md | 1.2K 23L 08-02

## agent/services/gateways/nullclaw (1 files, 1.1K)
- index.md | 1.1K 21L 08-02

## agent/services/gateways/openclaw (7 files, 37.8K)
- .gitignore | 8B 1L 06-25
- auto_approve.py | 4.7K 132L 07-04 | cli; fn:is_headless,get_pending_uuids,main
- docker-compose.yml | 3.2K 59L 08-03
- index.md.fixme | 4.9K bin 06-25
- index.template.md | 344B 12L 06-25
- Makefile | 8.6K 176L 12-28
- patch_routing.py | 16.1K 401L 12-28 | fn:setdefault_path

## agent/services/gateways/openclaw/bin (1 files, 8B)
- .gitignore | 8B 1L 06-25

## agent/services/gateways/openclaw/modules/routing (3 files, 12.0K)
- lexical_predictive.js | 7.0K 143L 10-14
- pass_through.js | 553B 12L 07-02
- semantic_predictive.js | 4.4K 118L 07-26

## agent/services/gateways/picoclaw (1 files, 1.1K)
- index.md | 1.1K 20L 08-02

## agent/services/gateways/trustclaw (1 files, 1.2K)
- index.md | 1.2K 22L 08-02

## agent/services/gateways/zeroclaw (1 files, 1.2K)
- index.md | 1.2K 23L 08-02

## agent/services/graphdbs (1 files, 243B)
- Makefile | 243B 9L 12-28

## agent/services/graphdbs/neo4j (2 files, 2.2K)
- docker-compose.yml | 1.0K 34L 08-07
- Makefile | 1.1K 29L 12-28

## agent/services/iam (2 files, 327B)
- index.md | 100B 12L 08-02
- Makefile | 227B 9L 12-28

## agent/services/iam/authelia (1 files, 34B)
- index.md | 34B 3L 08-02

## agent/services/iam/authentik (1 files, 36B)
- index.md | 36B 3L 08-02

## agent/services/iam/keycloak (1 files, 34B)
- index.md | 34B 3L 08-02

## agent/services/ingresses (1 files, 237B)
- Makefile | 237B 9L 12-28

## agent/services/loggers (1 files, 853B)
- index.md | 853B 24L 08-02

## agent/services/loggers/graylog (1 files, 1.1K)
- index.md | 1.1K 22L 08-02

## agent/services/loggers/loki (1 files, 1.1K)
- index.md | 1.1K 21L 08-02

## agent/services/loggers/opensearch (1 files, 1.1K)
- index.md | 1.1K 22L 08-02

## agent/services/loggers/quickwit (1 files, 1.4K)
- index.md | 1.4K 26L 08-02

## agent/services/loggers/signoz (1 files, 1.4K)
- index.md | 1.4K 25L 07-19

## agent/services/loggers/victorialogs (3 files, 4.1K)
- docker-compose.yml | 1.4K 31L 08-04
- index.md | 1.5K 28L 08-02
- Makefile | 1.2K 30L 12-28

## agent/services/networks (1 files, 1.4K)
- index.md | 1.4K 27L 08-02

## agent/services/networks/cloudflare-tunnels (1 files, 1.4K)
- index.md | 1.4K 25L 08-02

## agent/services/networks/tailscale (3 files, 6.9K)
- docker-compose.yml | 1.9K 40L 08-04
- index.md | 2.8K 49L 08-02
- Makefile | 2.2K 49L 12-28

## agent/services/networks/zerotier (1 files, 1.5K)
- index.md | 1.5K 28L 08-02

## agent/services/proxies (1 files, 1.4K)
- index.md | 1.4K 37L 08-02

## agent/services/proxies/bifrost (1 files, 1.4K)
- index.md | 1.4K 26L 08-02

## agent/services/proxies/helicone (1 files, 1.4K)
- index.md | 1.4K 26L 08-02

## agent/services/proxies/litellm (8 files, 48.9K)
- .gitignore | 13B 1L 06-25
- config.yaml | 6.4K 162L 10-14
- docker-compose.yml | 3.1K 54L 08-07
- index.md | 1.7K 31L 08-02
- Makefile | 2.0K 49L 12-28
- utterances-agents.yaml | 9.7K 219L 07-28
- utterances-interests.yaml | 12.8K 175L 10-14
- utterances-tiers.yaml | 13.2K 184L 07-17

## agent/services/proxies/litellm/advanced (6 files, 21.2K)
- entrypoint.sh | 434B 12L 06-25
- generate_router.py | 2.8K 83L 07-25 | cli; fn:main
- patch_entrypoint.py | 5.0K 107L 08-10 | cli; cls:ToolCallInterceptor(1m:async_post_call_success_hook); fn:chunked_encode_queries
- plot_clusters.py | 5.8K 171L 07-25 | cli; fn:load_local_env,fetch_embeddings,main
- test_thresholds.py | 5.7K 164L 07-25 | cli; fn:load_local_env,fetch_embeddings,cosine_similarity,+1
- upgrade_proxy.sh | 1.5K 55L 06-25

## agent/services/proxies/manifest (1 files, 1.5K)
- index.md | 1.5K 26L 08-02

## agent/services/proxies/openrouter (1 files, 1.5K)
- index.md | 1.5K 26L 08-02

## agent/services/proxies/portkey (1 files, 1.4K)
- index.md | 1.4K 25L 08-02

## agent/services/proxies/truefoundry (1 files, 1.4K)
- index.md | 1.4K 24L 08-02

## agent/services/queues (2 files, 344B)
- index.md | 104B 15L 08-02
- Makefile | 240B 9L 12-28

## agent/services/queues/kafka (1 files, 35B)
- index.md | 35B 3L 08-02

## agent/services/queues/nats (1 files, 26B)
- index.md | 26B 3L 08-02

## agent/services/queues/rabbitmq (1 files, 34B)
- index.md | 34B 3L 08-02

## agent/services/queues/redis-streams (1 files, 44B)
- index.md | 44B 3L 08-02

## agent/services/reldbs/postgres (3 files, 5.6K)
- docker-compose.yml | 2.7K 48L 08-07
- init-roles.sh | 1.2K 29L 08-07
- Makefile | 1.7K 37L 12-28

## agent/services/runners (1 files, 3.2K)
- index.md | 3.2K 66L 08-02

## agent/services/runners/gpt4all (1 files, 998B)
- index.md | 998B 18L 08-02

## agent/services/runners/jan (1 files, 913B)
- index.md | 913B 19L 08-02

## agent/services/runners/koboldcpp (1 files, 1012B)
- index.md | 1012B 18L 08-02

## agent/services/runners/llamacpp (1 files, 1.1K)
- index.md | 1.1K 22L 08-02

## agent/services/runners/lmstudio (1 files, 1.0K)
- index.md | 1.0K 20L 08-02

## agent/services/runners/localai (1 files, 1.1K)
- index.md | 1.1K 21L 08-02

## agent/services/runners/msty (1 files, 888B)
- index.md | 888B 19L 08-02

## agent/services/runners/ollama (5 files, 15.8K)
- .gitignore | 11B 3L 08-04
- index.md | 1.2K 22L 08-02
- install.sh | 4.2K 110L 08-05
- Makefile | 5.6K 141L 12-28
- pull_models.py | 4.7K 143L 12-28 | cli; fn:pull_one_model,prewarm_model,main

## agent/services/runners/textgenwebui (1 files, 980B)
- index.md | 980B 19L 08-02

## agent/services/runners/vllm (1 files, 1.1K)
- index.md | 1.1K 22L 08-02

## agent/services/sandboxes (1 files, 672B)
- index.md | 672B 24L 08-02

## agent/services/sandboxes/docker (1 files, 1.2K)
- index.md | 1.2K 23L 08-02

## agent/services/sandboxes/docker-dood (4 files, 4.1K)
- docker-compose.yml | 1.2K 29L 08-04
- index.md | 1.2K 22L 08-02
- index.md.fixme | 1.1K bin 06-25
- Makefile | 659B 19L 12-28

## agent/services/sandboxes/e2b (1 files, 24B)
- index.md | 24B 3L 08-02

## agent/services/sandboxes/firecracker (1 files, 40B)
- index.md | 40B 3L 08-02

## agent/services/sandboxes/gvisor (2 files, 676B)
- index.md | 30B 3L 08-02
- Makefile | 646B 18L 12-28

## agent/services/searchers (2 files, 378B)
- index.md | 138B 21L 08-02
- Makefile | 240B 9L 12-28

## agent/services/searchers/brave (1 files, 39B)
- index.md | 39B 3L 08-02

## agent/services/searchers/exa (1 files, 24B)
- index.md | 24B 3L 08-02

## agent/services/searchers/linkup (1 files, 30B)
- index.md | 30B 3L 08-02

## agent/services/searchers/parallelai (1 files, 46B)
- index.md | 46B 3L 08-02

## agent/services/searchers/searxng (3 files, 3.6K)
- docker-compose.yml | 1.8K 40L 08-04
- index.md | 32B 3L 08-02
- Makefile | 1.8K 32L 12-28

## agent/services/searchers/searxng/config (1 files, 90B)
- settings.yml | 90B 7L 06-25

## agent/services/searchers/tavily (1 files, 30B)
- index.md | 30B 3L 08-02

## agent/services/secrets (2 files, 371B)
- index.md | 125B 15L 08-02
- Makefile | 246B 9L 12-28

## agent/services/secrets/bitwarden (1 files, 52B)
- index.md | 52B 3L 08-02

## agent/services/secrets/doppler (1 files, 32B)
- index.md | 32B 3L 08-02

## agent/services/secrets/infisical (1 files, 36B)
- index.md | 36B 3L 08-02

## agent/services/secrets/vault (1 files, 38B)
- index.md | 38B 3L 08-02

## agent/services/speech-runners (1 files, 248B)
- Makefile | 248B 9L 12-28

## agent/services/speech-runners/kokoro (2 files, 1.6K)
- docker-compose.yml | 629B 22L 09-13
- Makefile | 999B 26L 12-28

## agent/services/tracers (2 files, 372B)
- index.md | 125B 15L 08-02
- Makefile | 247B 9L 12-28

## agent/services/tracers/langfuse (1 files, 34B)
- index.md | 34B 3L 08-02

## agent/services/tracers/opentelemetry (1 files, 63B)
- index.md | 63B 3L 08-02

## agent/services/tracers/phoenix (1 files, 32B)
- index.md | 32B 3L 08-02

## agent/services/tracers/signoz (1 files, 30B)
- index.md | 30B 3L 08-02

## agent/services/tsdbs (2 files, 1.4K)
- index.md | 1.1K 32L 08-02
- Makefile | 246B 9L 12-28

## agent/services/tsdbs/greptimedb (1 files, 387B)
- index.md | 387B 10L 08-02

## agent/services/tsdbs/influxdb (1 files, 353B)
- index.md | 353B 10L 08-02

## agent/services/tsdbs/m3db (1 files, 26B)
- index.md | 26B 3L 08-02

## agent/services/tsdbs/prometheus (1 files, 454B)
- index.md | 454B 11L 08-02

## agent/services/tsdbs/questdb (1 files, 423B)
- index.md | 423B 11L 08-02

## agent/services/tsdbs/timescaledb (1 files, 490B)
- index.md | 490B 12L 08-02

## agent/services/tsdbs/victoriametrics (3 files, 3.0K)
- docker-compose.yml | 1.0K 27L 08-05
- index.md | 890B 18L 08-02
- Makefile | 1.2K 28L 12-28

## agent/services/vcses (2 files, 289B)
- index.md | 48B 3L 08-02
- Makefile | 241B 9L 12-28

## agent/services/vectordbs (1 files, 245B)
- Makefile | 245B 9L 12-28

## agent/services/vectordbs/qdrant (2 files, 1.4K)
- docker-compose.yml | 468B 19L 08-07
- Makefile | 998B 27L 12-28

## agent/services/visualizers (2 files, 1.3K)
- index.md | 1.0K 30L 08-02
- Makefile | 247B 9L 12-28

## agent/services/visualizers/chronograf (1 files, 38B)
- index.md | 38B 3L 08-02

## agent/services/visualizers/grafana (3 files, 3.6K)
- docker-compose.yml | 2.0K 46L 12-28
- index.md | 575B 13L 08-02
- Makefile | 1.1K 27L 12-28

## agent/services/visualizers/kibana (1 files, 30B)
- index.md | 30B 3L 08-02

## agent/services/visualizers/openobserve (1 files, 40B)
- index.md | 40B 3L 08-02

## agent/services/visualizers/perses (1 files, 30B)
- index.md | 30B 3L 08-02

## agent/services/visualizers/signoz (1 files, 30B)
- index.md | 30B 3L 08-02

## agent/tests/python/mxy/agent/core (5 files, 43.4K)
- TestClusterSyncer.py | 13.4K 352L 12-28 | cli; cls:TestClusterSyncer(11m)
- TestEnvInstantiator.py | 7.2K 164L 12-28 | cli; cls:TestEnvInstantiator(6m)
- TestHostPaths.py | 8.0K 199L 12-28 | cli; cls:TestHostPaths(12m)
- TestNodeOrchestrator.py | 9.1K 230L 12-28 | cli; cls:TestNodeOrchestrator(7m)
- TestSecretStore.py | 5.7K 128L 12-28 | cli; cls:TestSecretStore(7m)

## agent/tests/python/mxy/agent/hardware (3 files, 16.2K)
- TestComputeNode.py | 6.7K 183L 12-28 | cli; cls:TestComputeNode(6m)
- TestDevice.py | 2.7K 82L 12-28 | cli; cls:TestDevice(5m)
- TestHardwareRegistry.py | 6.8K 144L 12-28 | cli; cls:TestHardwareRegistry(7m)

## agent/tests/python/mxy/agent/services (1 files, 5.7K)
- TestServiceProbe.py | 5.7K 152L 12-28 | cli; cls:TestServiceProbe(7m)

## agent/tests/python/mxy/agent/taxonomy (3 files, 22.1K)
- TestClusterPlanner.py | 7.3K 192L 12-28 | cli; cls:TestClusterPlanner(5m)
- TestDocCompiler.py | 7.2K 180L 12-28 | cli; cls:TestDocCompiler(7m)
- TestServiceCatalog.py | 7.6K 183L 12-28 | cli; cls:TestServiceCatalog(8m)
