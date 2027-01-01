"""Unit tests for mxy.agent.core.RunnerEnvSeeder provider secret seeding."""

import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _lib.is_dir() and str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy.agent import core  # NodeOrchestrator, RunnerEnvSeeder, SecretStore  # noqa: E402


class TestRunnerEnvSeeder(unittest.TestCase):
    """Verifies Ollama, vLLM, LiteLLM, media, and OpenClaw token seeding."""

    @staticmethod
    def _scaffoldSeeder(base: Path) -> tuple[Path, core.SecretStore, core.RunnerEnvSeeder]:
        """Create synthetic agent tree, SecretStore, and RunnerEnvSeeder."""
        agent_root = base / "workspace" / "src" / "projects" / "agent"
        for sub in (
            "services/runners/ollama",
            "services/runners/vllm",
            "services/proxies/litellm",
            "services/gateways/openclaw",
        ):
            (agent_root / sub).mkdir(parents=True, exist_ok=True)
        store = core.SecretStore(
            agent_root=agent_root,
            secrets_dir=base / "home" / ".config" / "mxy" / "agent",
            environ={},
        )
        seeder = core.RunnerEnvSeeder(
            agent_root=agent_root,
            secret_store=store,
            environ={},
            cpuinfo_path=agent_root / "no_cpuinfo",
        )
        return agent_root, store, seeder

    def test_isAmdApuLinux(self) -> None:
        """Enable Vulkan iGPU flags on Linux AMD APUs while excluding GB10/macOS."""
        cls = core.RunnerEnvSeeder
        self.assertTrue(
            cls.isAmdApuLinux(
                {"os": "Linux", "gpu_detected": "No Discrete GPU"},
                cpuinfo_text="vendor_id : AuthenticAMD\nmodel name : AMD Ryzen 7",
            )
        )
        self.assertFalse(
            cls.isAmdApuLinux(
                {"os": "Linux", "gpu_detected": "NVIDIA GB10"},
                cpuinfo_text="AuthenticAMD Ryzen",
            )
        )
        self.assertFalse(
            cls.isAmdApuLinux({"os": "Darwin", "gpu_detected": "Apple M4"}, cpuinfo_text="")
        )

    def test_readDacIp(self) -> None:
        """Resolve ConnectX DAC IP from METACLAW_CONFIG hardware node JSON."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            _, _, seeder = self._scaffoldSeeder(base)
            hw_dir = base / "config" / "data" / "hardware" / "node"
            hw_dir.mkdir(parents=True, exist_ok=True)
            (hw_dir / "spark1.json").write_text(
                json.dumps({"dac_ip": "10.99.0.1"}) + "\n", encoding="utf-8"
            )
            self.assertEqual(seeder.readDacIp({"hostname": "spark1"}), "10.99.0.1")
            self.assertEqual(
                seeder.readDacIp({"hostname": "spark2", "hardware": {"dac_ip": "10.99.0.2"}}),
                "10.99.0.2",
            )

    def test_seedOllama_asymmetric(self) -> None:
        """Scrub retired Scout specialty model and set 15m keep-alive under vLLM."""
        with tempfile.TemporaryDirectory() as td:
            _, _, seeder = self._scaffoldSeeder(Path(td).resolve())
            env_data = {
                "HIP_VISIBLE_DEVICES": "-1",
                "OLLAMA_SPECIALTY_MODELS": "ingu627/llama4-scout-q4:109b qwen2.5-vl:7b",
            }
            node = {
                "hostname": "compute",
                "planes": ["compute"],
                "hardware": {"os": "Linux", "gpu_detected": "AMD Ryzen APU"},
            }
            seeder.seedOllama(
                env_data, node, "100.64.0.20", "ollama/gemma4:e4b", "openai/ds", True
            )
            self.assertEqual(env_data["OLLAMA_HOST"], "100.64.0.20")
            self.assertEqual(env_data["OLLAMA_VULKAN"], "1")
            self.assertEqual(env_data["ROCR_VISIBLE_DEVICES"], "none")
            self.assertNotIn("HIP_VISIBLE_DEVICES", env_data)
            self.assertEqual(env_data["OLLAMA_SPECIALTY_MODELS"], "qwen2.5-vl:7b")
            self.assertEqual(env_data["OLLAMA_KEEP_ALIVE"], "15m")

    def test_seedVllm_dualSpark(self) -> None:
        """Assign TP=2 ranks, DAC master IP, headless worker flag, and image fix."""
        with tempfile.TemporaryDirectory() as td:
            _, _, seeder = self._scaffoldSeeder(Path(td).resolve())
            nodes = [
                {
                    "hostname": "spark1",
                    "planes": ["compute"],
                    "hardware": {"ip_address": "100.64.0.21", "dac_ip": "10.99.0.1"},
                    "providers": {"runner": {"uid": "vllm", "metal": False}},
                },
                {
                    "hostname": "spark2",
                    "planes": ["compute"],
                    "hardware": {"ip_address": "100.64.0.22", "dac_ip": "10.99.0.2"},
                    "providers": {"runner": {"uid": "vllm", "metal": False}},
                },
            ]
            env_w = {
                "VLLM_IMAGE": "eugr/spark-vllm:0.10.2",
                "VLLM_MODEL_ID": "unsloth/DeepSeek-V4-Flash-0731",
            }
            model = seeder.seedVllm(
                env_w, nodes[1], nodes, "100.64.0.22", seeder.DEFAULT_VLLM_MODEL
            )
            self.assertEqual(env_w["VLLM_IMAGE"], "eugr/spark-vllm:latest")
            self.assertEqual(model, "deepseek-ai/DeepSeek-V4-Flash-0731")
            self.assertEqual(env_w["VLLM_NNODES"], "2")
            self.assertEqual(env_w["VLLM_NODE_RANK"], "1")
            self.assertEqual(env_w["VLLM_MASTER_ADDR"], "10.99.0.1")
            self.assertEqual(env_w["VLLM_HOST_IP"], "10.99.0.2")
            self.assertEqual(env_w["VLLM_HEADLESS_FLAG"], "--headless")

    def test_seedLitellm_cloud(self) -> None:
        """Scrub legacy keys and populate cloud Gemini endpoints on Tier 0/1."""
        with tempfile.TemporaryDirectory() as td:
            _, _, seeder = self._scaffoldSeeder(Path(td).resolve())
            env_data = {"TIER_0_APIKEY": "stale", "SCOUT_MODEL_ID": "old"}
            seeder.seedLitellm(
                env_data,
                tier_val=1,
                medium_urls=[],
                complex_urls=[],
                target_simple="ollama/gemma4:e4b",
                target_medium="gemini/gemini-3-flash-preview",
                target_complex="gemini/gemini-3.1-pro-preview",
            )
            self.assertNotIn("TIER_0_APIKEY", env_data)
            self.assertNotIn("SCOUT_MODEL_ID", env_data)
            self.assertEqual(env_data["LITELLM_LOCAL_MODEL_COST_MAP"], "True")
            self.assertEqual(env_data["COMPLEX_MODEL_API_KEY"], "${GEMINI_API_KEY}")
            self.assertEqual(env_data["COMPUTE_RUNNER_URLS"], "")

    def test_seedMedia_amd(self) -> None:
        """Select ROCm compose overlay for AMD APU ComfyUI and Stable Audio."""
        node = {"hardware": {"os": "Linux", "gpu_detected": "AMD Strix APU"}}
        comfy: dict = {"COMPOSE_FILE": "stale"}
        self.assertTrue(core.RunnerEnvSeeder.seedMedia("comfyui", comfy, node))
        self.assertEqual(comfy["COMFYUI_IMAGE_URI"], "yanwk/comfyui-boot:rocm7")
        self.assertNotIn("COMPOSE_FILE", comfy)

        audio: dict = {}
        self.assertTrue(core.RunnerEnvSeeder.seedMedia("stableaudio", audio, node))
        self.assertTrue("docker-compose.amd.yml" in audio["STABLEAUDIO_COMPOSE_FILE"])

    def test_seedOpenclaw_distinct(self) -> None:
        """Mint dedicated OPENCLAW_GATEWAY_TOKEN distinct from ACTIVE_PROXY_KEY."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, store, seeder = self._scaffoldSeeder(Path(td).resolve())
            store.saveScope(
                agent_root / "services" / "proxies" / "litellm",
                {"ACTIVE_PROXY_KEY": "sk-shared-proxy-key"},
            )
            env_data = {"OPENCLAW_GATEWAY_TOKEN": "sk-shared-proxy-key"}
            self.assertTrue(seeder.seedOpenclaw(env_data))
            tok = env_data["OPENCLAW_GATEWAY_TOKEN"]
            self.assertTrue(tok.startswith("gw-"))
            self.assertNotEqual(tok, "sk-shared-proxy-key")

            self.assertTrue(seeder.seedOpenclaw(env_data))
            self.assertEqual(env_data["OPENCLAW_GATEWAY_TOKEN"], tok)

    def test_flow_ollamaResidency(self) -> None:
        """Verify Vulkan installer prerequisites, cold specialty plan, and ComfyUI LRU."""
        ollama_dir = PROJECT_ROOT / "services" / "runners" / "ollama"
        install_txt = (ollama_dir / "install.sh").read_text(encoding="utf-8")
        self.assertTrue("ensure_linux_vulkan_prereqs" in install_txt)
        self.assertTrue("mesa-vulkan-drivers" in install_txt)
        self.assertTrue(
            install_txt.index("ensure_linux_vulkan_prereqs\n")
            < install_txt.index("is already installed")
        )
        comfy_txt = (
            PROJECT_ROOT / "services" / "diffusion-runners" / "comfyui" / "docker-compose.yml"
        ).read_text(encoding="utf-8")
        self.assertTrue("--listen 0.0.0.0 --cache-lru 3" in comfy_txt)
        self.assertFalse("--normalvram" in comfy_txt)

        spec = importlib.util.spec_from_file_location("_ollama_pull", ollama_dir / "pull_models.py")
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.assertEqual(mod.normalizeKeepAlive("-1"), -1)
        pull_list, hot = mod.resolveModelPlan(
            {"OLLAMA_PRIMARY_MODEL": "", "OLLAMA_TARGET_MODELS": "", "OLLAMA_SPECIALTY_MODELS": "qwen3:32b qwen2.5-vl:7b"},
            has_gateway=False,
            environ={},
        )
        self.assertEqual(pull_list, ["qwen3:32b", "qwen2.5-vl:7b"])
        self.assertIsNone(hot)

    def test_flow_vllmPullTelemetry(self) -> None:
        """Verify shell-env quoting, local-first stamp, and Docker event parsing."""
        vllm_dir = PROJECT_ROOT / "services" / "runners" / "vllm"
        compose_txt = (vllm_dir / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertTrue("0x8915" in compose_txt and "infiniband" in compose_txt)
        mk_txt = (vllm_dir / "Makefile").read_text(encoding="utf-8")
        self.assertTrue("--shell-env" in mk_txt and "define load_vllm_env" not in mk_txt)

        spec = importlib.util.spec_from_file_location("_vllm_pull", vllm_dir / "pull_models.py")
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        exports = mod.formatShellEnv(
            {"VLLM_EXTRA_ARGS": "--tokenizer-mode deepseek_v4", "VLLM_NODE_RANK": "1"}
        )
        sh_chk = subprocess.run(
            ["/bin/sh", "-c", f'{exports}\nprintf "%s|%s" "$VLLM_NODE_RANK" "$VLLM_EXTRA_ARGS"'],
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(sh_chk.stdout, "1|--tokenizer-mode deepseek_v4")

        layers: dict = {}
        mod.parseDockerEvent(
            {"id": "7a68e90c541b", "status": "Downloading", "progressDetail": {"current": 10, "total": 52428800}},
            layers, 100.0,
        )
        receipt = mod.parseDockerEvent(
            {"id": "7a68e90c541b", "status": "Download complete"}, layers, 102.0
        )
        self.assertTrue(receipt is not None and "25.0 MB/s" in receipt)

    def test_flow_asymmetricDualSpark(self) -> None:
        """Verify 4-node Dual-Spark reconcile, scout scrubbing, and reasoning tiers."""
        import yaml

        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, _, _ = self._scaffoldSeeder(base)
            for uids, uid in (("proxies", "proxy"), ("runners", "runner")):
                (agent_root / "services" / uids / ".service.json").write_text(
                    json.dumps({"uid": uid, "uids": uids}), encoding="utf-8"
                )
            hw_dir = base / "config" / "data" / "hardware" / "node"
            hw_dir.mkdir(parents=True, exist_ok=True)
            for host_n, dac in (("spark1", "10.99.0.1"), ("spark2", "10.99.0.2")):
                (hw_dir / f"{host_n}.json").write_text(
                    json.dumps({"dac_ip": dac}) + "\n", encoding="utf-8"
                )
            vllm_dir = agent_root / "services" / "runners" / "vllm"
            shutil.copyfile(
                PROJECT_ROOT / "services" / "runners" / "vllm" / ".env.template",
                vllm_dir / ".env.template",
            )
            specs = (
                ("control", "control", "100.123.133.121", "proxy", "litellm", False),
                ("compute", "compute", "100.116.216.4", "runner", "ollama", True),
                ("spark1", "compute", "100.101.218.106", "runner", "vllm", False),
                ("spark2", "compute", "100.113.252.0", "runner", "vllm", False),
            )
            nodes = [
                {
                    "hostname": h, "tier": 2, "planes": [pl],
                    "hardware": {"os": "Linux", "ip_address": ip},
                    "providers": {pk: {"uid": pv, "metal": metal}},
                }
                for h, pl, ip, pk, pv, metal in specs
            ]
            prof_path = base / "state" / "agent" / "profile.json"
            prof_path.parent.mkdir(parents=True, exist_ok=True)
            prof_path.write_text(json.dumps({"nodes": nodes}), encoding="utf-8")
            core.SecretStore(agent_root=agent_root, secrets_dir=base / "s_control", environ={}).saveScope(
                agent_root / "services" / "proxies" / "litellm", {"SCOUT_MODEL_ID": "stale-scout"}
            )
            for host in ("control", "compute", "spark1", "spark2"):
                h_store = core.SecretStore(agent_root=agent_root, secrets_dir=base / f"s_{host}", environ={})
                orch = core.NodeOrchestrator(
                    agent_root=agent_root, secret_store=h_store, hostname=host,
                    environ={}, cpuinfo_path=agent_root / "no_cpuinfo",
                )
                self.assertTrue(orch.reconcile()["ok"])
                (agent_root / "services" / "runner").unlink(missing_ok=True)
                (agent_root / "services" / "proxy").unlink(missing_ok=True)

            c_sec = core.SecretStore(agent_root=agent_root, secrets_dir=base / "s_control", environ={}).loadScope(
                agent_root / "services" / "proxies" / "litellm"
            )
            self.assertNotIn("SCOUT_MODEL_ID", c_sec)
            litellm_dir = PROJECT_ROOT / "services" / "proxies" / "litellm"
            cfg = yaml.safe_load((litellm_dir / "config.yaml").read_text("utf-8"))
            spec = importlib.util.spec_from_file_location(
                "_litellm_asym", litellm_dir / "advanced" / "patch_entrypoint.py"
            )
            assert spec is not None and spec.loader is not None
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            by_name = {m["model_name"]: m for m in mod.expandComputeDeployments(cfg, c_sec)["model_list"]}
            self.assertFalse(by_name["medium-model"]["litellm_params"]["extra_body"]["chat_template_kwargs"]["thinking"])
            self.assertTrue(by_name["complex-model"]["litellm_params"]["extra_body"]["chat_template_kwargs"]["thinking"])


if __name__ == "__main__":
    unittest.main()
