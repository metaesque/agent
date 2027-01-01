"""Unit tests for mxy.agent.core.AgentCli subcommand dispatch and diagnostics."""

import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from typing import Any, Dict, List, Mapping, Sequence
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _lib.is_dir() and str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy.agent import core, services  # AgentCli, HarnessService  # noqa: E402

_REAL_HARNESS_SERVICE = services.HarnessService


class _FakeHarnessSvc:
    """Offline HarnessService double for AgentCli harness verb tests."""

    last_req: Dict[str, Any] = {}

    def __init__(self, agent_root: Path) -> None:
        self.agent_root = agent_root

    def listProviders(self) -> list[Dict[str, Any]]:
        return [
            {
                "id": "agy",
                "ready": True,
                "available_transports": ["acp", "print"],
                "binary_path": "/opt/homebrew/bin/agy",
            }
        ]

    def doctor(self) -> Dict[str, Any]:
        return {
            "ok": True,
            "ready_count": 1,
            "total_count": 5,
            "ready_providers": ["agy"],
            "providers": self.listProviders(),
            "farm": {"endpoint": "http://100.64.0.1:4000/v1", "has_api_key": True},
        }

    def resolveTaskRequest(
        self,
        cli_args: Mapping[str, Any],
        stdin_text: Any = None,
    ) -> Dict[str, Any]:
        """Delegate CLI task normalization to real HarnessService offline."""
        real_svc = _REAL_HARNESS_SERVICE(agent_root=self.agent_root, environ={})
        return real_svc.resolveTaskRequest(cli_args, stdin_text=stdin_text)

    def runTask(self, req: Mapping[str, Any]) -> Dict[str, Any]:
        _FakeHarnessSvc.last_req = dict(req)
        return {
            "ok": True,
            "provider": req["provider"],
            "transport": req.get("transport") or "acp",
            "output": "cli-ok",
            "exit_code": 0,
        }

    @classmethod
    def formatProvidersTable(cls, rows: Any, max_width: int = 80) -> str:
        return _REAL_HARNESS_SERVICE.formatProvidersTable(rows, max_width=max_width)

    @classmethod
    def formatDoctorText(cls, report: Any, max_width: int = 80) -> str:
        return _REAL_HARNESS_SERVICE.formatDoctorText(report, max_width=max_width)


