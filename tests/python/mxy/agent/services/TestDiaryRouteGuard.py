#!/usr/bin/env python3
"""Unit tests for mxy.agent.services.DiaryRouteGuard."""

import importlib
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

from mxy.agent import services  # DiaryRouteGuard  # noqa: E402


class TestDiaryRouteGuard(unittest.TestCase):
    """Verify HostPaths proxy resolution and fail-closed cloud route blocking."""

    @staticmethod
    def _scaffoldAgent(base: Path) -> tuple[Path, Path]:
        """Create synthetic METACLAW_PARENT/workspace/src/projects/agent layout."""
        parent = base / "mc_parent"
        agent_root = parent / "workspace" / "src" / "projects" / "agent"
        for sub in ("bin", "services/proxies/litellm", "lib"):
            (agent_root / sub).mkdir(parents=True, exist_ok=True)
        (agent_root.parent / "core" / "lib" / "python").mkdir(
            parents=True, exist_ok=True
        )
        return parent, agent_root

    def test_isLocalHost(self) -> None:
        """Accept loopback, RFC1918, Tailscale CGNAT, and reject public hosts."""
        cls = services.DiaryRouteGuard
        for ok in ("127.0.0.1", "localhost", "10.0.0.4", "100.64.2.9", "spark1.ts.net"):
            self.assertTrue(cls.isLocalHost(ok), ok)
        for bad in ("", "8.8.8.8", "api.openai.com", "generativelanguage.googleapis.com"):
            self.assertFalse(cls.isLocalHost(bad), bad)

    def test_isCloudModel(self) -> None:
        """Detect cloud provider model prefixes and allow local farm tiers."""
        cls = services.DiaryRouteGuard
        self.assertTrue(cls.isCloudModel("gemini/gemini-2.5-pro"))
        self.assertTrue(cls.isCloudModel("openai/gpt-4o"))
        self.assertTrue(cls.isCloudModel("anthropic/claude-3-7-sonnet"))
        self.assertFalse(cls.isCloudModel("complex-model"))
        self.assertFalse(cls.isCloudModel("deepseek-r1-tp2"))

    def test_resolveLocalProxyUrl(self) -> None:
        """Resolve local litellm-proxy URL from state/agent/.env.cluster and fail closed."""
        with tempfile.TemporaryDirectory() as td:
            parent, agent_root = self._scaffoldAgent(Path(td).resolve())
            guard = services.DiaryRouteGuard(agent_root, environ={})
            self.assertEqual(
                guard.resolveLocalProxyUrl(), "http://127.0.0.1:4000/v1"
            )
            state_dir = parent / "state" / "agent"
            state_dir.mkdir(parents=True, exist_ok=True)
            (state_dir / ".env.cluster").write_text(
                "MESH_BIND_IP=100.64.0.12\nLITELLM_PORT=4012\n",
                encoding="utf-8",
            )
            self.assertEqual(
                guard.resolveLocalProxyUrl(), "http://100.64.0.12:4012/v1"
            )
            with self.assertRaises(ValueError):
                guard.resolveLocalProxyUrl(explicit_url="https://api.openai.com/v1")

    def test_guardRoute(self) -> None:
        """Validate LAN endpoint + local model and block cloud routes unless overridden."""
        with tempfile.TemporaryDirectory() as td:
            _parent, agent_root = self._scaffoldAgent(Path(td).resolve())
            guard = services.DiaryRouteGuard(
                agent_root, environ={"MESH_BIND_IP": "100.64.0.20"}
            )
            ok = guard.guardRoute("complex-model")
            self.assertTrue(ok["ok"])
            self.assertEqual(ok["url"], "http://100.64.0.20:4000/v1")
            self.assertEqual(ok["model"], "complex-model")
            with self.assertRaises(ValueError):
                guard.guardRoute("openai/gpt-4o")
            with self.assertRaises(ValueError):
                guard.guardRoute(
                    "complex-model", explicit_url="https://api.anthropic.com/v1"
                )
            ov = guard.guardRoute(
                "openai/gpt-4o",
                explicit_url="https://api.openai.com/v1",
                allow_cloud=True,
            )
            self.assertTrue(ov["is_cloud"])
            self.assertFalse(ov["is_local"])

    def test_flow_export(self) -> None:
        """Verify lazy PackageExports unwraps DiaryRouteGuard cleanly."""
        importlib.import_module("mxy.agent.services.DiaryRouteGuard")
        self.assertTrue(isinstance(services.DiaryRouteGuard, type))


if __name__ == "__main__":
    unittest.main()
