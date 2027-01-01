"""Unit tests for mxy.agent.services.GuiLauncher dual-mode GUI and tunneling."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from typing import Any, List, Sequence

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _lib.is_dir() and str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy.agent import core, services  # GuiLauncher, SecretStore  # noqa: E402


class TestGuiLauncher(unittest.TestCase):
    """Verify Tier-0/farm target resolution, --farm/--local flags, and port 18790."""

    @staticmethod
    def _scaffold(base: Path) -> tuple[Path, Path, Path]:
        """Build synthetic nested agent_root, state/agent, and secrets base."""
        parent = base / "mc"
        agent_root = parent / "workspace" / "src" / "projects" / "agent"
        (agent_root / "services" / "gateways" / "openclaw").mkdir(parents=True)
        state_dir = parent / "state" / "agent"
        state_dir.mkdir(parents=True)
        sec_dir = base / "home" / ".config" / "mxy" / "agent"
        return agent_root, state_dir, sec_dir

    def test_resolveTarget_tier0(self) -> None:
        """Fall back to farm_profile.json control IP when profile.json is Tier-0."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, state_dir, sec_dir = self._scaffold(Path(td).resolve())
            (state_dir / "profile.json").write_text(
                json.dumps(
                    {
                        "tier": 0,
                        "nodes": [
                            {
                                "hostname": "peridot",
                                "planes": ["control"],
                                "hardware": {"ip_address": "127.0.0.1"},
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (state_dir / "farm_profile.json").write_text(
                json.dumps(
                    {
                        "tier": 2,
                        "nodes": [
                            {
                                "hostname": "control",
                                "planes": ["control", "gateway"],
                                "hardware": {"ip_address": "100.123.133.121"},
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            launcher = services.GuiLauncher(
                agent_root=agent_root,
                secrets_dir=sec_dir,
                environ={},
                hostname_fn=lambda: "peridot",
            )
            host, is_local, src = launcher.resolveTarget()
            self.assertEqual(host, "100.123.133.121")
            self.assertFalse(is_local)
            self.assertEqual(src, "state:farm_profile.json")

    def test_resolveTarget_farmScope(self) -> None:
        """Resolve control host from SecretStore secrets/farm.json on local Tier-0."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, state_dir, sec_dir = self._scaffold(Path(td).resolve())
            (state_dir / "profile.json").write_text(
                json.dumps({"tier": 0, "nodes": [{"hostname": "peridot"}]}),
                encoding="utf-8",
            )
            store = core.SecretStore(
                agent_root=agent_root, secrets_dir=sec_dir, environ={}
            )
            store.ensureDir()
            (store.secrets_dir / "farm.json").write_text(
                json.dumps({"ACTIVE_GATEWAY_HOST": "100.123.133.121"}),
                encoding="utf-8",
            )
            launcher = services.GuiLauncher(
                agent_root=agent_root,
                secrets_dir=sec_dir,
                environ={},
                hostname_fn=lambda: "peridot",
            )
            host, is_local, src = launcher.resolveTarget()
            self.assertEqual(host, "100.123.133.121")
            self.assertFalse(is_local)
            self.assertEqual(src, "secret:farm:ACTIVE_GATEWAY_HOST")

    def test_resolveTarget_flags(self) -> None:
        """Honor --local, --farm, --host overrides and reject conflicting flags."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, state_dir, sec_dir = self._scaffold(Path(td).resolve())
            (state_dir / "farm_profile.json").write_text(
                json.dumps(
                    {
                        "nodes": [
                            {
                                "hostname": "control",
                                "planes": ["control"],
                                "hardware": {"ip_address": "100.123.133.121"},
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            launcher = services.GuiLauncher(
                agent_root=agent_root,
                secrets_dir=sec_dir,
                environ={},
                hostname_fn=lambda: "peridot",
            )
            self.assertEqual(
                launcher.resolveTarget(force_local=True),
                ("127.0.0.1", True, "flag:local"),
            )
            self.assertEqual(
                launcher.resolveTarget(force_farm=True),
                ("100.123.133.121", False, "state:farm_profile.json"),
            )
            self.assertEqual(
                launcher.resolveTarget(explicit_host="100.64.0.9"),
                ("100.64.0.9", False, "flag:host"),
            )
            with self.assertRaises(ValueError):
                launcher.resolveTarget(force_farm=True, force_local=True)

    def test_ensureTunnel_fallback(self) -> None:
        """Fall back to local port 18790 when 127.0.0.1:18789 is already bound."""
        calls: List[List[str]] = []

        def fake_runner(cmd: Sequence[str], **_kw: Any) -> subprocess.CompletedProcess[str]:
            argv = [str(c) for c in cmd]
            calls.append(argv)
            return subprocess.CompletedProcess(argv, 0, "", "")

        with tempfile.TemporaryDirectory() as td:
            agent_root, _state, sec_dir = self._scaffold(Path(td).resolve())
            launcher = services.GuiLauncher(
                agent_root=agent_root,
                secrets_dir=sec_dir,
                environ={},
                script_runner=fake_runner,
                port_probe=lambda p: p == 18789,
            )
            local_port, used_fb = launcher.ensureTunnel(
                "100.123.133.121", ssh_user="metaclaw", remote_port=18789
            )
            self.assertEqual(local_port, 18790)
            self.assertTrue(used_fb)
            self.assertEqual(len(calls), 1)
            self.assertTrue("18790:127.0.0.1:18789" in calls[0])

            reuse_calls: List[List[str]] = []
            launcher2 = services.GuiLauncher(
                agent_root=agent_root,
                secrets_dir=sec_dir,
                environ={},
                script_runner=lambda c, **_k: reuse_calls.append(list(c)),
                port_probe=lambda p: p in (18789, 18790),
            )
            lp2, fb2 = launcher2.ensureTunnel("100.123.133.121", remote_port=18789)
            self.assertEqual(lp2, 18790)
            self.assertTrue(fb2)
            self.assertEqual(reuse_calls, [])

    def test_launch_local(self) -> None:
        """Read local openclaw SecretStore token without spawning SSH when --local."""
        calls: List[List[str]] = []
        opened_urls: List[str] = []

        with tempfile.TemporaryDirectory() as td:
            agent_root, _state, sec_dir = self._scaffold(Path(td).resolve())
            store = core.SecretStore(
                agent_root=agent_root, secrets_dir=sec_dir, environ={}
            )
            store.saveScope(
                agent_root / "services" / "gateways" / "openclaw",
                {"OPENCLAW_GATEWAY_TOKEN": "local-tier0-tok"},
            )
            launcher = services.GuiLauncher(
                agent_root=agent_root,
                secrets_dir=sec_dir,
                environ={},
                script_runner=lambda c, **_k: calls.append(list(c)),
                browser_opener=lambda u: opened_urls.append(u) or True,
            )
            res = launcher.launch(force_local=True, no_open=False)
            self.assertTrue(res["ok"])
            self.assertFalse(res["tunneled"])
            self.assertEqual(res["port"], 18789)
            self.assertEqual(res["url"], "http://127.0.0.1:18789/#token=local-tier0-tok")
            self.assertEqual(calls, [])
            self.assertEqual(opened_urls, [res["url"]])

    def test_launch_farm(self) -> None:
        """Tunnel remote farm token over 18790 when Tier-0 occupies 18789 locally."""
        calls: List[List[str]] = []

        def fake_runner(cmd: Sequence[str], **_kw: Any) -> subprocess.CompletedProcess[str]:
            argv = [str(c) for c in cmd]
            calls.append(argv)
            out = "farm-gw-tok-77\n" if "python3 -c" in argv[-1] else ""
            return subprocess.CompletedProcess(argv, 0, out, "")

        with tempfile.TemporaryDirectory() as td:
            agent_root, state_dir, sec_dir = self._scaffold(Path(td).resolve())
            (state_dir / "farm_profile.json").write_text(
                json.dumps(
                    {
                        "nodes": [
                            {
                                "hostname": "control",
                                "planes": ["control"],
                                "hardware": {"ip_address": "100.123.133.121"},
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            launcher = services.GuiLauncher(
                agent_root=agent_root,
                secrets_dir=sec_dir,
                environ={},
                script_runner=fake_runner,
                port_probe=lambda p: p == 18789,
            )
            res = launcher.launch(force_farm=True, no_open=True)
            self.assertTrue(res["ok"])
            self.assertTrue(res["tunneled"])
            self.assertTrue(res["fallback_port_used"])
            self.assertEqual(res["local_port"], 18790)
            self.assertEqual(res["remote_port"], 18789)
            self.assertEqual(res["url"], "http://127.0.0.1:18790/#token=farm-gw-tok-77")
            self.assertEqual(len(calls), 2)
            self.assertTrue("18790:127.0.0.1:18789" in calls[1])


if __name__ == "__main__":
    unittest.main()
