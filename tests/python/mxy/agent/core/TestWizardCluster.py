"""Unit tests for agent/bin/wizard_cluster.py node ordering and SSH command."""

import importlib.util
from pathlib import Path
import unittest
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[5]
SCRIPT_PATH = PROJECT_ROOT / "bin" / "wizard_cluster.py"


def _loadWizardModule() -> Any:
    """Load wizard_cluster.py directly without mutating sys.argv."""
    spec = importlib.util.spec_from_file_location("_wizard_cluster", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestWizardCluster(unittest.TestCase):
    """Verify worker-before-head vLLM ordering, parser, and accept-new SSH argv."""

    def test_orderWizardNodes_implicit(self) -> None:
        """Boot implicit worker spark2 before rank-0 head spark1 preserving others."""
        mod = _loadWizardModule()
        nodes = [
            {"hostname": "control", "providers": {"runner": "ollama"}},
            {"hostname": "compute", "providers": {"runner": "comfyui"}},
            {"hostname": "spark1", "providers": {"runner": "vllm"}},
            {"hostname": "spark2", "providers": {"runner": "vllm"}},
        ]
        ordered = [n["hostname"] for n in mod.orderWizardNodes(nodes)]
        self.assertEqual(ordered, ["control", "compute", "spark2", "spark1"])

    def test_orderWizardNodes_explicit(self) -> None:
        """Honor explicit vllm_node_rank and headless flags across 3 vLLM nodes."""
        mod = _loadWizardModule()
        nodes = [
            {"hostname": "spark1", "providers": {"runner": "runners/vllm"}, "vllm_node_rank": 0},
            {"hostname": "control", "providers": {"runner": "ollama"}},
            {"hostname": "spark3", "providers": {"runner": "runners/vllm"}, "vllm_node_rank": 2},
            {"hostname": "spark2", "providers": {"runner": "runners/vllm"}, "headless": True, "vllm_node_rank": 1},
        ]
        ordered = [n["hostname"] for n in mod.orderWizardNodes(nodes)]
        self.assertEqual(ordered, ["spark2", "control", "spark3", "spark1"])

    def test_orderWizardNodes_single(self) -> None:
        """Leave single-vLLM and non-vLLM topologies in their original order."""
        mod = _loadWizardModule()
        nodes = [
            {"hostname": "control", "providers": {"runner": "ollama"}},
            {"hostname": "spark1", "providers": {"runner": "vllm"}},
        ]
        ordered = [n["hostname"] for n in mod.orderWizardNodes(nodes)]
        self.assertEqual(ordered, ["control", "spark1"])

    def test_buildSshCmd(self) -> None:
        """Enforce StrictHostKeyChecking=accept-new and explicit key in SSH argv."""
        mod = _loadWizardModule()
        cmd = mod.buildSshCmd("/tmp/k", "metaclaw", "100.64.0.2", "make wizard-batch")
        self.assertEqual(cmd[0], "ssh")
        self.assertTrue("StrictHostKeyChecking=accept-new" in cmd)
        self.assertEqual(cmd[-2], "metaclaw@100.64.0.2")
        self.assertEqual(cmd[-1], "make wizard-batch")

    def test_buildParser(self) -> None:
        """Parse optional --profile override cleanly without CWD dependencies."""
        mod = _loadWizardModule()
        parsed = mod.buildParser().parse_args(["--profile", "/tmp/p.json"])
        self.assertEqual(parsed.profile, "/tmp/p.json")


if __name__ == "__main__":
    unittest.main()
