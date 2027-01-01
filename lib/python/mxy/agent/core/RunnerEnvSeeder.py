"""Provider-specific secret seeding for runners, LiteLLM, media, and OpenClaw."""

import os
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence

from mxy.core import platform  # AtomicUtf8Io

from .EnvInstantiator import EnvInstantiator
from .HostPaths import HostPaths
from .SecretStore import SecretStore


class RunnerEnvSeeder:
    """Seeds 0600 SecretStore parameters for runners, proxy, media, and gateway."""

    LEGACY_LITELLM_KEYS: tuple[str, ...] = (
        "TIER_0_APIKEY",
        "TIER_1_APIKEY",
        "GEMINI_API_KEY_SIMPLE",
        "GEMINI_API_KEY_MEDIUM",
        "GEMINI_API_KEY_COMPLEX",
        "GEMINI_API_KEY_REASONING",
        "GEMINI_API_KEY_EMBEDDING",
        "SCOUT_MODEL_ID",
        "SCOUT_MODEL_API_BASE",
        "SCOUT_MODEL_API_KEY",
    )
    DEFAULT_VLLM_MODEL: str = "deepseek-ai/DeepSeek-V4-Flash-0731"
    LEGACY_VLLM_MODELS: Mapping[str, str] = {
        "unsloth/DeepSeek-V4-Flash-0731": "deepseek-ai/DeepSeek-V4-Flash-0731",
    }

    def __init__(
        self,
        agent_root: Optional[str | Path] = None,
        secret_store: Optional[SecretStore] = None,
        environ: Optional[Mapping[str, str]] = None,
        cpuinfo_path: str | Path = "/proc/cpuinfo",
    ) -> None:
        """Bind agent root, SecretStore, environment mapping, and cpuinfo path."""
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
        self._cpuinfo_path: Path = Path(cpuinfo_path)

    @staticmethod
    def _readHardwareIp(node: Mapping[str, Any]) -> str:
        """Extract Tailscale or LAN IP address from a profile node record."""
        hw = node.get("hardware") or {}
        return str(hw.get("ip_address") or hw.get("tailscale_ip") or "127.0.0.1")

    @staticmethod
    def _providerUid(prov_data: Any) -> str:
        """Extract normalized provider UID string from string or mapping."""
        if isinstance(prov_data, Mapping):
            return str(prov_data.get("uid") or "")
        return str(prov_data or "")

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

    def readDacIp(self, node: Mapping[str, Any]) -> str:
        """Look up direct-attach ConnectX high-speed IP from node or config."""
        hw = node.get("hardware") or {}
        direct = str(hw.get("dac_ip") or node.get("dac_ip") or "").strip()
        if direct:
            return direct
        host = str(node.get("hostname") or "").strip()
        if not host:
            return ""
        cfg_dir = HostPaths.resolveConfigDir(self.agent_root, environ=self.environ)
        for sub in (
            ("data", "hardware", "node"),
            ("data", "hardware"),
            ("hardware", "node"),
            ("hardware",),
        ):
            cand = cfg_dir.joinpath(*sub, f"{host}.json")
            if cand.is_file():
                data = platform.AtomicUtf8Io.readJson(cand, default={})
                if isinstance(data, Mapping) and data.get("dac_ip"):
                    return str(data["dac_ip"]).strip()
        return ""

    def resolveVllmModel(self) -> str:
        """Return configured or default primary Dual-Spark vLLM model tag."""
        vllm_dir = self.agent_root / "services" / "runners" / "vllm"
        saved = self.secret_store.loadScope(vllm_dir) if vllm_dir.is_dir() else {}
        raw = str(saved.get("VLLM_MODEL_ID") or "").strip()
        norm = self.LEGACY_VLLM_MODELS.get(raw, raw)
        if norm and not norm.startswith(HostPaths.PLACEHOLDER_PREFIX):
            return norm
        return self.DEFAULT_VLLM_MODEL

    def seedOllama(
        self,
        env_data: Dict[str, Any],
        my_node: Mapping[str, Any],
        mesh_bind_ip: str,
        target_simple: str,
        target_medium: str,
        asymmetric_vllm: bool = False,
    ) -> None:
        """Populate bare-metal Ollama bind IP, Vulkan flags, and hot models."""
        planes = my_node.get("planes") or []
        env_data["OLLAMA_HOST"] = mesh_bind_ip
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
                    t.strip()
                    for t in raw_spec.replace(",", " ").split()
                    if t.strip() and t.strip() != "ingu627/llama4-scout-q4:109b"
                ]
                env_data["OLLAMA_SPECIALTY_MODELS"] = " ".join(spec_tokens)
                env_data.setdefault("OLLAMA_KEEP_ALIVE", "15m")
            else:
                models.append(med_clean)
                primary = primary or med_clean
                env_data.setdefault("OLLAMA_KEEP_ALIVE", "-1")
        else:
            env_data.setdefault("OLLAMA_KEEP_ALIVE", "-1")

        deduped = list(dict.fromkeys(models))
        env_data["OLLAMA_PRIMARY_MODEL"] = primary
        env_data.setdefault("OLLAMA_SPECIALTY_MODELS", "")
        env_data["OLLAMA_TARGET_MODELS"] = '"' + " ".join(deduped) + '"'

    def seedVllm(
        self,
        env_data: Dict[str, Any],
        my_node: Mapping[str, Any],
        cluster_nodes: Sequence[Mapping[str, Any]],
        mesh_bind_ip: str,
        default_model: str,
    ) -> str:
        """Populate single- or multi-node Dual-Spark RoCE vLLM parameters."""
        vllm_nodes = [
            node
            for node in cluster_nodes
            if "compute" in (node.get("planes") or [])
            and self._providerUid((node.get("providers") or {}).get("runner")) == "vllm"
        ]
        my_host = str(my_node.get("hostname") or "")
        my_rank = next(
            (i for i, n in enumerate(vllm_nodes) if n.get("hostname") == my_host),
            0,
        )
        nnodes = max(1, len(vllm_nodes))
        head_node = vllm_nodes[0] if vllm_nodes else my_node
        head_dac = self.readDacIp(head_node)
        my_dac = self.readDacIp(my_node)

        raw_img = str(env_data.get("VLLM_IMAGE") or "").strip()
        if (
            not raw_img
            or raw_img.startswith(HostPaths.PLACEHOLDER_PREFIX)
            or raw_img == "eugr/spark-vllm:0.10.2"
        ):
            env_data["VLLM_IMAGE"] = "eugr/spark-vllm:latest"

        raw_existing = str(env_data.get("VLLM_MODEL_ID") or "").strip()
        existing_model = self.LEGACY_VLLM_MODELS.get(raw_existing, raw_existing)
        model_id = (
            existing_model
            if existing_model
            and not existing_model.startswith(HostPaths.PLACEHOLDER_PREFIX)
            else default_model
        )
        env_data["VLLM_API_HOST"] = mesh_bind_ip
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

    def seedLitellm(
        self,
        env_data: Dict[str, Any],
        tier_val: int,
        medium_urls: Sequence[str],
        complex_urls: Sequence[str],
        target_simple: str,
        target_medium: str,
        target_complex: str,
        local_bind_ip: str = "127.0.0.1",
    ) -> None:
        """Populate Tier 0/1 cloud or Tier 2+ local runner URLs and cost-map flag."""
        for legacy_key in self.LEGACY_LITELLM_KEYS:
            env_data.pop(legacy_key, None)
        env_data.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "True")
        union_urls = list(dict.fromkeys([*medium_urls, *complex_urls]))
        if tier_val >= 2 and union_urls:
            med_base = str((medium_urls or union_urls)[0])
            comp_base = str((complex_urls or union_urls)[0])
            simple_base = (
                f"http://{local_bind_ip}:11434"
                if local_bind_ip != "127.0.0.1"
                else "http://host.docker.internal:11434"
            )
            for prefix, raw_mod, base_url in (
                ("SIMPLE", target_simple, simple_base),
                ("MEDIUM", target_medium, med_base),
                ("COMPLEX", target_complex, comp_base),
            ):
                is_vllm = raw_mod.startswith("openai/")
                env_data[f"{prefix}_MODEL_ID"] = (
                    raw_mod if is_vllm else raw_mod.replace("ollama/", "ollama_chat/")
                )
                env_data[f"{prefix}_MODEL_API_BASE"] = base_url
                env_data[f"{prefix}_MODEL_API_KEY"] = (
                    "sk-local-vllm-key" if is_vllm else "sk-local-ollama-key"
                )
            env_data["MEDIUM_RUNNER_URLS"] = ",".join(medium_urls)
            env_data["COMPLEX_RUNNER_URLS"] = ",".join(complex_urls)
            env_data["COMPUTE_RUNNER_URLS"] = ",".join(union_urls)
        else:
            for prefix, cloud_mod in (
                ("SIMPLE", "gemini/gemini-3.1-flash-lite-preview"),
                ("MEDIUM", target_medium),
                ("COMPLEX", target_complex),
            ):
                env_data[f"{prefix}_MODEL_ID"] = cloud_mod
                env_data[f"{prefix}_MODEL_API_BASE"] = ""
                env_data[f"{prefix}_MODEL_API_KEY"] = "${GEMINI_API_KEY}"
            for url_key in (
                "MEDIUM_RUNNER_URLS",
                "COMPLEX_RUNNER_URLS",
                "COMPUTE_RUNNER_URLS",
            ):
                env_data[url_key] = ""

        env_data["FRONTIER_MODEL_ID"] = "gemini/gemini-3.1-pro-preview"
        env_data["FRONTIER_MODEL_API_BASE"] = ""
        env_data["FRONTIER_MODEL_API_KEY"] = "${GEMINI_API_KEY}"

    @staticmethod
    def seedMedia(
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
                env_data["COMFYUI_IMAGE_URI"] = "ghcr.io/ai-dock/comfyui:latest-cuda"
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

    def seedOpenclaw(self, env_data: Dict[str, Any]) -> bool:
        """Mint dedicated OPENCLAW_GATEWAY_TOKEN distinct from ACTIVE_PROXY_KEY."""
        litellm_dir = self.agent_root / "services" / "proxies" / "litellm"
        proxy_saved = self.secret_store.loadScope(litellm_dir)
        proxy_key = str(proxy_saved.get("ACTIVE_PROXY_KEY") or "").strip()
        cur = str(env_data.get("OPENCLAW_GATEWAY_TOKEN") or "").strip()
        needs_mint = (
            not cur
            or cur.startswith(HostPaths.PLACEHOLDER_PREFIX)
            or cur in EnvInstantiator.POISONED_VALUES
            or (bool(proxy_key) and cur == proxy_key)
        )
        if needs_mint:
            token = EnvInstantiator.generatePassword(length=32, prefix="gw-")
            while proxy_key and token == proxy_key:
                token = EnvInstantiator.generatePassword(length=32, prefix="gw-")
            env_data["OPENCLAW_GATEWAY_TOKEN"] = token
        return True

    def seedProvider(
        self,
        provider: str,
        env_data: Dict[str, Any],
        ctx: Mapping[str, Any],
    ) -> bool:
        """Dispatch provider-specific secret seeding using orchestration context."""
        if provider == "ollama":
            self.seedOllama(
                env_data,
                ctx["my_node"],
                ctx["local_ip"],
                ctx["t_simple"],
                ctx["t_med"],
                ctx["asymmetric"],
            )
            return True
        if provider == "vllm":
            self.seedVllm(
                env_data,
                ctx["my_node"],
                ctx["cluster_nodes"],
                ctx["local_ip"],
                ctx["vllm_model"],
            )
            return True
        if provider == "litellm":
            self.seedLitellm(
                env_data,
                ctx["tier_val"],
                ctx["medium_urls"],
                ctx["complex_urls"],
                ctx["t_simple"],
                ctx["t_med"],
                ctx["t_comp"],
                local_bind_ip=ctx["local_ip"],
            )
            return True
        if provider == "openclaw":
            return self.seedOpenclaw(env_data)
        return self.seedMedia(provider, env_data, ctx["my_node"])
