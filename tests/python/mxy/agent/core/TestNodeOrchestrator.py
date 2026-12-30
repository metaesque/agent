"""Unit tests for mxy.agent.core.NodeOrchestrator state enforcement."""

import json
import os
from pathlib import Path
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

from mxy.agent import core  # NodeOrchestrator, SecretStore  # noqa: E402


class TestNodeOrchestrator(unittest.TestCase):
    """Verifies tier weights, APU flags, SecretStore seeding, and cluster DNS."""

    @staticmethod
    def _buildFixture(base: Path) -> tuple[Path, core.SecretStore]:
        """Scaffold synthetic services tree and isolated SecretStore."""
        agent_root = base / "workspace" / "src" / "projects" / "agent"
        svcs = {
            "networks": ("network", "tailscale", "TAILSCALE_AUTHKEY=change_me_to_K[]\n"),
            "proxies": ( "proxy", "litellm", "SIMPLE_MODEL_ID=change_me_to_M[a]\n"
            "MEDIUM_MODEL_API_BASE=change_me_to_B[]\n" "COMPLEX_MODEL_API_BASE=change_me_to_C[]\n"
            "COMPUTE_RUNNER_URLS=change_me_to_U[]\n", ), "runners": ( "runner", "ollama",
            "OLLAMA_HOST=change_me_to_H[127.0.0.1]\nOLLAMA_TARGET_MODELS=change_me_to_T[]\n", )
        }
        for uids, (uid, prov, tpl) in svcs.items():
            s_dir = agent_root / "services" / uids
            p_dir = s_dir / prov
            p_dir.mkdir(parents=True, exist_ok=True)
            (s_dir / ".service.json").write_text(
                json.dumps({"uid": uid, "uids": uids}), encoding="utf-8"
            )
            (p_dir / ".env.template").write_text(tpl, encoding="utf-8")

        store = core.SecretStore(
            agent_root=agent_root, secrets_dir=base / "home" / ".config" / "mxy" / "agent",
            environ={}
        )
        return agent_root, store

    def test_tierWeight(self) -> None:
        """Normalize numeric and 3A/3E/4 string tiers to integer weights."""
        cls = core.NodeOrchestrator
        self.assertEqual(cls.tierWeight(0), 0)
        self.assertEqual(cls.tierWeight("2"), 2)
        self.assertEqual(cls.tierWeight("3E"), 3)
        self.assertEqual(cls.tierWeight("4"), 4)

    def test_isAmdApuLinux_apu(self) -> None:
        """Enable Vulkan iGPU overrides on Linux AMD Ryzen APU hosts."""
        self.assertTrue(
            core.NodeOrchestrator.isAmdApuLinux( {"os": "Linux", "gpu_detected": "No Discrete GPU"},
            cpuinfo_text="vendor_id : AuthenticAMD\nmodel name : AMD Ryzen 7", )
        )
        self.assertFalse(
            core.NodeOrchestrator.isAmdApuLinux( {"os": "Darwin", "gpu_detected": "Apple M4"},
            cpuinfo_text="", )
        )

    def test_isAmdApuLinux_nvidia(self) -> None:
        """Skip Vulkan APU overrides on NVIDIA and GB10 Superchip hosts."""
        self.assertFalse(
            core.NodeOrchestrator.isAmdApuLinux( {"os": "Linux", "gpu_detected": "NVIDIA GB10"},
            cpuinfo_text="AuthenticAMD Ryzen", )
        )

    def test_loadServicesMap(self) -> None:
        """Discover service UIDs and plural directory mappings from disk."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, store = self._buildFixture(Path(td).resolve())
            orch = core.NodeOrchestrator(
                agent_root=agent_root, secret_store=store, environ={}
            )
            s_map = orch.loadServicesMap()
            self.assertEqual(s_map["proxy"]["uids"], "proxies")
            self.assertEqual(s_map["runner"]["uids"], "runners")

    def test_reconcile_control(self) -> None:
        """Evacuate profile, .metal, .env, and .env.cluster to state/agent."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, store = self._buildFixture(base)
            state_agent = base / "state" / "agent"
            litellm_dir = agent_root / "services" / "proxies" / "litellm"
            (litellm_dir / ".env.json").write_text(
                '{"ACTIVE_PROXY_KEY": "sk-keep", "TIER_0_APIKEY": "old"}\n',
                encoding="utf-8",
            )
            profile = {
                "nodes": [
                    {
                        "hostname": "ctrl-box",
                        "tier": 2,
                        "planes": ["control"],
                        "hardware": {
                            "os": "Linux",
                            "ip_address": "100.64.0.10",
                            "tailscale_active": True,
                        },
                        "providers": {
                            "network": {"uid": "tailscale", "metal": False},
                            "proxy": {"uid": "litellm", "metal": False},
                        },
                    },
                    {
                        "hostname": "comp-box",
                        "tier": 2,
                        "planes": ["compute"],
                        "hardware": {"os": "Linux", "ip_address": "100.64.0.20"},
                        "providers": {"runner": {"uid": "ollama", "metal": True}},
                    },
                ]
            }
            (agent_root / "profile.json").write_text(
                json.dumps(profile), encoding="utf-8"
            )
            orch = core.NodeOrchestrator(
                agent_root=agent_root,
                secret_store=store,
                hostname="ctrl-box",
                environ={},
                cpuinfo_path=agent_root / "no_cpuinfo",
            )
            res = orch.reconcile()
            self.assertTrue(res["ok"])
            self.assertEqual(res["mapped_count"], 3)
            self.assertFalse((litellm_dir / ".env.json").exists())
            self.assertFalse((agent_root / "profile.json").exists())
            self.assertTrue((state_agent / "profile.json").is_file())
            self.assertFalse((agent_root / ".env.cluster").exists())
            self.assertTrue((state_agent / ".env.cluster").is_file())
            self.assertFalse(
                (agent_root / "services" / "networks" / "tailscale" / ".metal").exists()
            )
            self.assertTrue(
                (
                    state_agent
                    / "services"
                    / "networks"
                    / "tailscale"
                    / ".metal"
                ).is_file()
            )
            self.assertEqual(
                os.readlink(agent_root / "services" / "proxy"),
                "proxies/litellm",
            )
            saved = store.loadScope(litellm_dir)
            self.assertEqual(saved["ACTIVE_PROXY_KEY"], "sk-keep")
            self.assertTrue("TIER_0_APIKEY" not in saved)
            self.assertEqual(
                saved["SIMPLE_MODEL_API_BASE"], "http://100.64.0.10:11434"
            )
            self.assertEqual(
                saved["MEDIUM_MODEL_API_BASE"], "http://100.64.0.20:11434"
            )
            ollama_saved = store.loadScope(
                agent_root / "services" / "runners" / "ollama"
            )
            self.assertEqual(ollama_saved["OLLAMA_HOST"], "100.64.0.10")

    def test_reconcile_teardown(self) -> None:
        """Tear down and remove stale symlinks when providers are unassigned."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, store = self._buildFixture(Path(td).resolve())
            stale_sym = agent_root / "services" / "proxy"
            stale_sym.symlink_to(Path("proxies") / "litellm")
            down_calls: list[Path] = []
            (agent_root / "profile.json").write_text(
                json.dumps(
                    {
                        "nodes": [
                            {
                                "hostname": "edge-node",
                                "tier": 2,
                                "planes": ["compute"],
                                "hardware": {"os": "Linux", "ip_address": "100.64.0.30"},
                                "providers": {},
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            orch = core.NodeOrchestrator(
                agent_root=agent_root,
                secret_store=store,
                hostname="edge-node",
                environ={},
                teardown_runner=lambda p: down_calls.append(p),
            )
            res = orch.reconcile()
            self.assertEqual(res["torn_down"], ["proxy"])
            self.assertEqual(len(down_calls), 1)
            self.assertFalse(stale_sym.is_symlink())

    def test_writeClusterDns(self) -> None:
        """Write mode 0600 POSIX-safe .env.cluster keys with MESH_BIND_IP."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, store = self._buildFixture(base)
            (agent_root / ".env.cluster").write_text("OLD=1\n", encoding="utf-8")
            profile = {
                "nodes": [
                    {
                        "hostname": "ctrl",
                        "planes": ["control"],
                        "hardware": {"ip_address": "100.64.0.1"},
                        "providers": {"proxy": "litellm", "collector": "telegraf"},
                    },
                    {
                        "hostname": "comp",
                        "planes": ["compute"],
                        "hardware": {"ip_address": "100.64.0.2"},
                        "providers": {
                            "runner": "ollama",
                            "acoustic-runner": "stableaudio",
                            "collector": "telegraf",
                        },
                    },
                ]
            }
            orch = core.NodeOrchestrator(
                agent_root=agent_root,
                secret_store=store,
                hostname="comp",
                environ={},
            )
            dns_file = orch.writeClusterDns(profile, profile["nodes"][1])
            self.assertEqual(dns_file, base / "state" / "agent" / ".env.cluster")
            self.assertFalse((agent_root / ".env.cluster").exists())
            txt = dns_file.read_text(encoding="utf-8")
            self.assertTrue("MESH_BIND_IP=100.64.0.2\n" in txt)
            self.assertTrue("ACTIVE_PROXY_HOST=100.64.0.1\n" in txt)
            self.assertTrue("ACTIVE_RUNNER_HOST=100.64.0.2\n" in txt)
            self.assertTrue("ACTIVE_ACOUSTIC_RUNNER_HOST=100.64.0.2\n" in txt)
            self.assertFalse("ACTIVE_ACOUSTIC-RUNNER_HOST" in txt)
            self.assertTrue("ACTIVE_COLLECTOR_HOST=comp\n" in txt)

    def test_resolveComputeUrls(self) -> None:
        """Collect ordered, deduplicated Ollama URLs across compute nodes."""
        nodes = [
            {
                "hostname": "control",
                "planes": ["control"],
                "hardware": {"ip_address": "100.64.0.10"},
                "providers": {"runner": {"uid": "ollama", "metal": True}},
            },
            {
                "hostname": "compute",
                "planes": ["compute"],
                "hardware": {"ip_address": "100.64.0.20"},
                "providers": {"runner": {"uid": "ollama", "metal": True}},
            },
            {
                "hostname": "spark1",
                "planes": ["compute"],
                "hardware": {"ip_address": "100.64.0.21"},
                "providers": {"runner": {"uid": "ollama", "metal": True}},
            },
            {
                "hostname": "spark2",
                "planes": ["compute"],
                "hardware": {"ip_address": "100.64.0.22"},
                "providers": {"runner": {"uid": "ollama", "metal": True}},
            },
            {
                "hostname": "vllm-box",
                "planes": ["compute"],
                "hardware": {"ip_address": "100.64.0.23"},
                "providers": {"runner": {"uid": "vllm", "metal": False}},
            },
        ]
        urls = core.NodeOrchestrator.resolveComputeUrls(nodes)
        self.assertEqual(
            urls,
            [
                "http://100.64.0.20:11434",
                "http://100.64.0.21:11434",
                "http://100.64.0.22:11434",
            ],
        )

    def test_resolveMeshBindIp(self) -> None:
        """Bind Tailscale CGNAT IP on cluster nodes and 127.0.0.1 on LAN solo."""
        cls = core.NodeOrchestrator
        ts_node = {
            "hostname": "control",
            "planes": ["control"],
            "hardware": {"ip_address": "100.123.133.121"},
        }
        lan_solo = {
            "hostname": "laptop",
            "planes": [],
            "hardware": {"ip_address": "192.168.1.44", "tailscale_active": False},
        }
        self.assertEqual(cls.resolveMeshBindIp(ts_node, [ts_node]), "100.123.133.121")
        self.assertEqual(cls.resolveMeshBindIp(lan_solo, [lan_solo]), "127.0.0.1")

    def test_reconcile_multinode(self) -> None:
        """Seed COMPUTE_RUNNER_URLS into state/agent/services/proxies/litellm."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, store = self._buildFixture(base)
            profile = {
                "nodes": [
                    {
                        "hostname": "control",
                        "tier": 3,
                        "planes": ["control"],
                        "hardware": {"os": "Linux", "ip_address": "100.64.0.10"},
                        "providers": {"proxy": {"uid": "litellm", "metal": False}},
                    },
                    {
                        "hostname": "compute",
                        "tier": 3,
                        "planes": ["compute"],
                        "hardware": {"os": "Linux", "ip_address": "100.64.0.20"},
                        "providers": {"runner": {"uid": "ollama", "metal": True}},
                    },
                    {
                        "hostname": "spark1",
                        "tier": 4,
                        "planes": ["compute"],
                        "hardware": {"os": "Linux", "ip_address": "100.64.0.21"},
                        "providers": {"runner": {"uid": "ollama", "metal": True}},
                    },
                    {
                        "hostname": "spark2",
                        "tier": 4,
                        "planes": ["compute"],
                        "hardware": {"os": "Linux", "ip_address": "100.64.0.22"},
                        "providers": {"runner": {"uid": "ollama", "metal": True}},
                    },
                ]
            }
            (agent_root / "profile.json").write_text(
                json.dumps(profile), encoding="utf-8"
            )
            orch = core.NodeOrchestrator(
                agent_root=agent_root,
                secret_store=store,
                hostname="control",
                environ={},
                cpuinfo_path=agent_root / "no_cpuinfo",
            )
            res = orch.reconcile()
            self.assertTrue(res["ok"])
            litellm_dir = agent_root / "services" / "proxies" / "litellm"
            saved = store.loadScope(litellm_dir)
            expected_urls = (
                "http://100.64.0.20:11434,"
                "http://100.64.0.21:11434,"
                "http://100.64.0.22:11434"
            )
            self.assertEqual(saved["COMPUTE_RUNNER_URLS"], expected_urls)
            self.assertFalse((litellm_dir / ".env").exists())
            state_env = (
                base
                / "state"
                / "agent"
                / "services"
                / "proxies"
                / "litellm"
                / ".env"
            )
            rendered = state_env.read_text(encoding="utf-8")
            self.assertTrue(f"COMPUTE_RUNNER_URLS={expected_urls}\n" in rendered)

    def test_flow_litellmPatch(self) -> None:
        """Verify config.yaml function calling, tool scoping, and expansion."""
        import asyncio
        import importlib.util
        from types import SimpleNamespace
        import yaml

        litellm_dir = PROJECT_ROOT / "services" / "proxies" / "litellm"
        cfg = yaml.safe_load((litellm_dir / "config.yaml").read_text("utf-8"))
        self.assertEqual(cfg["router_settings"]["routing_strategy"], "least-busy")
        by_name = {m["model_name"]: m for m in cfg["model_list"]}
        for required in (
            "simple-model",
            "medium-model",
            "complex-model",
            "litellm/complex-model",
            "judge-model",
            "ollama/gemma4:e4b",
        ):
            info = by_name[required].get("model_info") or {}
            self.assertTrue(info.get("supports_function_calling") is True)

        patch_path = litellm_dir / "advanced" / "patch_entrypoint.py"
        spec = importlib.util.spec_from_file_location("_litellm_patch", patch_path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        expanded = mod.expandComputeDeployments(
            cfg,
            {
                "MEDIUM_MODEL_ID": "ollama_chat/qwen3:32b",
                "COMPLEX_MODEL_ID": "ollama_chat/ingu627/llama4-scout-q4:109b",
                "COMPUTE_RUNNER_URLS": (
                    "http://100.64.0.20:11434,"
                    "http://100.64.0.21:11434,"
                    "http://100.64.0.22:11434"
                ),
            },
        )
        med_entries = [
            m for m in expanded["model_list"] if m["model_name"] == "medium-model"
        ]
        self.assertEqual(len(med_entries), 3)
        self.assertIsNot(med_entries[0]["model_info"], med_entries[1]["model_info"])

        interceptor = mod.ToolCallInterceptor()
        raw_json = '{"name": "run_cmd", "parameters": {"cmd": "uptime"}}'
        plain_resp = SimpleNamespace(
            choices=[
                SimpleNamespace(
                    finish_reason="stop",
                    message=SimpleNamespace(content=raw_json, tool_calls=None),
                )
            ]
        )
        asyncio.run(interceptor.async_post_call_success_hook({}, None, plain_resp))
        self.assertEqual(plain_resp.choices[0].message.content, raw_json)
        self.assertIsNone(plain_resp.choices[0].message.tool_calls)

        declared = {
            "tools": [{"type": "function", "function": {"name": "run_cmd"}}]
        }
        asyncio.run(
            interceptor.async_post_call_success_hook(declared, None, plain_resp)
        )
        self.assertIsNone(plain_resp.choices[0].message.content)
        self.assertEqual(
            plain_resp.choices[0].message.tool_calls[0].function.name, "run_cmd"
        )

        class _FakeEncoder:
            name = "gemini/gemini-embedding-001"

            class litellm_router_instance:
                @staticmethod
                def embedding(input, model, **_kw):
                    return {
                        "data": [
                            {"index": idx, "embedding": [float(idx)]}
                            for idx in reversed(range(len(input)))
                        ]
                    }

        vecs = mod.chunked_encode_queries(_FakeEncoder(), [f"u{i}" for i in range(95)])
        self.assertEqual(len(vecs), 95)
        self.assertEqual(vecs[0], [0.0])
        self.assertEqual(vecs[94], [4.0])

    def test_flow_openclawPatch(self) -> None:
        """Verify OpenClaw tool allowlist pruning, aliases, and global plugin path."""
        import importlib.util
        import yaml

        patch_path = (
            PROJECT_ROOT / "services" / "gateways" / "openclaw" / "patch_routing.py"
        )
        spec = importlib.util.spec_from_file_location("_openclaw_patch", patch_path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        stub_cfg, stub_pruned = mod.resolveAgentTools([{"name": "modify_calendar"}])
        self.assertEqual(stub_cfg, {"profile": "minimal"})
        self.assertEqual(stub_pruned, ["modify_calendar"])

        dev_cfg, dev_pruned = mod.resolveAgentTools(
            [
                {"name": "run_test_suite"},
                {"name": "read_workspace_file"},
                {"name": "write_workspace_file"},
                {"name": "web_search"},
            ]
        )
        self.assertEqual(dev_cfg["profile"], "full")
        self.assertEqual(
            dev_cfg["allow"], ["exec", "read", "write", "edit", "web_search"]
        )
        self.assertEqual(dev_pruned, [])

        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            ws = base / "workspace"
            cfg_dir = base / "oc_cfg"
            (ws / "agents" / "self").mkdir(parents=True)
            (ws / "agents" / "self" / "integrator.yaml").write_text(
                yaml.safe_dump(
                    {
                        "name": "integrator",
                        "model": "simple-model",
                        "constraints": {"max_tokens": 4096, "temperature": 0.1},
                        "tools": [{"name": "modify_calendar"}],
                        "routing": {"is_lead": False, "skill_signature": "Schedule"},
                    }
                ),
                encoding="utf-8",
            )
            plugin_dir = mod.provisionWorkspacePlugin(
                ws, "semantic_predictive", config_dir=cfg_dir
            )
            self.assertEqual(plugin_dir, cfg_dir / "extensions" / "metaclaw-routing")
            self.assertTrue((plugin_dir / "index.ts").is_file())
            self.assertTrue((plugin_dir / "lexical_predictive.js").is_file())

            data: dict = {}
            mod.applyBaselineGatewayConfig(data, {"ACTIVE_PROXY_KEY": "sk-test"})
            mod.discoverAgentsAndUtterances(
                data, ws, plugin_dir, base / "litellm_state", "flat"
            )
            mod.scrubLegacyPluginPaths(data, {})
            self.assertTrue(
                data["plugins"]["entries"]["metaclaw-routing"]["enabled"] is True
            )
            self.assertTrue((plugin_dir / "routing_meta.json").is_file())
            entries = {e["id"]: e for e in data["agents"]["list"] if "tools" in e}
            self.assertEqual(
                entries["self_integrator"]["tools"], {"profile": "minimal"}
            )
            self.assertNotIn("stream", entries["self_integrator"].get("params", {}))

    def test_flow_ollamaResidency(self) -> None:
        """Verify Vulkan installer prerequisites, cold specialty plan, and ComfyUI LRU."""
        import importlib.util

        ollama_dir = PROJECT_ROOT / "services" / "runners" / "ollama"
        install_txt = (ollama_dir / "install.sh").read_text(encoding="utf-8")
        self.assertTrue("ensure_linux_vulkan_prereqs" in install_txt)
        self.assertTrue("mesa-vulkan-drivers" in install_txt)
        self.assertTrue(
            install_txt.index("ensure_linux_vulkan_prereqs\n")
            < install_txt.index("is already installed")
        )

        comfy_txt = (
            PROJECT_ROOT
            / "services"
            / "diffusion-runners"
            / "comfyui"
            / "docker-compose.yml"
        ).read_text(encoding="utf-8")
        self.assertTrue("--normalvram --cache-lru 3" in comfy_txt)

        spec = importlib.util.spec_from_file_location(
            "_ollama_pull", ollama_dir / "pull_models.py"
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        self.assertEqual(mod.normalizeKeepAlive("-1"), -1)
        pull_list, hot = mod.resolveModelPlan(
            {
                "OLLAMA_PRIMARY_MODEL": "",
                "OLLAMA_TARGET_MODELS": "",
                "OLLAMA_SPECIALTY_MODELS": "ingu627/llama4-scout-q4:109b qwen3:32b",
            },
            has_gateway=False,
            environ={},
        )
        self.assertEqual(
            pull_list, ["ingu627/llama4-scout-q4:109b", "qwen3:32b"]
        )
        self.assertIsNone(hot)

    def test_flow_asymmetricDualSpark(self) -> None:
        """Verify nested DAC lookup, legacy slug healing, vLLM .env, and scout tier."""
        import importlib.util
        import shutil
        import yaml

        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, _ = self._buildFixture(base)
            hw_node_dir = base / "config" / "data" / "hardware" / "node"
            hw_node_dir.mkdir(parents=True, exist_ok=True)
            (hw_node_dir / "spark1.json").write_text(
                '{"dac_ip": "10.99.0.1"}\n', encoding="utf-8"
            )
            (hw_node_dir / "spark2.json").write_text(
                '{"dac_ip": "10.99.0.2"}\n', encoding="utf-8"
            )
            vllm_dir = agent_root / "services" / "runners" / "vllm"
            vllm_dir.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(
                PROJECT_ROOT / "services" / "runners" / "vllm" / ".env.template",
                vllm_dir / ".env.template",
            )
            profile = {
                "nodes": [
                    {
                        "hostname": "control",
                        "tier": 2,
                        "planes": ["control"],
                        "hardware": {"os": "Linux", "ip_address": "100.123.133.121"},
                        "providers": {"proxy": {"uid": "litellm", "metal": False}},
                    },
                    {
                        "hostname": "compute",
                        "tier": 2,
                        "planes": ["compute"],
                        "hardware": {"os": "Linux", "ip_address": "100.116.216.4"},
                        "providers": {"runner": {"uid": "ollama", "metal": True}},
                    },
                    {
                        "hostname": "spark1",
                        "tier": 2,
                        "planes": ["compute"],
                        "hardware": {"os": "Linux", "ip_address": "100.101.218.106"},
                        "providers": {"runner": {"uid": "vllm", "metal": False}},
                    },
                    {
                        "hostname": "spark2",
                        "tier": 2,
                        "planes": ["compute"],
                        "hardware": {"os": "Linux", "ip_address": "100.113.252.0"},
                        "providers": {"runner": {"uid": "vllm", "metal": False}},
                    },
                ]
            }
            prof_path = base / "state" / "agent" / "profile.json"
            prof_path.parent.mkdir(parents=True, exist_ok=True)
            prof_path.write_text(json.dumps(profile), encoding="utf-8")

            core.SecretStore(
                agent_root=agent_root, secrets_dir=base / "s_spark1", environ={}
            ).saveScope(vllm_dir, {"VLLM_MODEL_ID": "unsloth/DeepSeek-V4-Flash-0731"})

            for host in ("control", "compute", "spark1", "spark2"):
                h_store = core.SecretStore(
                    agent_root=agent_root, secrets_dir=base / f"s_{host}", environ={}
                )
                orch = core.NodeOrchestrator(
                    agent_root=agent_root,
                    secret_store=h_store,
                    hostname=host,
                    environ={},
                    cpuinfo_path=agent_root / "no_cpuinfo",
                )
                self.assertTrue(orch.reconcile()["ok"])
                (agent_root / "services" / "runner").unlink(missing_ok=True)
                (agent_root / "services" / "proxy").unlink(missing_ok=True)

            vllm_env = (
                base / "state" / "agent" / "services" / "runners" / "vllm" / ".env"
            ).read_text(encoding="utf-8")
            self.assertTrue(
                "VLLM_MODEL_ID=deepseek-ai/DeepSeek-V4-Flash-0731\n" in vllm_env
            )
            self.assertTrue("VLLM_NNODES=2\n" in vllm_env)
            self.assertTrue("VLLM_NODE_RANK=1\n" in vllm_env)
            self.assertTrue("VLLM_TP_SIZE=2\n" in vllm_env)
            self.assertTrue("VLLM_MASTER_ADDR=10.99.0.1\n" in vllm_env)
            self.assertTrue("VLLM_HOST_IP=10.99.0.2\n" in vllm_env)
            self.assertTrue("VLLM_HEADLESS_FLAG=--headless\n" in vllm_env)

            c_sec = core.SecretStore(
                agent_root=agent_root, secrets_dir=base / "s_control", environ={}
            ).loadScope(agent_root / "services" / "proxies" / "litellm")
            self.assertEqual(
                c_sec["COMPLEX_MODEL_ID"],
                "openai/deepseek-ai/DeepSeek-V4-Flash-0731",
            )
            litellm_dir = PROJECT_ROOT / "services" / "proxies" / "litellm"
            cfg = yaml.safe_load((litellm_dir / "config.yaml").read_text("utf-8"))
            self.assertEqual(cfg["model_list"][0]["litellm_params"]["num_ctx"], 32768)
            spec = importlib.util.spec_from_file_location(
                "_litellm_asym", litellm_dir / "advanced" / "patch_entrypoint.py"
            )
            assert spec is not None and spec.loader is not None
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            expanded = mod.expandComputeDeployments(cfg, c_sec)
            by_name = {m["model_name"]: m for m in expanded["model_list"]}
            self.assertIn("scout-model", by_name)

    def test_flow_vllmPullTelemetry(self) -> None:
        """Verify Docker layer receipts, local-first stamp, and Python NIC detection."""
        import importlib.util

        vllm_dir = PROJECT_ROOT / "services" / "runners" / "vllm"
        compose_txt = (vllm_dir / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertTrue("0x8915" in compose_txt and "infiniband" in compose_txt)
        self.assertTrue("command -v ip" not in compose_txt)
        mk_txt = (vllm_dir / "Makefile").read_text(encoding="utf-8")
        self.assertTrue("shlex.quote" in mk_txt and "RestartCount" in mk_txt)

        spec = importlib.util.spec_from_file_location(
            "_vllm_pull", vllm_dir / "pull_models.py"
        )
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        self.assertEqual(mod.formatBytes(3.5 * 1024**3), "3.50 GB")
        layers: dict = {}
        mod.parseDockerEvent(
            {
                "id": "7a68e90c541b",
                "status": "Downloading",
                "progressDetail": {"current": 10 * 1024**2, "total": 50 * 1024**2},
            },
            layers,
            100.0,
        )
        receipt = mod.parseDockerEvent(
            {"id": "7a68e90c541b", "status": "Download complete"}, layers, 102.0
        )
        self.assertTrue(receipt is not None and "25.0 MB/s" in receipt)

        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            peer = base / "peer" / "deepseek-ai" / "DeepSeek-V4-Flash-0731"
            peer.mkdir(parents=True)
            (peer / "config.json").write_text('{"arch":"dsv4"}\n', encoding="utf-8")
            (peer / ".complete_sha").write_text("abc12345\n", encoding="utf-8")
            dest = mod.pullHfModel(
                "deepseek-ai/DeepSeek-V4-Flash-0731",
                base / "local_hf",
                peer_roots=[base / "peer"],
            )
            self.assertTrue((dest / ".complete_sha").is_file())
            again = mod.pullHfModel(
                "deepseek-ai/DeepSeek-V4-Flash-0731",
                base / "local_hf",
                peer_roots=[],
            )
            self.assertEqual(again, dest)


if __name__ == "__main__":
    unittest.main()
