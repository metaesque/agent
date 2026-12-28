# Meta(Agent)

Meta(Agent) is a modular, local-first orchestration framework for deploying and
operating personal AI agent infrastructure across single laptops and multi-node
compute clusters. Published under the Apache 2.0 license inside the Metaxy
ecosystem (Python package mxy.agent, CLI magent, local port 7713), Meta(Agent)
automates hardware profiling, provider selection, isolated secret storage,
container and bare-metal service lifecycles, and cross-cluster Git commit
parity.

## Architecture and Host Geometry

Meta(Agent) separates public orchestration mechanisms from private operator
personas, credentials, and runtime state across four host boundaries:

- **Uniform Framework Tree:** Every laptop, control node, and headless compute
  node places the Metaxy workspace root at workspace/src/projects and this
  framework at workspace/src/projects/agent (with an optional parent repo
  compatibility symlink).
- **Isolated 0600 SecretStore:** Raw API keys and generated passwords live
  outside agent workspace mounts under ~/.config/mxy/agent/secrets/ as mode
  0600 per-scope JSON files managed by mxy.agent.core.SecretStore.
- **Private Local Overlays:** Hardware registries, custom Grafana dashboards,
  and private operator metadata reside in an untracked local overlay directory
  resolved via mxy.agent.core.HostPaths.
- **Cluster SHA Parity Gate:** Distributed pulls and status checks verify
  tracked-only worktree cleanliness and cross-node HEAD commit SHA equality
  across metaxy and agent using mxy.agent.core.ClusterSyncer.

## Python Package Structure

All library modules reside under lib/python/mxy/agent/ with 1:1 Seatbelt unit
test suites under tests/python/mxy/agent/:

- **mxy.agent.core:** Zero-CWD path resolution (HostPaths), isolated 0600
  credential persistence (SecretStore), dotenv template rendering
  (EnvInstantiator), provider symlink and cluster DNS reconciliation
  (NodeOrchestrator), and cross-node Git parity verification (ClusterSyncer).
- **mxy.agent.hardware:** Typed infrastructure asset models (Device and
  ComputeNode) and zero-CWD hardware JSON discovery (HardwareRegistry).
- **mxy.agent.taxonomy:** Modular service, plane, and tier catalog loading and
  validation (ServiceCatalog), plane-eviction provider matrix planning
  (ClusterPlanner), and documentation compilation (DocCompiler).
- **mxy.agent.services:** Provider-agnostic operational health and log
  inspection across Docker containers and bare-metal daemons (ServiceProbe).

## Functional Planes and Service Categories

Meta(Agent) partitions 28 interchangeable service categories across four
functional planes (Control, Compute, Execution, and Archive) scaling from Tier
0 single-laptop deployments to Tier 4 multi-node clusters:

- **Orchestration and Routing:** AI Gateways (OpenClaw, Moltis, n8n), AI
  Proxies (LiteLLM, Bifrost, OpenRouter), and Reverse Proxy Ingresses (Caddy,
  Traefik, Nginx).
- **Inference Execution:** Bare-metal and containerized LLM Runners (Ollama,
  vLLM, llama.cpp), Diffusion Runners (ComfyUI), Speech Runners (Kokoro), and
  Acoustic Runners (Stable Audio).
- **Data and State:** Relational Databases (PostgreSQL, SQLite), Vector
  Databases (Qdrant, Milvus, Weaviate), Graph Databases (Neo4j), and Real-Time
  Caches (Redis, Turso).
- **Containment and Identity:** Execution Sandboxes (gVisor, Docker DooD,
  Firecracker), Overlay Networks (Tailscale, ZeroTier), Secrets Managers
  (Doppler, Vault), and IAM Gatekeepers (Authelia, Authentik, Keycloak).
- **Web and Workflow Tooling:** Web Searchers (SearXNG, Tavily, Exa), Web
  Fetchers (Crawl4AI, Firecrawl), Browser Automation (Browser Use, Stagehand),
  Message Queues (RabbitMQ, NATS), Event Gateways (Hookdeck), VCS (Gitea), and
  CI Pipelines (Woodpecker).
- **Observability:** Log Aggregators (VictoriaLogs, Loki), Log Forwarders
  (Fluent Bit), Time-Series Databases (VictoriaMetrics), Metrics Collectors
  (Telegraf), Visualizers (Grafana), and Distributed Tracers (SigNoz,
  Langfuse).

## Quick Verification

Run the offline Seatbelt unit test suite from the Metaxy workspace root or from
inside agent/:

```bash
make -C agent test
```

Inspect cross-cluster Git commit parity or fast-forward all configured cluster
nodes from the control node:

```bash
make -C agent status
make -C agent pull
```
