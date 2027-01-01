"""Unit tests for mxy.agent.taxonomy.ClusterPlanner plane and matrix rules."""

import importlib.util
import json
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

from mxy.agent import taxonomy  # ClusterPlanner, ServiceCatalog  # noqa: E402


class TestClusterPlanner(unittest.TestCase):
    """Verifies plane eviction, compute routing, GB10 vLLM, and topology CLI."""

    @staticmethod
    def _scaffoldPlanner(base: Path) -> taxonomy.ClusterPlanner:
        """Create synthetic planes and matrix-enabled service definitions."""
        root = base / "agent"
        (root / "services" / "runners").mkdir(parents=True)
        (root / "services" / "proxies").mkdir(parents=True)
        (root / ".planes.json").write_text(
            json.dumps(
                {
                    "control": {
                        "uid": "control",
                        "services": ["gateway", "proxy", "runner"],
                    },
                    "compute": {
                        "uid": "compute",
                        "services": ["runner", "diffusion-runner"],
                    },
                }
            ),
            encoding="utf-8",
        )
        (root / "services" / "proxies" / ".service.json").write_text(
            json.dumps(
                {
                    "uid": "proxy",
                    "uids": "proxies",
                    "matrix": {
                        "tier-2": {
                            "Linux": {
                                "cost,safety,resources": {
                                    "uid": "bifrost",
                                    "metal": False,
                                }
                            }
                        }
                    },
                }
            ),
            encoding="utf-8",
        )
        cat = taxonomy.ServiceCatalog(agent_root=root, environ={})
        return taxonomy.ClusterPlanner(catalog=cat)

    def test_updateCluster_eviction(self) -> None:
        """Evict singleton control plane from older node while keeping compute."""
        with tempfile.TemporaryDirectory() as td:
            planner = self._scaffoldPlanner(Path(td).resolve())
            profile = {
                "nodes": [
                    {
                        "hostname": "old_ctrl",
                        "tier": 2,
                        "planes": ["control", "compute"],
                        "hardware": {"os": "Linux"},
                    }
                ]
            }
            updated = planner.updateCluster(
                profile,
                current_hostname="new_ctrl",
                tier=2,
                planes=["control", "compute"],
                hardware_info={"os": "Linux"},
                require_wan=False,
                is_headless=True,
                order_prefs=["cost", "safety", "resources"],
            )
            by_host = {n["hostname"]: n for n in updated["nodes"]}
            self.assertEqual(by_host["old_ctrl"]["planes"], ["compute"])
            self.assertEqual(
                by_host["new_ctrl"]["planes"], ["control", "compute"]
            )

    def test_updateCluster_routing(self) -> None:
        """Preserve local runner on control while routing compute workloads."""
        with tempfile.TemporaryDirectory() as td:
            planner = self._scaffoldPlanner(Path(td).resolve())
            profile = {
                "nodes": [
                    {
                        "hostname": "compute",
                        "tier": 2,
                        "planes": ["compute"],
                        "hardware": {"os": "Linux"},
                    },
                    {
                        "hostname": "spark1",
                        "tier": 2,
                        "planes": ["compute"],
                        "hardware": {"os": "Linux"},
                    },
                ]
            }
            updated = planner.updateCluster(
                profile,
                current_hostname="control",
                tier=2,
                planes=["control"],
                hardware_info={"os": "Linux"},
                require_wan=True,
                is_headless=True,
                order_prefs=["cost", "safety", "resources"],
                service_routing={
                    "runner": ["compute", "spark1"],
                    "diffusion-runner": ["compute"],
                },
            )
            by_host = {n["hostname"]: n for n in updated["nodes"]}
            self.assertIn("runner", by_host["control"]["providers"])
            self.assertIn("diffusion-runner", by_host["compute"]["providers"])
            self.assertNotIn("diffusion-runner", by_host["spark1"]["providers"])

    def test_updateCluster_matrix(self) -> None:
        """Select matrix provider override when tier, OS, and order match."""
        with tempfile.TemporaryDirectory() as td:
            planner = self._scaffoldPlanner(Path(td).resolve())
            updated = planner.updateCluster(
                {"nodes": []},
                current_hostname="control",
                tier=2,
                planes=["control"],
                hardware_info={"os": "Linux"},
                require_wan=False,
                is_headless=False,
                order_prefs=["cost", "safety", "resources"],
            )
            node = updated["nodes"][0]
            self.assertEqual(node["providers"]["proxy"]["uid"], "bifrost")
            self.assertEqual(node["providers"]["runner"]["uid"], "ollama")
            self.assertTrue(node["providers"]["runner"]["metal"])

    def test_updateCluster_lifeline(self) -> None:
        """Force bare-metal Tailscale lifeline on headless WAN nodes."""
        with tempfile.TemporaryDirectory() as td:
            planner = self._scaffoldPlanner(Path(td).resolve())
            updated = planner.updateCluster(
                {"nodes": []},
                current_hostname="spark1",
                tier=2,
                planes=["compute"],
                hardware_info={"os": "Linux"},
                require_wan=True,
                is_headless=True,
                order_prefs=["cost", "safety", "resources"],
            )
            net_spec = updated["nodes"][0]["providers"]["network"]
            self.assertEqual(net_spec["uid"], "tailscale")
            self.assertTrue(net_spec["metal"])

    def test_updateCluster_stringtier(self) -> None:
        """Support string tier codes such as 3A without str-vs-int TypeError."""
        with tempfile.TemporaryDirectory() as td:
            planner = self._scaffoldPlanner(Path(td).resolve())
            updated = planner.updateCluster(
                {"nodes": []},
                current_hostname="peridot",
                tier="3A",
                planes=["control"],
                hardware_info={"os": "Darwin"},
                require_wan=False,
                is_headless=False,
                order_prefs=["cost", "safety", "resources"],
            )
            providers = updated["nodes"][0]["providers"]
            self.assertIn("collector", providers)

    def test_updateCluster_sandbox(self) -> None:
        """Default Tier 2 Linux sandbox to docker-dood and Tier 3E to gvisor."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve() / "sb_agent"
            (root / "services" / "sandboxes").mkdir(parents=True)
            (root / ".planes.json").write_text(
                json.dumps({"execution": {"uid": "execution", "services": ["sandbox"]}}),
                encoding="utf-8",
            )
            (root / "services" / "sandboxes" / ".service.json").write_text(
                json.dumps({"uid": "sandbox", "uids": "sandboxes"}),
                encoding="utf-8",
            )
            planner = taxonomy.ClusterPlanner(
                catalog=taxonomy.ServiceCatalog(agent_root=root, environ={})
            )
            t2 = planner.updateCluster(
                {"nodes": []},
                current_hostname="control",
                tier=2,
                planes=["execution"],
                hardware_info={"os": "Linux"},
                require_wan=False,
                is_headless=True,
                order_prefs=["cost", "safety", "resources"],
            )
            self.assertEqual(
                t2["nodes"][0]["providers"]["sandbox"]["uid"], "docker-dood"
            )
            t3e = planner.updateCluster(
                {"nodes": []},
                current_hostname="control",
                tier="3E",
                planes=["execution"],
                hardware_info={"os": "Linux"},
                require_wan=False,
                is_headless=True,
                order_prefs=["cost", "safety", "resources"],
            )
            self.assertEqual(
                t3e["nodes"][0]["providers"]["sandbox"]["uid"], "gvisor"
            )

    def test_isSparkGb10(self) -> None:
        """Detect Linux NVIDIA GB10 hosts while excluding AMD APUs and macOS."""
        cls = taxonomy.ClusterPlanner
        self.assertTrue(cls.isSparkGb10({"os": "Linux", "gpu_detected": "NVIDIA GB10"}))
        self.assertFalse(
            cls.isSparkGb10(
                {"os": "Linux", "gpu_detected": "AMD Ryzen AI Max+ APU (Strix Halo)"}
            )
        )
        self.assertFalse(cls.isSparkGb10({"os": "Darwin", "gpu_detected": "Apple M4"}))

    def test_reconcileProfile(self) -> None:
        """Assign bare-metal Ollama on Strix Halo and containerized vLLM on Sparks."""
        with tempfile.TemporaryDirectory() as td:
            planner = self._scaffoldPlanner(Path(td).resolve())
            profile = {
                "routing_strategy": "pass_through",
                "service_routing": {
                    "runner": ["compute"],
                    "diffusion-runner": ["compute"],
                },
                "nodes": [
                    {
                        "hostname": "control",
                        "tier": 2,
                        "planes": ["control"],
                        "hardware": {"os": "Linux", "gpu_detected": "No Discrete GPU"},
                    },
                    {
                        "hostname": "compute",
                        "tier": 2,
                        "planes": ["compute"],
                        "hardware": {
                            "os": "Linux",
                            "gpu_detected": "AMD Ryzen AI Max+ APU (Strix Halo)",
                        },
                    },
                    {
                        "hostname": "spark1",
                        "tier": 2,
                        "planes": ["compute"],
                        "hardware": {"os": "Linux", "gpu_detected": "NVIDIA GB10"},
                    },
                    {
                        "hostname": "spark2",
                        "tier": 2,
                        "planes": ["compute"],
                        "hardware": {"os": "Linux", "gpu_detected": "NVIDIA GB10"},
                    },
                ],
            }
            updated = planner.reconcileProfile(
                profile,
                routing_strategy="lexical_predictive",
                service_routing={"runner": ["compute", "spark1", "spark2"]},
            )
            by_host = {n["hostname"]: n for n in updated["nodes"]}
            self.assertEqual(updated["routing_strategy"], "lexical_predictive")
            self.assertEqual(
                by_host["control"]["providers"]["runner"],
                {"uid": "ollama", "metal": True},
            )
            self.assertEqual(
                by_host["compute"]["providers"]["runner"],
                {"uid": "ollama", "metal": True},
            )
            self.assertEqual(
                by_host["spark1"]["providers"]["runner"],
                {"uid": "vllm", "metal": False},
            )
            self.assertEqual(
                by_host["spark2"]["providers"]["runner"],
                {"uid": "vllm", "metal": False},
            )
            self.assertNotIn("diffusion-runner", by_host["spark1"]["providers"])

    def test_flow_magentTopology(self) -> None:
        """Verify magent topology CLI and vLLM runner service contract."""
        vllm_dir = PROJECT_ROOT / "services" / "runners" / "vllm"
        mk_txt = (vllm_dir / "Makefile").read_text(encoding="utf-8")
        dc_txt = (vllm_dir / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertTrue("SERVICE_NAME = vllm-runner" in mk_txt)
        self.assertTrue('entrypoint: ["/bin/bash", "-lc"]' in dc_txt)

        magent_path = PROJECT_ROOT / "bin" / "magent.py"
        spec = importlib.util.spec_from_file_location("_magent_cli", magent_path)
        assert spec is not None and spec.loader is not None
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        with tempfile.TemporaryDirectory() as td:
            prof_file = Path(td).resolve() / "profile.json"
            prof_file.write_text(
                json.dumps(
                    {
                        "routing_strategy": "pass_through",
                        "service_routing": {"runner": ["compute"]},
                        "nodes": [
                            {
                                "hostname": "control",
                                "tier": 2,
                                "planes": ["control"],
                                "hardware": {"os": "Linux"},
                            },
                            {
                                "hostname": "compute",
                                "tier": 2,
                                "planes": ["compute"],
                                "hardware": {
                                    "os": "Linux",
                                    "gpu_detected": "AMD Ryzen AI Max+ APU",
                                },
                            },
                            {
                                "hostname": "spark1",
                                "tier": 2,
                                "planes": ["compute"],
                                "hardware": {
                                    "os": "Linux",
                                    "gpu_detected": "NVIDIA GB10",
                                },
                            },
                            {
                                "hostname": "spark2",
                                "tier": 2,
                                "planes": ["compute"],
                                "hardware": {
                                    "os": "Linux",
                                    "gpu_detected": "NVIDIA GB10",
                                },
                            },
                        ],
                    }
                ),
                encoding="utf-8",
            )
            rc = mod.runCli(
                [
                    "--agent-root",
                    str(PROJECT_ROOT),
                    "topology",
                    "--runners",
                    "compute,spark1,spark2",
                    "--routing-strategy",
                    "lexical_predictive",
                    "--profile",
                    str(prof_file),
                    "--json",
                ]
            )
            self.assertEqual(rc, 0)
            reloaded = json.loads(prof_file.read_text(encoding="utf-8"))
            by_host = {n["hostname"]: n for n in reloaded["nodes"]}
            self.assertEqual(
                by_host["spark1"]["providers"]["runner"]["uid"], "vllm"
            )
            self.assertEqual(
                by_host["compute"]["providers"]["runner"]["uid"], "ollama"
            )


if __name__ == "__main__":
    unittest.main()
