"""Unit tests for mxy.agent.taxonomy.ClusterPlanner plane and matrix rules."""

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
    """Verifies plane eviction, compute routing, matrix overrides, and lifelines."""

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


if __name__ == "__main__":
    unittest.main()