class _FakeComparator:
    """Offline HarnessComparator double for magent harness runcmp tests."""

    last_kwargs: Dict[str, Any] = {}

    def __init__(self, harness_service: Any = None) -> None:
        self.svc = harness_service

    def listCases(self) -> list[Dict[str, Any]]:
        return [
            {
                "id": "batch_journal",
                "tier": "batch",
                "changed_files": ["canary/a.py"],
                "title": "Journal batch eval",
            }
        ]

    def runComparison(self, **kwargs: Any) -> Dict[str, Any]:
        _FakeComparator.last_kwargs = dict(kwargs)
        return {"ok": True, "case_id": kwargs["case_id"], "results": []}

    @classmethod
    def formatReportText(cls, report: Any, max_width: int = 80) -> str:
        return f"[OK] {report['case_id']}"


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

    def test_runHarness_doctor(self) -> None:
        """Emit JSON and human output for magent harness doctor."""
        with (
            tempfile.TemporaryDirectory() as td,
            mock.patch.object(services, "HarnessService", _FakeHarnessSvc),
        ):
            root = self._scaffoldAgent(Path(td).resolve())
            out_json = io.StringIO()
            cli = core.AgentCli(agent_root=root, environ={}, stream=out_json)
            self.assertEqual(cli.run(["harness", "doctor", "--json"]), 0)
            parsed = json.loads(out_json.getvalue())
            self.assertTrue(parsed["ok"])
            self.assertEqual(parsed["ready_providers"], ["agy"])

            out_txt = io.StringIO()
            cli2 = core.AgentCli(agent_root=root, environ={}, stream=out_txt)
            self.assertEqual(cli2.run(["harness", "doctor"]), 0)
            self.assertTrue("[OK] Meta(Agent) Harness Doctor" in out_txt.getvalue())

    def test_runHarness_list(self) -> None:
        """Render <= 80-col provider table and JSON array for harness list."""
        with (
            tempfile.TemporaryDirectory() as td,
            mock.patch.object(services, "HarnessService", _FakeHarnessSvc),
        ):
            root = self._scaffoldAgent(Path(td).resolve())
            out_tbl = io.StringIO()
            cli = core.AgentCli(agent_root=root, environ={}, stream=out_tbl)
            self.assertEqual(cli.run(["harness", "list"]), 0)
            for line in out_tbl.getvalue().splitlines():
                self.assertLessEqual(len(line), 80, line)

            out_json = io.StringIO()
            cli2 = core.AgentCli(agent_root=root, environ={}, stream=out_json)
            self.assertEqual(cli2.run(["harness", "list", "--json"]), 0)
            rows = json.loads(out_json.getvalue())
            self.assertEqual(rows[0]["id"], "agy")

    def test_runHarness_run(self) -> None:
        """Dispatch magent harness run flags and emit JSON or stdout text."""
        with (
            tempfile.TemporaryDirectory() as td,
            mock.patch.object(services, "HarnessService", _FakeHarnessSvc),
        ):
            root = self._scaffoldAgent(Path(td).resolve())
            out = io.StringIO()
            cli = core.AgentCli(agent_root=root, environ={}, stream=out)
            rc = cli.run(
                [
                    "harness",
                    "run",
                    "--provider",
                    "local_farm",
                    "--transport",
                    "openai_http",
                    "--prompt",
                    "Ping",
                    "--quiet",
                    "--verify",
                    "--changed-file",
                    "core/a.py",
                    "--json",
                ]
            )
            self.assertEqual(rc, 0)
            pay = json.loads(out.getvalue())
            self.assertEqual(pay["output"], "cli-ok")
            self.assertEqual(_FakeHarnessSvc.last_req["provider"], "local_farm")
            self.assertFalse(_FakeHarnessSvc.last_req["stream"])
            self.assertTrue(_FakeHarnessSvc.last_req["verify"])
            self.assertEqual(_FakeHarnessSvc.last_req["changed_files"], ["core/a.py"])

    def test_runHarness_runcmp(self) -> None:
        """Dispatch magent harness runcmp --list-cases, --skip-missing, and JSON."""
        with (
            tempfile.TemporaryDirectory() as td,
            mock.patch.object(services, "HarnessService", _FakeHarnessSvc),
            mock.patch.object(services, "HarnessComparator", _FakeComparator),
        ):
            root = self._scaffoldAgent(Path(td).resolve())
            out_ls = io.StringIO()
            cli = core.AgentCli(agent_root=root, environ={}, stream=out_ls)
            self.assertEqual(cli.run(["harness", "runcmp", "--list-cases"]), 0)
            self.assertTrue("batch_journal" in out_ls.getvalue())

            out_cmp = io.StringIO()
            cli2 = core.AgentCli(agent_root=root, environ={}, stream=out_cmp)
            rc = cli2.run(
                [
                    "harness",
                    "runcmp",
                    "--case",
                    "batch_journal",
                    "--skip-missing",
                    "--json",
                ]
            )
            self.assertEqual(rc, 0)
            self.assertEqual(
                json.loads(out_cmp.getvalue())["case_id"], "batch_journal"
            )
            self.assertTrue(_FakeComparator.last_kwargs.get("skip_missing"))

    def test_runGui_tunnel(self) -> None:
        """Fetch token via SSH, open loopback tunnel, and emit Control UI URL."""
        calls: List[List[str]] = []

        def fake_runner(cmd: Sequence[str], **_kw: Any) -> subprocess.CompletedProcess[str]:
            argv = [str(c) for c in cmd]
            calls.append(argv)
            out = "gw-remote-tok-42\n" if "python3 -c" in argv[-1] else ""
            return subprocess.CompletedProcess(argv, 0, out, "")

        with (
            tempfile.TemporaryDirectory() as td,
            mock.patch.object(services.GuiLauncher, "isLoopbackOpen", return_value=False),
        ):
            root = self._scaffoldAgent(Path(td).resolve())
            out = io.StringIO()
            cli = core.AgentCli(
                agent_root=root,
                environ={},
                stream=out,
                script_runner=fake_runner,
            )
            rc = cli.run(
                ["gui", "--host", "100.64.0.9", "--port", "18789", "--no-open", "--json"]
            )
            self.assertEqual(rc, 0)
            payload = json.loads(out.getvalue())
            self.assertTrue(payload["tunneled"])
            self.assertEqual(
                payload["url"], "http://127.0.0.1:18789/#token=gw-remote-tok-42"
            )
            self.assertEqual(len(calls), 2)
            self.assertTrue("-fN" in calls[1])

    def test_runGui_farm(self) -> None:
        """Honor --farm with farm_profile.json and port 18790 tunnel fallback."""
        calls: List[List[str]] = []

        def fake_runner(cmd: Sequence[str], **_kw: Any) -> subprocess.CompletedProcess[str]:
            argv = [str(c) for c in cmd]
            calls.append(argv)
            out = "gw-farm-tok-99\n" if "python3 -c" in argv[-1] else ""
            return subprocess.CompletedProcess(argv, 0, out, "")

        with (
            tempfile.TemporaryDirectory() as td,
            mock.patch.object(
                services.GuiLauncher,
                "isLoopbackOpen",
                side_effect=lambda p: p == 18789,
            ),
        ):
            base = Path(td).resolve()
            root = self._scaffoldAgent(base)
            state_dir = base / "mc" / "state" / "agent"
            state_dir.mkdir(parents=True)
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
            out = io.StringIO()
            cli = core.AgentCli(
                agent_root=root,
                environ={},
                stream=out,
                script_runner=fake_runner,
            )
            rc = cli.run(["gui", "--farm", "--no-open", "--json"])
            self.assertEqual(rc, 0)
            payload = json.loads(out.getvalue())
            self.assertEqual(payload["host"], "100.123.133.121")
            self.assertEqual(payload["port"], 18790)
            self.assertTrue(payload["fallback_port_used"])
            self.assertEqual(
                payload["url"], "http://127.0.0.1:18790/#token=gw-farm-tok-99"
            )
            self.assertTrue("18790:127.0.0.1:18789" in calls[1])

    def test_runGui_local(self) -> None:
        """Honor --local by reading local SecretStore token without SSH."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            root = self._scaffoldAgent(base)
            gw_dir = root / "services" / "gateways" / "openclaw"
            gw_dir.mkdir(parents=True)
            sec_base = base / "sec"
            store = core.SecretStore(
                agent_root=root, secrets_dir=sec_base, environ={}
            )
            store.saveScope(gw_dir, {"OPENCLAW_GATEWAY_TOKEN": "local-tok-5"})
            out = io.StringIO()
            cli = core.AgentCli(
                agent_root=root,
                environ={"METACLAW_SECRETS_DIR": str(sec_base)},
                stream=out,
            )
            rc = cli.run(["gui", "--local", "--no-open", "--json"])
            self.assertEqual(rc, 0)
            payload = json.loads(out.getvalue())
            self.assertFalse(payload["tunneled"])
            self.assertEqual(payload["host"], "127.0.0.1")
            self.assertEqual(
                payload["url"], "http://127.0.0.1:18789/#token=local-tok-5"
            )


if __name__ == "__main__":
    unittest.main()
