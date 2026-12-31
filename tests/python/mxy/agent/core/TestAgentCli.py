"""Unit tests for mxy.agent.core.AgentCli subcommand dispatch and diagnostics."""

import io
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

from mxy.agent import core, services  # AgentCli, HarnessService  # noqa: E402


class _FakeHarnessSvc:
    """Offline HarnessService double for AgentCli harness verb tests."""

    def __init__(self, agent_root: Path) -> None:
        self.agent_root = agent_root

    def doctor(self) -> dict[str, Any]:
        return {"ok": True, "ready_providers": ["agy"], "providers": []}

    def listProviders(self) -> list[dict[str, Any]]:
        return [{"id": "agy", "ready": True, "available_transports": ["print"]}]

    @staticmethod
    def formatDoctorText(_report: dict[str, Any], max_width: int = 80) -> str:
        return "[OK] Meta(Agent) Harness Doctor"

    @staticmethod
    def formatProvidersTable(_rows: list[dict[str, Any]], max_width: int = 80) -> str:
        return "PROVIDER  STATE"

    @staticmethod
    def resolveTaskRequest(cli_args: dict[str, Any]) -> dict[str, Any]:
        return {"provider": cli_args.get("provider") or "agy", "prompt": cli_args.get("prompt") or ""}

    @staticmethod
    def runTask(req: dict[str, Any]) -> dict[str, Any]:
        return {"ok": True, "provider": req["provider"], "output": "done"}


class TestAgentCli(unittest.TestCase):
    """Verify doctor, topology, harness, and subprocess script dispatch."""

    @staticmethod
    def _scaffoldAgent(base: Path) -> Path:
        """Create synthetic nested agent_root with taxonomy files and bin stub."""
        parent = base / "mc"
        agent_root = parent / "workspace" / "src" / "projects" / "agent"
        (agent_root / "bin").mkdir(parents=True)
        (agent_root / "services").mkdir(parents=True)
        (agent_root / "project.json").write_text('{"name":"agent"}\n', encoding="utf-8")
        (agent_root / ".planes.json").write_text("{}\n", encoding="utf-8")
        (agent_root / ".tiers.json").write_text("{}\n", encoding="utf-8")
        (agent_root / "bin" / "cluster_status.py").write_text("print('ok')\n", encoding="utf-8")
        return agent_root

    def test_buildParser(self) -> None:
        """Include conduits and core subcommands in top-level help output."""
        help_txt = core.AgentCli.buildParser().format_help()
        self.assertTrue("conduits" in help_txt)
        self.assertTrue("harness" in help_txt)
        self.assertTrue("doctor" in help_txt)

    def test_collectDoctorReport(self) -> None:
        """Verify all four structural checks pass on a scaffolded agent root."""
        with tempfile.TemporaryDirectory() as td:
            root = self._scaffoldAgent(Path(td).resolve())
            cli = core.AgentCli(agent_root=root, environ={})
            rep = cli.collectDoctorReport()
            self.assertTrue(rep["ok"])
            self.assertTrue(rep["nested_in_projects"])
            self.assertEqual(rep["agent_root"], str(root))

    def test_runDoctor_json(self) -> None:
        """Emit parseable JSON diagnostics and exit 0 on valid agent root."""
        with tempfile.TemporaryDirectory() as td:
            root = self._scaffoldAgent(Path(td).resolve())
            out = io.StringIO()
            cli = core.AgentCli(agent_root=root, environ={}, stream=out)
            rc = cli.run(["doctor", "--json"])
            self.assertEqual(rc, 0)
            payload = json.loads(out.getvalue())
            self.assertTrue(payload["ok"])

    def test_dispatchScript_subprocess(self) -> None:
        """Run sibling bin script via subprocess without mutating sys.argv."""
        seen: List[List[str]] = []

        def fake_run(cmd: Sequence[str], **_kw: Any) -> subprocess.CompletedProcess[str]:
            seen.append([str(c) for c in cmd])
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with tempfile.TemporaryDirectory() as td:
            root = self._scaffoldAgent(Path(td).resolve())
            orig_argv = sys.argv[:]
            cli = core.AgentCli(
                agent_root=root,
                environ={},
                script_runner=fake_run,
                python_exe="/usr/bin/python3",
            )
            rc = cli.run(["status", "--verbose"])
            self.assertEqual(rc, 0)
            self.assertEqual(sys.argv, orig_argv)
            self.assertEqual(
                seen[0],
                ["/usr/bin/python3", str(root / "bin" / "cluster_status.py"), "--verbose"],
            )

    def test_dispatchScript_missing(self) -> None:
        """Return exit code 1 when the target bin script is absent."""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td).resolve() / "empty_agent"
            root.mkdir(parents=True)
            err = io.StringIO()
            cli = core.AgentCli(agent_root=root, environ={}, err_stream=err)
            rc = cli.dispatchScript("status", [])
            self.assertEqual(rc, 1)
            self.assertTrue("Missing CLI target" in err.getvalue())

    def test_run_unknown(self) -> None:
        """Return exit code 2 and write diagnostic error on unknown subcommand."""
        with tempfile.TemporaryDirectory() as td:
            err = io.StringIO()
            cli = core.AgentCli(agent_root=Path(td).resolve(), environ={}, err_stream=err)
            rc = cli.run(["nonexistent-verb"])
            self.assertEqual(rc, 2)
            self.assertTrue("Unknown magent subcommand" in err.getvalue())

    def test_run_rootOverride(self) -> None:
        """Honor leading --agent-root override before dispatching doctor."""
        with tempfile.TemporaryDirectory() as td:
            root = self._scaffoldAgent(Path(td).resolve())
            out = io.StringIO()
            cli = core.AgentCli(agent_root=Path(td).resolve(), environ={}, stream=out)
            rc = cli.run(["--agent-root", str(root), "doctor", "--json"])
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(out.getvalue())["agent_root"], str(root))

    def test_runHarness_verbs(self) -> None:
        """Dispatch harness doctor, list, and run through services.HarnessService."""
        orig_cls = services.HarnessService
        services.HarnessService = _FakeHarnessSvc  # type: ignore[misc]
        try:
            with tempfile.TemporaryDirectory() as td:
                root = self._scaffoldAgent(Path(td).resolve())
                out_doc = io.StringIO()
                cli = core.AgentCli(agent_root=root, environ={}, stream=out_doc)
                self.assertEqual(cli.run(["harness", "doctor", "--json"]), 0)
                self.assertTrue(json.loads(out_doc.getvalue())["ok"])

                out_run = io.StringIO()
                cli2 = core.AgentCli(agent_root=root, environ={}, stream=out_run)
                self.assertEqual(
                    cli2.run(["harness", "run", "--provider", "agy", "--prompt", "hi"]), 0
                )
                self.assertEqual(out_run.getvalue().strip(), "done")
        finally:
            services.HarnessService = orig_cls  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
