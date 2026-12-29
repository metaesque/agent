"""Unit tests for mxy.agent.services.ServiceProbe Docker and bare-metal probes."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Sequence
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _lib.is_dir() and str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy.agent import services  # ServiceProbe  # noqa: E402


class TestServiceProbe(unittest.TestCase):
    """Verifies Docker container and bare-metal status and log inspection."""

    def test_fromProviderSpec_metal(self) -> None:
        """Map metal=True provider entries to non-dockerized ServiceProbes."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            probe = services.ServiceProbe.fromProviderSpec(
                "runner", {"uid": "ollama", "metal": True}, agent_root=root
            )
            self.assertFalse(probe.is_dockerized)
            self.assertEqual(probe.container_name, "ollama-runner")
            docker_probe = services.ServiceProbe.fromProviderSpec(
                "proxy", "litellm", agent_root=root
            )
            self.assertTrue(docker_probe.is_dockerized)

    def test_resolveLogPath(self) -> None:
        """Prefer state/agent bare-metal log path with legacy in-tree fallback."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            root = base / "workspace" / "src" / "projects" / "agent"
            prov = root / "services" / "runners" / "ollama"
            prov.mkdir(parents=True)
            probe = services.ServiceProbe(
                "runner",
                "ollama",
                is_dockerized=False,
                agent_root=root,
                environ={},
            )
            state_log = (
                base
                / "state"
                / "agent"
                / "services"
                / "runners"
                / "ollama"
                / "ollama.log"
            )
            self.assertEqual(probe.resolveLogPath(), state_log)

            leg_log = prov / "ollama.log"
            leg_log.write_text("legacy\n", encoding="utf-8")
            self.assertEqual(probe.resolveLogPath(), leg_log)

            state_log.parent.mkdir(parents=True, exist_ok=True)
            state_log.write_text("evacuated\n", encoding="utf-8")
            self.assertEqual(probe.resolveLogPath(), state_log)

    def test_resolvePidPath(self) -> None:
        """Resolve state/agent/.ollama.pid and detect live PID without explicit path."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            root = base / "workspace" / "src" / "projects" / "agent"
            (root / "services" / "runners" / "ollama").mkdir(parents=True)
            state_pid = (
                base
                / "state"
                / "agent"
                / "services"
                / "runners"
                / "ollama"
                / ".ollama.pid"
            )
            state_pid.parent.mkdir(parents=True, exist_ok=True)
            state_pid.write_text(f"{os.getpid()}\n", encoding="utf-8")
            probe = services.ServiceProbe(
                "runner",
                "ollama",
                is_dockerized=False,
                agent_root=root,
                environ={},
                runner=lambda cmd: subprocess.CompletedProcess(list(cmd), 1, "", ""),
            )
            self.assertEqual(probe.resolvePidPath(), state_pid)
            self.assertEqual(probe.status(), "running")

    def test_status_docker(self) -> None:
        """Return lowercase container state from docker inspect or unknown."""

        def fake_ok(cmd: Sequence[str]) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(list(cmd), 0, "running\n", "")

        def fake_err(cmd: Sequence[str]) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(list(cmd), 1, "", "missing")

        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            ok_probe = services.ServiceProbe(
                "proxy", "litellm", agent_root=root, runner=fake_ok
            )
            err_probe = services.ServiceProbe(
                "proxy", "litellm", agent_root=root, runner=fake_err
            )
            self.assertEqual(ok_probe.status(), "running")
            self.assertEqual(err_probe.status(), "unknown")

    def test_status_metal(self) -> None:
        """Check live PID files and pgrep exit codes for bare-metal services."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            pid_file = root / "ollama.pid"
            pid_file.write_text(f"{os.getpid()}\n", encoding="utf-8")
            live_probe = services.ServiceProbe(
                "runner",
                "ollama",
                is_dockerized=False,
                agent_root=root,
                pid_path=pid_file,
                runner=lambda cmd: subprocess.CompletedProcess(list(cmd), 1, "", ""),
            )
            self.assertEqual(live_probe.status(), "running")

            stopped_probe = services.ServiceProbe(
                "runner",
                "ollama",
                is_dockerized=False,
                agent_root=root,
                runner=lambda cmd: subprocess.CompletedProcess(list(cmd), 1, "", ""),
            )
            self.assertEqual(stopped_probe.status(), "stopped")

    def test_isRunning(self) -> None:
        """Return True strictly when status resolves to running."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            probe = services.ServiceProbe(
                "gateway",
                "openclaw",
                agent_root=root,
                runner=lambda cmd: subprocess.CompletedProcess(
                    list(cmd), 0, "running\n", ""
                ),
            )
            self.assertTrue(probe.isRunning())

    def test_logs_docker(self) -> None:
        """Combine stdout and stderr from docker logs and surface failures."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            probe = services.ServiceProbe(
                "proxy",
                "litellm",
                agent_root=root,
                runner=lambda cmd: subprocess.CompletedProcess(
                    list(cmd), 0, "line1\n", "warn1\n"
                ),
            )
            self.assertEqual(probe.logs(tail=10), "line1\nwarn1\n")

            fail_probe = services.ServiceProbe(
                "proxy",
                "litellm",
                agent_root=root,
                runner=lambda cmd: subprocess.CompletedProcess(
                    list(cmd), 1, "", "No such container"
                ),
            )
            self.assertTrue("Error retrieving Docker logs" in fail_probe.logs())

    def test_logs_metal(self) -> None:
        """Tail trailing N lines from bare-metal log files on disk."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve()
            log_file = root / "ollama.log"
            log_file.write_text("l1\nl2\nl3\nl4\n", encoding="utf-8")
            probe = services.ServiceProbe(
                "runner",
                "ollama",
                is_dockerized=False,
                agent_root=root,
                log_path=log_file,
            )
            self.assertEqual(probe.logs(tail=2), "l3\nl4\n")


if __name__ == "__main__":
    unittest.main()
