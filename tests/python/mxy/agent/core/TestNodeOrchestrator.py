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
            "proxies": (
                "proxy",
                "litellm",
                "SIMPLE_MODEL_ID=change_me_to_M[a]\nMEDIUM_MODEL_API_BASE=change_me_to_B[]\n",
            ),
            "runners": (
                "runner",
                "ollama",
                "OLLAMA_HOST=change_me_to_H[127.0.0.1]\nOLLAMA_TARGET_MODELS=change_me_to_T[]\n",
            ),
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
            agent_root=agent_root,
            secrets_dir=base / "home" / ".config" / "mxy" / "agent",
            environ={},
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
            core.NodeOrchestrator.isAmdApuLinux(
                {"os": "Linux", "gpu_detected": "No Discrete GPU"},
                cpuinfo_text="vendor_id : AuthenticAMD\nmodel name : AMD Ryzen 7",
            )
        )
        self.assertFalse(
            core.NodeOrchestrator.isAmdApuLinux(
                {"os": "Darwin", "gpu_detected": "Apple M4"},
                cpuinfo_text="",
            )
        )

    def test_isAmdApuLinux_nvidia(self) -> None:
        """Skip Vulkan APU overrides on NVIDIA and GB10 Superchip hosts."""
        self.assertFalse(
            core.NodeOrchestrator.isAmdApuLinux(
                {"os": "Linux", "gpu_detected": "NVIDIA GB10"},
                cpuinfo_text="AuthenticAMD Ryzen",
            )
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
        """Enforce Control runner, bare-metal Tailscale, and 0600 secrets."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, store = self._buildFixture(Path(td).resolve())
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
            self.assertTrue(
                (agent_root / "services" / "networks" / "tailscale" / ".metal").is_file()
            )
            self.assertEqual(
                os.readlink(agent_root / "services" / "proxy"),
                "proxies/litellm",
            )
            saved = store.loadScope(litellm_dir)
            self.assertEqual(saved["ACTIVE_PROXY_KEY"], "sk-keep")
            self.assertTrue("TIER_0_APIKEY" not in saved)
            self.assertEqual(
                saved["MEDIUM_MODEL_API_BASE"], "http://100.64.0.20:11434"
            )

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
        """Preserve authoritative shared hosts while scoping local edge tags."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, store = self._buildFixture(Path(td).resolve())
            profile = {
                "nodes": [
                    {
                        "hostname": "ctrl",
                        "hardware": {"ip_address": "100.64.0.1"},
                        "providers": {"proxy": "litellm", "collector": "telegraf"},
                    },
                    {
                        "hostname": "comp",
                        "hardware": {"ip_address": "100.64.0.2"},
                        "providers": {"runner": "ollama", "collector": "telegraf"},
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
            txt = dns_file.read_text(encoding="utf-8")
            self.assertTrue("ACTIVE_PROXY_HOST=100.64.0.1\n" in txt)
            self.assertTrue("ACTIVE_RUNNER_HOST=100.64.0.2\n" in txt)
            self.assertTrue("ACTIVE_COLLECTOR_HOST=comp\n" in txt)


if __name__ == "__main__":
    unittest.main()
