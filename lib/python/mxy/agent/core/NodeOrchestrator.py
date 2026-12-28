"""Zero-CWD node service symlink, provider secret, and cluster DNS enforcer."""

import json
import os
from pathlib import Path
import socket
import subprocess
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

from mxy.core import platform  # AtomicUtf8Io

from .EnvInstantiator import EnvInstantiator
from .HostPaths import HostPaths
from .SecretStore import SecretStore


class NodeOrchestrator:
    """Reconciles node service symlinks, provider secrets, and cluster DNS."""

    LOCAL_EDGE_SERVICES = frozenset({"collector", "forwarder", "network"})
    LEGACY_LITELLM_KEYS: tuple[str, ...] = (
        "TIER_0_APIKEY",
        "TIER_1_APIKEY",
        "GEMINI_API_KEY_SIMPLE",
        "GEMINI_API_KEY_MEDIUM",
        "GEMINI_API_KEY_COMPLEX",
        "GEMINI_API_KEY_REASONING",
        "GEMINI_API_KEY_EMBEDDING",
    )

    def __init__(
        self,
        agent_root: Optional[str | Path] = None,
        secret_store: Optional[SecretStore] = None,
        instantiator: Optional[EnvInstantiator] = None,
        hostname: Optional[str] = None,
        environ: Optional[Mapping[str, str]] = None,
        teardown_runner: Optional[Callable[[Path], None]] = None,
        cpuinfo_path: str | Path = "/proc/cpuinfo",
    ) -> None:
        """Bind agent root, SecretStore, EnvInstantiator, and OS seams."""
        self.environ: Mapping[str, str] = (
            environ if environ is not None else os.environ
        )
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else HostPaths.inferAgentRoot(environ=self.environ)
        )
        self.secret_store: SecretStore = secret_store or SecretStore(
            agent_root=self.agent_root, environ=self.environ
        )
        self.instantiator: EnvInstantiator = instantiator or EnvInstantiator(
            agent_root=self.agent_root,
            secret_store=self.secret_store,
            environ=self.environ,
            keep_legacy_json=False,
        )
        self.hostname: str = hostname or socket.gethostname()
        self._teardown_runner = teardown_runner or self._defaultTeardown
        self._cpuinfo_path: Path = Path(cpuinfo_path)

    def _defaultTeardown(self, real_sym_path: Path) -> None:
        """Invoke make down in real_sym_path with OPENCLAW_SKIP_ENV=1."""
        env = {**dict(self.environ), "OPENCLAW_SKIP_ENV": "1"}
        subprocess.run(
            ["make", "--no-print-directory", "-C", str(real_sym_path), "down"],
            env=env,
            check=False,
        )

    @classmethod
    def tierWeight(cls, raw_tier: Any) -> int:
        """Translate numeric or string cluster tier into integer weight."""
        if isinstance(raw_tier, int):
            return raw_tier
        text = str(raw_tier or "").strip().upper()
        if text.startswith("3"):
            return 3
        if text == "4":
            return 4
        return int(text) if text.isdigit() else 0

    @classmethod
    def isAmdApuLinux(
        cls,
        hw_dict: Mapping[str, Any],
        cpuinfo_text: Optional[str] = None,
        cpuinfo_path: str | Path = "/proc/cpuinfo",
    ) -> bool:
        """Return True when Linux node hardware requires Ollama Vulkan iGPU."""
        if hw_dict.get("os", "") != "Linux":
            return False
        gpu_str = str(hw_dict.get("gpu_detected", ""))
        if "NVIDIA" in gpu_str or "GB10" in gpu_str:
            return False
        if "AMD" in gpu_str and "APU" in gpu_str:
            return True
        raw_cpu = cpuinfo_text
        if raw_cpu is None:
            c_path = Path(cpuinfo_path)
            if c_path.is_file():
                try:
                    raw_cpu = c_path.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    raw_cpu = ""
        low = (raw_cpu or "").lower()
        return "authenticamd" in low and "ryzen" in low

    def loadServicesMap(self) -> Dict[str, Dict[str, Any]]:
        """Load service UID metadata from services/*/.service.json files."""
        services_dir = self.agent_root / "services"
        catalog: Dict[str, Dict[str, Any]] = {}
        if not services_dir.is_dir():
            return catalog
        for folder in sorted(services_dir.iterdir()):
            if not folder.is_dir() or folder.is_symlink():
                continue
            svc_json = folder / ".service.json"
            if not svc_json.is_file():
                continue
            try:
                data = platform.AtomicUtf8Io.readJson(svc_json, default={})
            except (OSError, ValueError):
                continue
            if isinstance(data, dict):
                svc_key = str(data.get("uid") or folder.name)
                catalog[svc_key] = data
        return catalog

    @staticmethod
    def _readHardwareIp(node: Mapping[str, Any]) -> str:
        """Extract Tailscale or LAN IP address from a profile node record."""
        hw = node.get("hardware") or {}
        return str(
            hw.get("ip_address") or hw.get("tailscale_ip") or "127.0.0.1"
        )

    @staticmethod
    def _resolveProviderSpec(
        svc: str, prov_data: Any, my_node: Mapping[str, Any]
    ) -> tuple[str, bool]:
        """Normalize provider UID and bare-metal flag with Tailscale guard."""
        if isinstance(prov_data, Mapping):
            provider = str(prov_data.get("uid") or "")
            metal = bool(prov_data.get("metal", False))
        else:
            provider = str(prov_data or "")
            metal = False
        if svc == "network":
            hw = my_node.get("hardware") or {}
            if hw.get("headless", False) or hw.get("tailscale_active", False):
                metal = True
        return provider, metal

    def _reconcileTeardown(
        self,
        my_node: Mapping[str, Any],
        providers: Mapping[str, Any],
        services_map: Mapping[str, Dict[str, Any]],
    ) -> List[str]:
        """Tear down and unlink removed or switched service symlinks."""
        services_dir = self.agent_root / "services"
        services_dir.mkdir(parents=True, exist_ok=True)
        torn_down: List[str] = []
        for entry in sorted(services_dir.iterdir()):
            if not entry.is_symlink():
                continue
            sym = entry.name
            needs_down = sym not in providers or sym not in services_map
            target_rel = ""
            if not needs_down:
                provider, metal = self._resolveProviderSpec(
                    sym, providers[sym], my_node
                )
                uids = services_map[sym]["uids"]
                target_rel = (Path(uids) / provider).as_posix()
                cur_target = Path(os.readlink(entry)).as_posix()
                was_metal = (entry / ".metal").exists()
                needs_down = cur_target != target_rel or was_metal != metal
            if not needs_down:
                continue
            torn_down.append(sym)
            try:
                self._teardown_runner(entry.resolve())
            except Exception as exc:
                print(f"[Orchestrator] Warning: Teardown failed for {sym}: {exc}")
            cur_after = Path(os.readlink(entry)).as_posix()
            if sym not in providers or cur_after != target_rel:
                entry.unlink(missing_ok=True)
        return torn_down

    def _seedOllamaSecrets(
        self,
        env_data: Dict[str, Any],
        my_node: Mapping[str, Any],
        cluster_nodes: Sequence[Mapping[str, Any]],
        target_simple: str,
        target_medium: str,
    ) -> None:
        """Populate bare-metal Ollama host, APU Vulkan flags, and model list."""
        planes = my_node.get("planes") or []
        env_data["OLLAMA_HOST"] = (
            "0.0.0.0"
            if (len(cluster_nodes) > 1 or "control" in planes)
            else "127.0.0.1"
        )
        for stale in ("HSA_OVERRIDE_GFX_VERSION", "HIP_VISIBLE_DEVICES"):
            env_data.pop(stale, None)

        hw = my_node.get("hardware") or {}
        if self.isAmdApuLinux(hw, cpuinfo_path=self._cpuinfo_path):
            env_data["OLLAMA_VULKAN"] = "1"
            env_data["OLLAMA_IGPU_ENABLE"] = "1"
            env_data["ROCR_VISIBLE_DEVICES"] = "none"
        else:
            for key in ("OLLAMA_VULKAN", "OLLAMA_IGPU_ENABLE", "ROCR_VISIBLE_DEVICES"):
                env_data.pop(key, None)

        models: List[str] = []
        if "control" in planes:
            models.append(target_simple.replace("ollama/", ""))
        if "compute" in planes:
            models.extend(
                [
                    target_medium.replace("ollama/", ""),
                    "ingu627/llama4-scout-q4:109b",
                ]
            )
        deduped = list(dict.fromkeys(models))
        env_data["OLLAMA_TARGET_MODELS"] = '"' + " ".join(deduped) + '"'

    def _seedLitellmSecrets(
        self,
        env_data: Dict[str, Any],
        tier_val: int,
        compute_node: Optional[Mapping[str, Any]],
        target_simple: str,
        target_medium: str,
        target_complex: str,
    ) -> None:
        """Populate Tier 0/1 cloud or Tier 2+ local Ollama LiteLLM bindings."""
        for legacy_key in self.LEGACY_LITELLM_KEYS:
            env_data.pop(legacy_key, None)
        if tier_val >= 2 and compute_node is not None:
            comp_ip = self._readHardwareIp(compute_node)
            env_data["SIMPLE_MODEL_ID"] = target_simple.replace(
                "ollama/", "ollama_chat/"
            )
            env_data["SIMPLE_MODEL_API_BASE"] = "http://host.docker.internal:11434"
            env_data["SIMPLE_MODEL_API_KEY"] = "sk-local-ollama-key"
            env_data["MEDIUM_MODEL_ID"] = target_medium.replace(
                "ollama/", "ollama_chat/"
            )
            env_data["MEDIUM_MODEL_API_BASE"] = f"http://{comp_ip}:11434"
            env_data["MEDIUM_MODEL_API_KEY"] = "sk-local-ollama-key"
            env_data["COMPLEX_MODEL_ID"] = target_complex.replace(
                "ollama/", "ollama_chat/"
            )
            env_data["COMPLEX_MODEL_API_BASE"] = f"http://{comp_ip}:11434"
            env_data["COMPLEX_MODEL_API_KEY"] = "sk-local-ollama-key"
        else:
            env_data["SIMPLE_MODEL_ID"] = "gemini/gemini-2.5-flash-lite"
            env_data["SIMPLE_MODEL_API_BASE"] = ""
            env_data["SIMPLE_MODEL_API_KEY"] = "${GEMINI_API_KEY}"
            env_data["MEDIUM_MODEL_ID"] = target_medium
            env_data["MEDIUM_MODEL_API_BASE"] = ""
            env_data["MEDIUM_MODEL_API_KEY"] = "${GEMINI_API_KEY}"
            env_data["COMPLEX_MODEL_ID"] = target_complex
            env_data["COMPLEX_MODEL_API_BASE"] = ""
            env_data["COMPLEX_MODEL_API_KEY"] = "${GEMINI_API_KEY}"

        env_data["FRONTIER_MODEL_ID"] = "gemini/gemini-3.1-pro-preview"
        env_data["FRONTIER_MODEL_API_BASE"] = ""
        env_data["FRONTIER_MODEL_API_KEY"] = "${GEMINI_API_KEY}"

    @staticmethod
    def _seedMediaSecrets(
        provider: str, env_data: Dict[str, Any], my_node: Mapping[str, Any]
    ) -> bool:
        """Configure hardware-specific compose overrides for ComfyUI or Audio."""
        hw = my_node.get("hardware") or {}
        gpu = str(hw.get("gpu_detected", ""))
        is_linux = hw.get("os", "") == "Linux"
        is_amd = is_linux and "AMD" in gpu and "APU" in gpu
        is_nv = is_linux and ("NVIDIA" in gpu or "GB10" in gpu)

        if provider == "comfyui":
            if is_amd:
                env_data["COMFYUI_IMAGE_URI"] = "yanwk/comfyui-boot:rocm7"
                env_data["COMFYUI_COMPOSE_FILE"] = (
                    "docker-compose.yml:docker-compose.amd.yml"
                )
                env_data["COMFYUI_WORKDIR"] = "/root/ComfyUI"
            elif is_nv:
                env_data["COMFYUI_IMAGE_URI"] = (
                    "ghcr.io/ai-dock/comfyui:latest-cuda"
                )
                env_data["COMFYUI_COMPOSE_FILE"] = (
                    "docker-compose.yml:docker-compose.nvidia.yml"
                )
                env_data["COMFYUI_WORKDIR"] = "/opt/ComfyUI"
            else:
                env_data["COMFYUI_IMAGE_URI"] = "ghcr.io/ai-dock/comfyui:latest-cpu"
                env_data["COMFYUI_COMPOSE_FILE"] = "docker-compose.yml"
                env_data["COMFYUI_WORKDIR"] = "/opt/ComfyUI"
            env_data.pop("COMFYUI_VERSION", None)
            env_data.pop("COMPOSE_FILE", None)
            return True

        if provider == "stableaudio":
            if is_amd:
                env_data["STABLEAUDIO_COMPOSE_FILE"] = (
                    "docker-compose.yml:docker-compose.amd.yml"
                )
            elif is_nv:
                env_data["STABLEAUDIO_COMPOSE_FILE"] = (
                    "docker-compose.yml:docker-compose.nvidia.yml"
                )
            else:
                env_data["STABLEAUDIO_COMPOSE_FILE"] = "docker-compose.yml"
            env_data.pop("COMPOSE_FILE", None)
            return True
        return False

    def _provisionProviders(
        self,
        my_node: Mapping[str, Any],
        providers: Mapping[str, Any],
        services_map: Mapping[str, Dict[str, Any]],
        cluster_nodes: Sequence[Mapping[str, Any]],
    ) -> int:
        """Create service symlinks, .metal flags, 0600 secrets, and .env files."""
        tier_val = max(
            [self.tierWeight(n.get("tier", 0)) for n in cluster_nodes] + [0]
        )
        compute_node = next(
            (n for n in cluster_nodes if "compute" in (n.get("planes") or [])),
            None,
        )
        t_simple = "ollama/gemma4:e4b"
        if tier_val >= 2 and compute_node is not None:
            t_med = "ollama/qwen3:32b"
            t_comp = "ollama/ingu627/llama4-scout-q4:109b"
        else:
            t_med = "gemini/gemini-2.5-flash"
            t_comp = "gemini/gemini-3.1-pro-preview"

        services_dir = self.agent_root / "services"
        mapped = 0
        for svc, prov_data in providers.items():
            if svc not in services_map:
                continue
            provider, metal = self._resolveProviderSpec(svc, prov_data, my_node)
            uids = services_map[svc]["uids"]
            sym_path = services_dir / svc
            if not sym_path.is_symlink() and not sym_path.exists():
                sym_path.symlink_to(Path(uids) / provider)

            real_dir = services_dir / uids / provider
            real_dir.mkdir(parents=True, exist_ok=True)
            metal_flag = real_dir / ".metal"
            if metal:
                platform.AtomicUtf8Io.writeTextAtomic(metal_flag, "1\n")
            else:
                metal_flag.unlink(missing_ok=True)

            env_data = self.secret_store.loadScope(
                real_dir, migrate_legacy=True, delete_legacy=True
            )
            seeded = False
            if provider == "ollama":
                self._seedOllamaSecrets(
                    env_data, my_node, cluster_nodes, t_simple, t_med
                )
                seeded = True
            elif provider == "litellm":
                self._seedLitellmSecrets(
                    env_data, tier_val, compute_node, t_simple, t_med, t_comp
                )
                seeded = True
            else:
                seeded = self._seedMediaSecrets(provider, env_data, my_node)

            if seeded:
                self.secret_store.saveScope(real_dir, env_data, remove_legacy=True)
                self.instantiator.instantiateDir(
                    real_dir, teardown=False, verbose=False, interactive=False
                )
            mapped += 1
        return mapped

    def writeClusterDns(
        self, profile: Mapping[str, Any], my_node: Mapping[str, Any]
    ) -> Path:
        """Render .env.cluster ACTIVE_<SVC>_HOST routing map for local node."""
        resolved_hosts: Dict[str, str] = {}
        for node in profile.get("nodes") or []:
            node_ip = self._readHardwareIp(node)
            for svc in (node.get("providers") or {}).keys():
                var_name = f"ACTIVE_{str(svc).upper()}_HOST"
                if var_name not in resolved_hosts:
                    resolved_hosts[var_name] = node_ip

        my_ip = self._readHardwareIp(my_node)
        my_host = str(my_node.get("hostname") or my_ip)
        for svc in (my_node.get("providers") or {}).keys():
            if svc in self.LOCAL_EDGE_SERVICES:
                val = my_host if svc in {"collector", "forwarder"} else my_ip
                resolved_hosts[f"ACTIVE_{str(svc).upper()}_HOST"] = val

        lines = [
            "# =====================================================================\n",
            "# AUTOMATICALLY GENERATED BY NODEORCHESTRATOR - DO NOT EDIT\n",
            "# =====================================================================\n",
            *(f"{k}={v}\n" for k, v in sorted(resolved_hosts.items())),
        ]
        dns_path = self.agent_root / ".env.cluster"
        platform.AtomicUtf8Io.writeTextAtomic(dns_path, "".join(lines))
        return dns_path

    def reconcile(
        self, profile_path: Optional[str | Path] = None
    ) -> Dict[str, Any]:
        """Reconcile symlinks, provider secrets, .env files, and cluster DNS."""
        prof_file = (
            Path(profile_path).expanduser().resolve()
            if profile_path is not None
            else (self.agent_root / "profile.json")
        )
        if not prof_file.is_file():
            return {"ok": False, "reason": "missing_profile", "path": str(prof_file)}

        profile = platform.AtomicUtf8Io.readJson(prof_file, default={})
        nodes = profile.get("nodes") or []
        my_node = next(
            (n for n in nodes if n.get("hostname") == self.hostname), None
        )
        if my_node is None:
            return {
                "ok": False,
                "reason": "node_not_found",
                "hostname": self.hostname,
            }

        providers = dict(my_node.get("providers") or {})
        if "control" in (my_node.get("planes") or []) and "runner" not in providers:
            providers["runner"] = {"uid": "ollama", "metal": True}
            my_node["providers"] = providers
            platform.AtomicUtf8Io.writeJsonAtomic(prof_file, profile)

        services_map = self.loadServicesMap()
        torn_down = self._reconcileTeardown(my_node, providers, services_map)
        mapped = self._provisionProviders(my_node, providers, services_map, nodes)
        dns_path = self.writeClusterDns(profile, my_node)
        return {
            "ok": True,
            "hostname": self.hostname,
            "mapped_count": mapped,
            "torn_down": torn_down,
            "dns_path": str(dns_path),
        }
