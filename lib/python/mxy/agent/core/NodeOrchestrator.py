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
        "TIER_0_APIKEY", "TIER_1_APIKEY", "GEMINI_API_KEY_SIMPLE", "GEMINI_API_KEY_MEDIUM",
        "GEMINI_API_KEY_COMPLEX", "GEMINI_API_KEY_REASONING", "GEMINI_API_KEY_EMBEDDING"
    )
    DEFAULT_SCOUT_MODEL: str = "ingu627/llama4-scout-q4:109b"
    DEFAULT_VLLM_MODEL: str = "unsloth/DeepSeek-V4-Flash-0731"

    def __init__(
        self, agent_root: Optional[str | Path] = None, secret_store: Optional[SecretStore] = None,
        instantiator: Optional[EnvInstantiator] = None, hostname: Optional[str] = None,
        environ: Optional[Mapping[str, str]] = None,
        teardown_runner: Optional[Callable[[Path], None]] = None,
        cpuinfo_path: str | Path = "/proc/cpuinfo"
    ) -> None:
        """Bind agent root, SecretStore, EnvInstantiator, and OS seams."""
        self.environ: Mapping[str, str] = (environ if environ is not None else os.environ)
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve() if agent_root is not None
            else HostPaths.inferAgentRoot(environ=self.environ)
        )
        self.secret_store: SecretStore = secret_store or SecretStore(
            agent_root=self.agent_root, environ=self.environ
        )
        self.instantiator: EnvInstantiator = instantiator or EnvInstantiator(
            agent_root=self.agent_root, secret_store=self.secret_store, environ=self.environ,
            keep_legacy_json=False
        )
        self.hostname: str = hostname or socket.gethostname()
        self._teardown_runner = teardown_runner or self._defaultTeardown
        self._cpuinfo_path: Path = Path(cpuinfo_path)

    def _defaultTeardown(self, real_sym_path: Path) -> None:
        """Invoke make down in real_sym_path with OPENCLAW_SKIP_ENV=1."""
        env = {**dict(self.environ), "OPENCLAW_SKIP_ENV": "1"}
        subprocess.run(
            ["make", "--no-print-directory", "-C", str(real_sym_path), "down"], env=env, check=False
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
        cls, hw_dict: Mapping[str, Any], cpuinfo_text: Optional[str] = None,
        cpuinfo_path: str | Path = "/proc/cpuinfo"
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
        return str(hw.get("ip_address") or hw.get("tailscale_ip") or "127.0.0.1")

    @classmethod
    def resolveComputeUrls(
        cls, cluster_nodes: Sequence[Mapping[str, Any]], port: int = 11434
    ) -> List[str]:
        """Collect deduplicated Ollama base URLs across active compute nodes."""
        urls: List[str] = []
        for node in cluster_nodes:
            planes = node.get("planes") or []
            if "compute" not in planes:
                continue
            providers = node.get("providers") or {}
            if providers:
                if "runner" not in providers:
                    continue
                runner_uid, _ = cls._resolveProviderSpec(
                    "runner", providers["runner"], node
                )
                if runner_uid != "ollama":
                    continue
            url = f"http://{cls._readHardwareIp(node)}:{int(port)}"
            if url not in urls:
                urls.append(url)
        return urls

    @classmethod
    def resolveTierUrls(
        cls,
        cluster_nodes: Sequence[Mapping[str, Any]],
        ollama_port: int = 11434,
        vllm_port: int = 8000,
    ) -> Dict[str, List[str]]:
        """Resolve Dual-Spark vLLM primary URLs and Ollama specialty URLs."""
        ollama_urls = cls.resolveComputeUrls(cluster_nodes, port=ollama_port)
        vllm_nodes: List[Mapping[str, Any]] = []
        for node in cluster_nodes:
            if "compute" not in (node.get("planes") or []):
                continue
            providers = node.get("providers") or {}
            if "runner" not in providers:
                continue
            r_uid, _ = cls._resolveProviderSpec("runner", providers["runner"], node)
            if r_uid == "vllm":
                vllm_nodes.append(node)

        vllm_urls: List[str] = []
        for idx, node in enumerate(vllm_nodes):
            raw_runner = (node.get("providers") or {}).get("runner")
            role = (
                str(raw_runner.get("role") or "").lower()
                if isinstance(raw_runner, Mapping)
                else ""
            )
            rank = node.get("vllm_rank", idx)
            if role == "worker" or (role != "head" and rank != 0):
                continue
            url = f"http://{cls._readHardwareIp(node)}:{int(vllm_port)}/v1"
            if url not in vllm_urls:
                vllm_urls.append(url)

        if vllm_urls:
            med_urls, comp_urls = vllm_urls, vllm_urls
        else:
            med_urls, comp_urls = ollama_urls, ollama_urls
        return {
            "ollama": ollama_urls,
            "vllm": vllm_urls,
            "medium": med_urls,
            "complex": comp_urls,
            "specialty": ollama_urls,
        }

    def _readDacIp(self, node: Mapping[str, Any]) -> str:
        """Look up direct-attach ConnectX high-speed IP from node or config."""
        hw = node.get("hardware") or {}
        direct = str(hw.get("dac_ip") or node.get("dac_ip") or "").strip()
        if direct:
            return direct
        host = str(node.get("hostname") or "").strip()
        if not host:
            return ""
        cfg_dir = HostPaths.resolveConfigDir(
            self.agent_root, environ=self.environ
        )
        for cand in (
            cfg_dir / "data" / "hardware" / f"{host}.json",
            cfg_dir / "hardware" / f"{host}.json",
        ):
            if cand.is_file():
                data = platform.AtomicUtf8Io.readJson(cand, default={})
                if isinstance(data, Mapping) and data.get("dac_ip"):
                    return str(data["dac_ip"]).strip()
        return ""

    @classmethod
    def resolveMeshBindIp(
        cls,
        my_node: Mapping[str, Any],
        cluster_nodes: Sequence[Mapping[str, Any]],
    ) -> str:
        """Resolve host bind IP preferring Tailscale CGNAT/mesh IP over loopback."""
        hw = my_node.get("hardware") or {}
        ts_ip = str(hw.get("tailscale_ip") or "").strip()
        if ts_ip and ts_ip != "0.0.0.0":
            return ts_ip
        cand = str(hw.get("ip_address") or "").strip()
        parts = cand.split(".")
        is_cgnat = (
            len(parts) == 4
            and parts[0] == "100"
            and all(p.isdigit() for p in parts)
            and 64 <= int(parts[1]) <= 127
        )
        planes = my_node.get("planes") or []
        multi_mesh = (
            len(cluster_nodes) > 1
            or "control" in planes
            or "compute" in planes
        )
        if multi_mesh and cand and cand != "0.0.0.0":
            if is_cgnat or bool(hw.get("tailscale_active", False)):
                return cand
        return "127.0.0.1"

    def _serviceStateDir(self, real_dir: Path) -> Path:
        """Resolve state/agent/services/<uids>/<provider> directory for real_dir."""
        return HostPaths.resolveTargetStateDir(
            real_dir, agent_root=self.agent_root, environ=self.environ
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
                real_entry = entry.resolve()
                state_metal = self._serviceStateDir(real_entry) / ".metal"
                was_metal = state_metal.exists() or (real_entry / ".metal").exists()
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
        asymmetric_vllm: bool = False,
    ) -> None:
        """Populate bare-metal Ollama bind IP, Vulkan flags, and hot/cold models."""
        planes = my_node.get("planes") or []
        env_data["OLLAMA_HOST"] = self.resolveMeshBindIp(my_node, cluster_nodes)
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

        simple_clean = target_simple.replace("ollama/", "")
        med_clean = target_medium.replace("ollama/", "")
        models: List[str] = []
        primary = ""
        if "control" in planes:
            models.append(simple_clean)
            primary = simple_clean
        if "compute" in planes:
            if asymmetric_vllm:
                raw_spec = str(env_data.get("OLLAMA_SPECIALTY_MODELS") or "")
                spec_tokens = [
                    t.strip() for t in raw_spec.replace(",", " ").split() if t.strip()
                ]
                if self.DEFAULT_SCOUT_MODEL not in spec_tokens:
                    spec_tokens.insert(0, self.DEFAULT_SCOUT_MODEL)
                env_data["OLLAMA_SPECIALTY_MODELS"] = " ".join(spec_tokens)
                env_data.setdefault("OLLAMA_KEEP_ALIVE", "15m")
            else:
                models.extend([med_clean, self.DEFAULT_SCOUT_MODEL])
                primary = primary or med_clean
                env_data.setdefault("OLLAMA_KEEP_ALIVE", "-1")
        else:
            env_data.setdefault("OLLAMA_KEEP_ALIVE", "-1")

        deduped = list(dict.fromkeys(models))
        env_data["OLLAMA_PRIMARY_MODEL"] = primary
        env_data.setdefault("OLLAMA_SPECIALTY_MODELS", "")
        env_data["OLLAMA_TARGET_MODELS"] = '"' + " ".join(deduped) + '"'

    def _seedVllmSecrets(
        self,
        env_data: Dict[str, Any],
        my_node: Mapping[str, Any],
        cluster_nodes: Sequence[Mapping[str, Any]],
        default_model: str,
    ) -> str:
        """Populate single- or multi-node Dual-Spark RoCE vLLM parameters."""
        vllm_nodes: List[Mapping[str, Any]] = []
        for node in cluster_nodes:
            if "compute" not in (node.get("planes") or []):
                continue
            prov = (node.get("providers") or {}).get("runner")
            if prov is not None:
                uid, _ = self._resolveProviderSpec("runner", prov, node)
                if uid == "vllm":
                    vllm_nodes.append(node)

        my_host = str(my_node.get("hostname") or "")
        my_rank = next(
            (i for i, n in enumerate(vllm_nodes) if n.get("hostname") == my_host),
            0,
        )
        nnodes = max(1, len(vllm_nodes))
        head_node = vllm_nodes[0] if vllm_nodes else my_node
        head_dac = self._readDacIp(head_node)
        my_dac = self._readDacIp(my_node)

        existing_model = str(env_data.get("VLLM_MODEL_ID") or "").strip()
        model_id = (
            existing_model
            if existing_model
            and not existing_model.startswith(HostPaths.PLACEHOLDER_PREFIX)
            else default_model
        )
        env_data["VLLM_API_HOST"] = self.resolveMeshBindIp(my_node, cluster_nodes)
        env_data.setdefault("VLLM_PORT", "8000")
        env_data.setdefault("VLLM_API_KEY", "sk-local-vllm-key")
        env_data["VLLM_MODEL_ID"] = model_id
        env_data.setdefault("VLLM_SPECIALTY_MODELS", "")
        env_data.setdefault("VLLM_MAX_NUM_SEQS", "8")
        env_data["VLLM_NNODES"] = str(nnodes)
        env_data["VLLM_NODE_RANK"] = str(my_rank)
        env_data["VLLM_TP_SIZE"] = str(nnodes)
        env_data["VLLM_MASTER_ADDR"] = head_dac or self._readHardwareIp(head_node)
        env_data.setdefault("VLLM_MASTER_PORT", "29500")
        env_data["VLLM_HOST_IP"] = my_dac or self._readHardwareIp(my_node)
        env_data["VLLM_HEADLESS_FLAG"] = "--headless" if my_rank > 0 else ""
        if my_dac:
            env_data.setdefault("VLLM_SOCKET_IFNAME", "enp1s0f0np0")
        return model_id

    def _seedLitellmSecrets(
        self,
        env_data: Dict[str, Any],
        tier_val: int,
        medium_urls: Sequence[str],
        complex_urls: Sequence[str],
        target_simple: str,
        target_medium: str,
        target_complex: str,
        local_bind_ip: str = "127.0.0.1",
        specialty_urls: Sequence[str] = (),
    ) -> None:
        """Populate Tier 0/1 cloud or Tier 2+ vLLM primary and Scout specialty URLs."""
        for legacy_key in self.LEGACY_LITELLM_KEYS:
            env_data.pop(legacy_key, None)
        union_urls = list(dict.fromkeys([*medium_urls, *complex_urls]))
        if tier_val >= 2 and union_urls:
            med_base = str((medium_urls or union_urls)[0])
            comp_base = str((complex_urls or union_urls)[0])
            simple_base = (
                f"http://{local_bind_ip}:11434"
                if local_bind_ip != "127.0.0.1"
                else "http://host.docker.internal:11434"
            )
            env_data["SIMPLE_MODEL_ID"] = target_simple.replace(
                "ollama/", "ollama_chat/"
            )
            env_data["SIMPLE_MODEL_API_BASE"] = simple_base
            env_data["SIMPLE_MODEL_API_KEY"] = "sk-local-ollama-key"

            med_is_vllm = target_medium.startswith("openai/")
            env_data["MEDIUM_MODEL_ID"] = (
                target_medium
                if med_is_vllm
                else target_medium.replace("ollama/", "ollama_chat/")
            )
            env_data["MEDIUM_MODEL_API_BASE"] = med_base
            env_data["MEDIUM_MODEL_API_KEY"] = (
                "sk-local-vllm-key" if med_is_vllm else "sk-local-ollama-key"
            )

            comp_is_vllm = target_complex.startswith("openai/")
            env_data["COMPLEX_MODEL_ID"] = (
                target_complex
                if comp_is_vllm
                else target_complex.replace("ollama/", "ollama_chat/")
            )
            env_data["COMPLEX_MODEL_API_BASE"] = comp_base
            env_data["COMPLEX_MODEL_API_KEY"] = (
                "sk-local-vllm-key" if comp_is_vllm else "sk-local-ollama-key"
            )
            if specialty_urls:
                env_data["SCOUT_MODEL_ID"] = (
                    f"ollama_chat/{self.DEFAULT_SCOUT_MODEL}"
                )
                env_data["SCOUT_MODEL_API_BASE"] = str(specialty_urls[0])
                env_data["SCOUT_MODEL_API_KEY"] = "sk-local-ollama-key"
            else:
                env_data["SCOUT_MODEL_ID"] = env_data["COMPLEX_MODEL_ID"]
                env_data["SCOUT_MODEL_API_BASE"] = comp_base
                env_data["SCOUT_MODEL_API_KEY"] = env_data["COMPLEX_MODEL_API_KEY"]

            env_data["MEDIUM_RUNNER_URLS"] = ",".join(medium_urls)
            env_data["COMPLEX_RUNNER_URLS"] = ",".join(complex_urls)
            env_data["COMPUTE_RUNNER_URLS"] = ",".join(union_urls)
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
            env_data["SCOUT_MODEL_ID"] = "gemini/gemini-2.5-pro"
            env_data["SCOUT_MODEL_API_BASE"] = ""
            env_data["SCOUT_MODEL_API_KEY"] = "${GEMINI_API_KEY}"
            env_data["MEDIUM_RUNNER_URLS"] = ""
            env_data["COMPLEX_RUNNER_URLS"] = ""
            env_data["COMPUTE_RUNNER_URLS"] = ""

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
        """Create service symlinks, state .metal flags, 0600 secrets, and .env."""
        tier_val = max(
            [self.tierWeight(n.get("tier", 0)) for n in cluster_nodes] + [0]
        )
        tier_urls = self.resolveTierUrls(cluster_nodes)
        med_urls = tier_urls["medium"]
        comp_urls = tier_urls["complex"]
        spec_urls = tier_urls["specialty"]
        has_vllm = bool(tier_urls["vllm"])
        asymmetric = bool(tier_urls["ollama"]) and has_vllm

        vllm_dir = self.agent_root / "services" / "runners" / "vllm"
        vllm_saved = (
            self.secret_store.loadScope(vllm_dir) if vllm_dir.is_dir() else {}
        )
        raw_vllm_mod = str(vllm_saved.get("VLLM_MODEL_ID") or "").strip()
        vllm_model = (
            raw_vllm_mod
            if raw_vllm_mod
            and not raw_vllm_mod.startswith(HostPaths.PLACEHOLDER_PREFIX)
            else self.DEFAULT_VLLM_MODEL
        )

        local_bind_ip = self.resolveMeshBindIp(my_node, cluster_nodes)
        t_simple = "ollama/gemma4:e4b"
        if tier_val >= 2 and (med_urls or comp_urls):
            if has_vllm:
                t_med = f"openai/{vllm_model}"
                t_comp = f"openai/{vllm_model}"
            else:
                t_med = "ollama/qwen3:32b"
                t_comp = f"ollama/{self.DEFAULT_SCOUT_MODEL}"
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
            (real_dir / ".metal").unlink(missing_ok=True)
            state_prov_dir = self._serviceStateDir(real_dir)
            metal_flag = state_prov_dir / ".metal"
            if metal:
                state_prov_dir.mkdir(parents=True, exist_ok=True)
                platform.AtomicUtf8Io.writeTextAtomic(metal_flag, "1\n")
            else:
                metal_flag.unlink(missing_ok=True)

            env_data = self.secret_store.loadScope(
                real_dir, migrate_legacy=True, delete_legacy=True
            )
            seeded = False
            if provider == "ollama":
                self._seedOllamaSecrets(
                    env_data,
                    my_node,
                    cluster_nodes,
                    t_simple,
                    t_med,
                    asymmetric_vllm=asymmetric,
                )
                seeded = True
            elif provider == "vllm":
                self._seedVllmSecrets(
                    env_data, my_node, cluster_nodes, vllm_model
                )
                seeded = True
            elif provider == "litellm":
                self._seedLitellmSecrets(
                    env_data,
                    tier_val,
                    med_urls,
                    comp_urls,
                    t_simple,
                    t_med,
                    t_comp,
                    local_bind_ip=local_bind_ip,
                    specialty_urls=spec_urls,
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
        """Render state/agent/.env.cluster ACTIVE_<SVC>_HOST and MESH_BIND_IP."""
        nodes = list(profile.get("nodes") or [])
        resolved_hosts: Dict[str, str] = {
            "MESH_BIND_IP": self.resolveMeshBindIp(my_node, nodes),
        }
        for node in nodes:
            node_ip = self._readHardwareIp(node)
            for svc in (node.get("providers") or {}).keys():
                norm_svc = str(svc).upper().replace("-", "_")
                var_name = f"ACTIVE_{norm_svc}_HOST"
                if var_name not in resolved_hosts:
                    resolved_hosts[var_name] = node_ip

        my_ip = self._readHardwareIp(my_node)
        my_host = str(my_node.get("hostname") or my_ip)
        for svc in (my_node.get("providers") or {}).keys():
            if svc in self.LOCAL_EDGE_SERVICES:
                val = my_host if svc in {"collector", "forwarder"} else my_ip
                norm_svc = str(svc).upper().replace("-", "_")
                resolved_hosts[f"ACTIVE_{norm_svc}_HOST"] = val

        lines = [
            "# =====================================================================\n",
            "# AUTOMATICALLY GENERATED BY NODEORCHESTRATOR - DO NOT EDIT\n",
            "# =====================================================================\n",
            *(f"{k}={v}\n" for k, v in sorted(resolved_hosts.items())),
        ]
        state_agent = HostPaths.resolveAgentStateDir(
            self.agent_root, environ=self.environ
        )
        state_agent.mkdir(parents=True, exist_ok=True)
        dns_path = state_agent / ".env.cluster"
        platform.AtomicUtf8Io.writeTextAtomic(
            dns_path, "".join(lines), posix_mode=0o600
        )
        (self.agent_root / ".env.cluster").unlink(missing_ok=True)
        return dns_path

    def reconcile(
        self, profile_path: Optional[str | Path] = None
    ) -> Dict[str, Any]:
        """Reconcile symlinks, provider secrets, state .env files, and DNS."""
        prof_file = HostPaths.resolveProfilePath(
            self.agent_root, profile_path=profile_path, environ=self.environ
        )
        if not prof_file.is_file():
            return {"ok": False, "reason": "missing_profile", "path": str(prof_file)}

        profile = platform.AtomicUtf8Io.readJson(prof_file, default={})
        if profile_path is None:
            state_prof = (
                HostPaths.resolveAgentStateDir(
                    self.agent_root, environ=self.environ
                )
                / "profile.json"
            )
            legacy_prof = self.agent_root / "profile.json"
            if prof_file == legacy_prof and prof_file != state_prof:
                state_prof.parent.mkdir(parents=True, exist_ok=True)
                platform.AtomicUtf8Io.writeJsonAtomic(state_prof, profile)
                legacy_prof.unlink(missing_ok=True)
                prof_file = state_prof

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
            "profile_path": str(prof_file),
        }
