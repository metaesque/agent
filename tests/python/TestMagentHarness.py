"""Unit tests for agent/bin/magent.py harness doctor, list, and run verbs."""

import contextlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest
from typing import Any, Dict, Mapping
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _lib.is_dir() and str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy.agent import services  # HarnessService  # noqa: E402

_REAL_HARNESS_SERVICE = services.HarnessService


def _loadMagentModule() -> Any:
    """Load agent/bin/magent.py as an isolated module without executing main."""
    magent_path = PROJECT_ROOT / "bin" / "magent.py"
    spec = importlib.util.spec_from_file_location("_test_magent_harness", magent_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _MockHarnessService:
    """Deterministic HarnessService double for magent CLI verb tests."""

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
        real_svc = _REAL_HARNESS_SERVICE(
            agent_root=self.agent_root, environ={}
        )
        return real_svc.resolveTaskRequest(cli_args, stdin_text=stdin_text)

    def runTask(self, request: Mapping[str, Any]) -> Dict[str, Any]:
        _MockHarnessService.last_req = dict(request)
        return {
            "ok": True,
            "provider": request["provider"],
            "transport": request.get("transport") or "acp",
            "output": "cli-ok",
            "exit_code": 0,
        }

    @classmethod
    def formatProvidersTable(cls, rows: Any, max_width: int = 80) -> str:
        return _REAL_HARNESS_SERVICE.formatProvidersTable(rows, max_width=max_width)

    @classmethod
    def formatDoctorText(cls, report: Any, max_width: int = 80) -> str:
        return _REAL_HARNESS_SERVICE.formatDoctorText(report, max_width=max_width)


class TestMagentHarness(unittest.TestCase):
    """Verify magent harness doctor, list, run, and help output offline."""

    def test_runHarness_doctor(self) -> None:
        """Emit JSON and <= 80-col human output for magent harness doctor."""
        mod = _loadMagentModule()
        with mock.patch.object(services, "HarnessService", _MockHarnessService):
            buf_json = io.StringIO()
            with contextlib.redirect_stdout(buf_json):
                rc = mod.runCli(["harness", "doctor", "--json"])
            self.assertEqual(rc, 0)
            parsed = json.loads(buf_json.getvalue())
            self.assertTrue(parsed["ok"])
            self.assertEqual(parsed["ready_providers"], ["agy"])

            buf_txt = io.StringIO()
            with contextlib.redirect_stdout(buf_txt):
                rc2 = mod.runCli(["harness", "doctor"])
            self.assertEqual(rc2, 0)
            self.assertTrue("[OK] Meta(Agent) Harness Doctor" in buf_txt.getvalue())

    def test_runHarness_list(self) -> None:
        """Render provider table and JSON array for magent harness list."""
        mod = _loadMagentModule()
        with mock.patch.object(services, "HarnessService", _MockHarnessService):
            buf_tbl = io.StringIO()
            with contextlib.redirect_stdout(buf_tbl):
                rc = mod.runCli(["harness", "list"])
            self.assertEqual(rc, 0)
            for line in buf_tbl.getvalue().splitlines():
                self.assertLessEqual(len(line), 80, line)

            buf_json = io.StringIO()
            with contextlib.redirect_stdout(buf_json):
                rc2 = mod.runCli(["harness", "list", "--json"])
            self.assertEqual(rc2, 0)
            rows = json.loads(buf_json.getvalue())
            self.assertEqual(rows[0]["id"], "agy")

    def test_runHarness_run(self) -> None:
        """Dispatch magent harness run arguments and emit JSON or stdout text."""
        mod = _loadMagentModule()
        with mock.patch.object(services, "HarnessService", _MockHarnessService):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = mod.runCli(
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
            pay = json.loads(buf.getvalue())
            self.assertEqual(pay["output"], "cli-ok")
            self.assertEqual(_MockHarnessService.last_req["provider"], "local_farm")
            self.assertFalse(_MockHarnessService.last_req["stream"])
            self.assertTrue(_MockHarnessService.last_req["verify"])
            self.assertEqual(_MockHarnessService.last_req["changed_files"], ["core/a.py"])

    def test_runHarness_runcmp(self) -> None:
        """Dispatch magent harness runcmp --list-cases and comparison JSON."""
        mod = _loadMagentModule()

        class _MockComparator:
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
                return {"ok": True, "case_id": kwargs["case_id"], "results": []}

            @classmethod
            def formatReportText(cls, report: Any, max_width: int = 80) -> str:
                return f"[OK] {report['case_id']}"

        with (
            mock.patch.object(services, "HarnessService", _MockHarnessService),
            mock.patch.object(services, "HarnessComparator", _MockComparator),
        ):
            buf_ls = io.StringIO()
            with contextlib.redirect_stdout(buf_ls):
                rc_ls = mod.runCli(["harness", "runcmp", "--list-cases"])
            self.assertEqual(rc_ls, 0)
            self.assertTrue("batch_journal" in buf_ls.getvalue())

            buf_cmp = io.StringIO()
            with contextlib.redirect_stdout(buf_cmp):
                rc_cmp = mod.runCli(
                    ["harness", "runcmp", "--case", "batch_journal", "--json"]
                )
            self.assertEqual(rc_cmp, 0)
            self.assertEqual(
                json.loads(buf_cmp.getvalue())["case_id"], "batch_journal"
            )


if __name__ == "__main__":
    unittest.main()
