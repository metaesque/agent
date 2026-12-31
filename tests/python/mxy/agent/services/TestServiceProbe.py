"""Unit tests for mxy.agent.services.ServiceProbe Docker and bare-metal probes."""

"""Unit tests for mxy.agent.services.ServiceProbe Docker and bare-metal probes."""

import json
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

    def test_resolveLogPath_plural(self) -> None:
        """Resolve irregular and invariant plural uids from .service.json."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            root = base / "workspace" / "src" / "projects" / "agent"
            for uids, uid, prov in (
                ("proxies", "proxy", "litellm"),
                ("ci", "ci", "drone"),
            ):
                s_dir = root / "services" / uids
                (s_dir / prov).mkdir(parents=True)
                (s_dir / ".service.json").write_text(
                    json.dumps({"uid": uid, "uids": uids}), encoding="utf-8"
                )
            proxy_probe = services.ServiceProbe(
                "proxy", "litellm", is_dockerized=False, agent_root=root, environ={}
            )
            ci_probe = services.ServiceProbe(
                "ci", "drone", is_dockerized=False, agent_root=root, environ={}
            )
            state_svcs = base / "state" / "agent" / "services"
            self.assertEqual(
                proxy_probe.resolveLogPath(),
                state_svcs / "proxies" / "litellm" / "litellm.log",
            )
            self.assertEqual(
                ci_probe.resolvePidPath(),
                state_svcs / "ci" / "drone" / ".drone.pid",
            )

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

    def test_flow_runner_models(self) -> None:
        """Verify provider models:: targets and top-level services/runner delegation."""
        root_mk = (PROJECT_ROOT / "Makefile").read_text(encoding="utf-8")
        svc_mk = (PROJECT_ROOT / "services" / ".Makefile.service").read_text(encoding="utf-8")
        ollama_dir = PROJECT_ROOT / "services" / "runners" / "ollama"
        vllm_dir = PROJECT_ROOT / "services" / "runners" / "vllm"
        ollama_mk = (ollama_dir / "Makefile").read_text(encoding="utf-8")
        vllm_mk = (vllm_dir / "Makefile").read_text(encoding="utf-8")

        for needle, buf, label in (
            ("-C services/runner models", root_mk, "agent/Makefile"),
            ("No active LLM runner assigned to $$(hostname).", root_mk, "agent/Makefile"),
            ("models::", svc_mk, "services/.Makefile.service"),
            ("models::", ollama_mk, "ollama/Makefile"),
            ("SERVICE_ENV_FILE", ollama_mk, "ollama/Makefile"),
            ("TERM=dumb", ollama_mk, "ollama/Makefile"),
            ("models::", vllm_mk, "vllm/Makefile"),
            ("TERM=dumb", vllm_mk, "vllm/Makefile"),
        ):
            self.assertTrue(
                needle in buf,
                f"Missing {needle!r} in {label} ({len(buf)}B, head={buf[:120]!r})",
            )
        for banned in ("127.0.0.1:11434", "-C services/runners/ollama models"):
            self.assertFalse(
                banned in root_mk,
                f"Unexpected {banned!r} in agent/Makefile ({len(root_mk)}B)",
            )

        make_bin = next(
            (p for p in ("/usr/bin/make", "/opt/homebrew/bin/gmake", "/bin/make") if Path(p).is_file()),
            None,
        )
        if make_bin is not None:
            for prov_dir in (ollama_dir, vllm_dir):
                dry = subprocess.run(
                    [make_bin, "-n", "--no-print-directory", "-C", str(prov_dir), "models"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(dry.returncode, 0, dry.stderr[:200])
            with tempfile.TemporaryDirectory() as td:
                stub = Path(td).resolve()
                (stub / "Makefile").write_text(
                    f"SERVICE_NAME = stub-runner\nFRAMEWORK_ROOT := {PROJECT_ROOT}\n"
                    "include $(FRAMEWORK_ROOT)/services/.Makefile.service\n",
                    encoding="utf-8",
                )
                res = subprocess.run(
                    [
                        make_bin, "--no-print-directory", "-C", str(stub),
                        f"AGENT_STATE_DIR={stub / 'state'}", "models",
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(res.returncode, 0, res.stderr[:200])

    def test_flow_makeGuards(self) -> None:
        """Verify passive Make guards, fail-fast calls, and AUTO_PASSWORD templates."""
        root_mk = (PROJECT_ROOT / "Makefile").read_text(encoding="utf-8")
        svc_mk = (PROJECT_ROOT / "services" / ".Makefile.service").read_text(
            encoding="utf-8"
        )
        crawl_tpl = (
            PROJECT_ROOT / "services" / "fetchers" / "crawl4ai" / ".env.template"
        ).read_text(encoding="utf-8")
        searx_tpl = (
            PROJECT_ROOT / "services" / "searchers" / "searxng" / ".env.template"
        ).read_text(encoding="utf-8")

        passive_line = next(
            (ln for ln in svc_mk.splitlines() if ln.startswith("PASSIVE_SERVICE_GOALS")),
            "",
        )
        for goal in (
            "help",
            "check-status",
            "post-check-status",
            "wait-healthy",
            "verify_service",
            "docs",
        ):
            self.assertTrue(
                goal in passive_line,
                f"Missing {goal!r} in PASSIVE_SERVICE_GOALS ({passive_line[:120]!r})",
            )
        self.assertTrue(
            "status-local" in root_mk,
            f"Missing 'status-local' in agent/Makefile ({len(root_mk)}B)",
        )
        for banned in (
            "-C $$REAL_DIR apply || true",
            "-C $$REAL_DIR wait-healthy || true",
            "-C $$REAL_DIR check-status || true",
        ):
            self.assertFalse(
                banned in root_mk,
                f"Unexpected error swallowing {banned!r} in agent/Makefile ({len(root_mk)}B)",
            )
        self.assertTrue(
            "CRAWL4AI_API_TOKEN=change_me_to_AUTO_PASSWORD" in crawl_tpl,
            f"Missing AUTO_PASSWORD in crawl4ai template ({len(crawl_tpl)}B)",
        )
        self.assertTrue(
            "SEARXNG_SECRET_KEY=change_me_to_AUTO_PASSWORD" in searx_tpl,
            f"Missing AUTO_PASSWORD in searxng template ({len(searx_tpl)}B)",
        )


if __name__ == "__main__":
    unittest.main()
