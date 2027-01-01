"""Cluster plane-eviction and matrix-driven service provider assignment."""

from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set

from mxy.agent import core  # NodeOrchestrator

from .ServiceCatalog import ServiceCatalog


class ClusterPlanner:
    """Reconciles cluster node planes and assigns matrix or fallback providers."""

    DEFAULT_ORDER: Sequence[str] = ("cost", "safety", "resources")
    DEFAULT_FALLBACKS: Mapping[str, str] = {
        "gateway": "openclaw",
        "proxy": "litellm",
        "logger": "victorialogs",
        "forwarder": "fluentbit",
        "tsdb": "victoriametrics",
        "collector": "telegraf",
        "visualizer": "grafana",
        "cache": "redis",
        "reldb": "postgres",
        "vectordb": "qdrant",
        "graphdb": "neo4j",
        "runner": "ollama",
        "diffusion-runner": "comfyui",
        "speech-runner": "kokoro",
        "acoustic-runner": "stableaudio",
        "browser": "browseruse",
        "fetcher": "crawl4ai",
        "searcher": "searxng",
        "ci": "woodpecker",
        "vcs": "gitea",
        "network": "tailscale",
        "proxy-reverse": "caddy",
        "ingress": "caddy",
        "iam": "authelia",
        "secret": "doppler",
        "event": "hookdeck",
        "queue": "rabbitmq",
        "tracer": "signoz",
    }

    def __init__(
        self,
        catalog: Optional[ServiceCatalog] = None,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> None:
        """Bind ServiceCatalog instance used for plane and matrix lookups."""
        self.catalog: ServiceCatalog = catalog or ServiceCatalog(
            agent_root=agent_root, environ=environ
        )

    @staticmethod
    def isSparkGb10(hw: Mapping[str, Any]) -> bool:
        """Return True when node hardware identifies an NVIDIA GB10/Blackwell host."""
        if str(hw.get("os") or "") != "Linux":
            return False
        gpu = str(hw.get("gpu_detected") or "").upper()
        return "GB10" in gpu or "BLACKWELL" in gpu or "DGX SPARK" in gpu

    @staticmethod
    def _upsertNode(
        nodes: List[Dict[str, Any]],
        current_hostname: str,
        tier: int | str,
        planes: Sequence[str],
        hardware_info: Mapping[str, Any],
        require_wan: bool,
        is_headless: bool,
        order_prefs: Sequence[str],
    ) -> Dict[str, Any]:
        """Insert or update the target node record inside profile['nodes']."""
        node = next(
            (n for n in nodes if n.get("hostname") == current_hostname), None
        )
        if node is None:
            node = {"hostname": current_hostname, "hardware": {}}
            nodes.append(node)

        hw = dict(node.get("hardware") or {})
        hw.update(dict(hardware_info))
        hw["headless"] = bool(is_headless)

        node["tier"] = tier
        node["planes"] = [str(p) for p in planes]
        node["order_prefs"] = [str(o) for o in order_prefs]
        node["require_wan"] = bool(require_wan)
        node["hardware"] = hw
        return node

    @staticmethod
    def _evictPlanes(
        nodes: Sequence[Dict[str, Any]],
        current_hostname: str,
        claimed_planes: Sequence[str],
    ) -> None:
        """Evict non-compute claimed planes from older cluster node records."""
        claimed = set(claimed_planes)
        for other in nodes:
            if other.get("hostname") == current_hostname:
                continue
            other["planes"] = [
                p
                for p in (other.get("planes") or [])
                if p not in claimed or p == "compute"
            ]

    @staticmethod
    def _assignServices(
        node: Mapping[str, Any],
        all_planes: Mapping[str, Any],
        service_routing: Mapping[str, Any],
    ) -> Set[str]:
        """Compute assigned service UIDs for one node from planes and invariants."""
        assigned: Set[str] = set()
        hostname = str(node.get("hostname") or "")
        n_planes = list(node.get("planes") or [])

        for plane in n_planes:
            plane_cfg = all_planes.get(plane)
            if not isinstance(plane_cfg, Mapping):
                continue
            for svc_key in plane_cfg.get("services") or []:
                if plane == "compute" and svc_key in service_routing:
                    route_val = service_routing[svc_key]
                    if isinstance(route_val, list):
                        if hostname in route_val:
                            assigned.add(str(svc_key))
                    elif route_val == hostname:
                        assigned.add(str(svc_key))
                else:
                    assigned.add(str(svc_key))

        if node.get("require_wan", False):
            assigned.add("network")

        assigned.add("forwarder")
        if core.NodeOrchestrator.tierWeight(node.get("tier", 0)) >= 1:
            assigned.add("collector")
        return assigned

    @classmethod
    def _resolveProvider(
        cls,
        svc_key: str,
        svc_data: Mapping[str, Any],
        node: Mapping[str, Any],
        default_order: Sequence[str],
    ) -> Optional[Dict[str, Any]]:
        """Select provider UID and bare-metal flag from matrix or defaults."""
        hw = node.get("hardware") or {}
        n_os = str(hw.get("os") or "Linux")
        headless = bool(hw.get("headless", False))
        n_wan = bool(node.get("require_wan", False))
        n_planes = list(node.get("planes") or [])
        n_order = ",".join(str(x) for x in (node.get("order_prefs") or default_order))

        raw_tier = node.get("tier", 0)
        tier_num = core.NodeOrchestrator.tierWeight(raw_tier)
        tier_keys = (
            f"tier-{raw_tier}",
            f"tier-{str(raw_tier).lower()}",
            f"tier-{tier_num}",
        )

        prov_uid: Optional[str] = None
        metal = False
        if svc_key == "runner" and node.get("runner_provider"):
            prov_uid = str(node["runner_provider"]).strip()
            metal = prov_uid == "ollama"

        matrix = svc_data.get("matrix")
        if not prov_uid and isinstance(matrix, Mapping):
            for t_key in tier_keys:
                os_map = matrix.get(t_key)
                if isinstance(os_map, Mapping) and isinstance(
                    os_map.get(n_os), Mapping
                ):
                    decision = os_map[n_os].get(n_order)
                    if isinstance(decision, Mapping) and decision.get("uid"):
                        prov_uid = str(decision["uid"])
                        metal = bool(decision.get("metal", False))
                        break

        if not prov_uid:
            if svc_key == "sandbox":
                is_3e = str(raw_tier).strip().upper() == "3E"
                has_runsc = bool(hw.get("runsc_available"))
                prov_uid = (
                    "gvisor"
                    if (n_os == "Linux" and (is_3e or has_runsc))
                    else "docker-dood"
                )
            elif (
                svc_key == "runner"
                and "compute" in n_planes
                and "control" not in n_planes
                and cls.isSparkGb10(hw)
            ):
                prov_uid = "vllm"
                metal = False
            else:
                prov_uid = cls.DEFAULT_FALLBACKS.get(svc_key)
            if svc_key == "runner" and prov_uid == "ollama":
                metal = True
            elif svc_key == "network":
                metal = headless

        if not prov_uid:
            return None
        if svc_key == "network" and n_wan and headless:
            metal = True
        return {"uid": prov_uid, "metal": metal}

    def _resolveProviders(
        self,
        node: Mapping[str, Any],
        assigned_services: Set[str],
        all_services: Mapping[str, Any],
        default_order: Sequence[str],
    ) -> Dict[str, Dict[str, Any]]:
        """Build sorted provider assignment dictionary for one cluster node."""
        resolved: Dict[str, Dict[str, Any]] = {}
        for svc_key in sorted(assigned_services):
            svc_data = all_services.get(svc_key)
            spec = self._resolveProvider(
                svc_key,
                svc_data if isinstance(svc_data, Mapping) else {},
                node,
                default_order,
            )
            if spec is not None:
                resolved[svc_key] = spec
        return resolved

    def reconcileProfile(
        self,
        profile: Dict[str, Any],
        routing_strategy: Optional[str] = None,
        semantic_granularity: Optional[str] = None,
        service_routing: Optional[Mapping[str, Any]] = None,
        default_order: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """Re-evaluate providers across all existing profile nodes atomically."""
        if routing_strategy:
            profile["routing_strategy"] = str(routing_strategy).strip()
        if semantic_granularity:
            profile["semantic_granularity"] = str(semantic_granularity).strip()
        if service_routing is not None:
            merged_routing = dict(profile.get("service_routing") or {})
            merged_routing.update(dict(service_routing))
            profile["service_routing"] = merged_routing

        s_routing = profile.get("service_routing") or {}
        order_fallback = list(default_order or self.DEFAULT_ORDER)
        struct = self.catalog.loadStructure()
        all_planes = struct.get("planes") or {}
        all_services = struct.get("services") or {}

        nodes: List[Dict[str, Any]] = list(profile.get("nodes") or [])
        for node in nodes:
            n_order = list(node.get("order_prefs") or order_fallback)
            assigned = self._assignServices(node, all_planes, s_routing)
            node["providers"] = self._resolveProviders(
                node, assigned, all_services, n_order
            )
        profile["nodes"] = [
            n for n in nodes if n.get("planes") or n.get("providers")
        ]
        return profile

    def updateCluster(
        self,
        profile: Dict[str, Any],
        current_hostname: str,
        tier: int | str,
        planes: Sequence[str],
        hardware_info: Mapping[str, Any],
        require_wan: bool,
        is_headless: bool,
        order_prefs: Sequence[str],
        service_routing: Optional[Mapping[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Reconcile cluster planes and assign service providers across all nodes."""
        if service_routing is not None:
            profile["service_routing"] = dict(service_routing)
        nodes: List[Dict[str, Any]] = list(profile.get("nodes") or [])
        profile["nodes"] = nodes

        self._upsertNode(
            nodes,
            current_hostname=current_hostname,
            tier=tier,
            planes=planes,
            hardware_info=hardware_info,
            require_wan=require_wan,
            is_headless=is_headless,
            order_prefs=order_prefs,
        )
        self._evictPlanes(nodes, current_hostname, planes)
        return self.reconcileProfile(profile, default_order=order_prefs)
