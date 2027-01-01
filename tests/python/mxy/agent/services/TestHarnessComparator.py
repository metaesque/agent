"""Unit tests for mxy.agent.services.HarnessComparator."""

import datetime
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from typing import Any, Dict, List, Mapping, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _lib.is_dir() and str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy.agent import services  # HarnessComparator  # noqa: E402


class _FakeEvalHarnessService:
    """Offline HarnessService double mutating contender clones deterministically."""

    def __init__(
        self,
        projects_root: Path,
        state_dir: Path,
        provider_rows: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        self.projects_root = projects_root
        self.agent_root = projects_root / "agent"
        self.environ = {"METACLAW_STATE": str(state_dir.parent)}
        self._provider_rows = provider_rows
        self.seen_providers: List[str] = []

    def listProviders(self) -> List[Dict[str, Any]]:
        """Return synthetic provider readiness rows for preflight checks."""
        if self._provider_rows is not None:
            return list(self._provider_rows)
        return [
            {"id": "local_farm", "ready": True, "reason": "Ready"},
            {"id": "agy", "ready": True, "reason": "Installed"},
        ]

    def runTask(self, request: Mapping[str, Any]) -> Dict[str, Any]:
        """Mutate contender clone files deterministically for eval testing."""
        self.seen_providers.append(str(request["provider"]))
        clone_dir = Path(str(request["cwd"]))
        probe_py = clone_dir / "lib" / "python" / "mxy" / "canary" / "CanaryProbe.py"
        test_py = (
            clone_dir / "tests" / "python" / "mxy" / "canary" / "TestCanaryProbe.py"
        )
        if request["provider"] == "local_farm":
            probe_py.write_text(
                '"""Canary probe."""\n\n'
                "class CanaryProbe:\n"
                '    """Probe class."""\n\n'
                "    def formatBanner(self, tag: str = 'ready') -> str:\n"
                '        """Return formatted banner."""\n'
                "        return f'canary:{tag}'\n",
                encoding="utf-8",
            )
            test_py.write_text(
                '"""Probe tests."""\n\n'
                "import unittest\n"
                "from mxy.canary.CanaryProbe import CanaryProbe\n\n"
                "class TestCanaryProbe(unittest.TestCase):\n"
                '    """Test suite."""\n\n'
                "    def test_formatBanner(self) -> None:\n"
                '        """Verify banner output."""\n'
                "        self.assertEqual(CanaryProbe().formatBanner(), 'canary:ready')\n",
                encoding="utf-8",
            )
            return {
                "ok": True,
                "duration_ms": 41200,
                "parsed_json": {"usage": {"total_token_count": 14200}},
            }

        probe_py.write_text(
            '"""Canary probe."""\n\n'
            "class CanaryProbe:\n"
            '    """Probe class."""\n\n'
            "    def formatBanner(self, tag: str = 'ready') -> str:\n"
            '        """Return wrong prefix caught by held-out contract."""\n'
            "        return f'wrong:{tag}'\n",
            encoding="utf-8",
        )
        return {
            "ok": True,
            "duration_ms": 28500,
            "parsed_json": {"usage": {"total_tokens": 19800}},
        }


class TestHarnessComparator(unittest.TestCase):
    """Verify contender specs, isolated clones, held-out contracts, and ledger."""

    @staticmethod
    def _buildWorkspace(base: Path) -> tuple[Path, Path]:
        """Scaffold minimal projects_root with core, agent, and canary evals."""
        projects_root = base / "workspace" / "src" / "projects"
        state_agent = base / "state" / "agent"
        (projects_root / "agent").mkdir(parents=True)
        (projects_root / "core" / "lib" / "python").mkdir(parents=True)
        (projects_root / ".Makefile.inherit").write_text("# mk\n", encoding="utf-8")
        (projects_root / "AGENTS.md").write_text("# rules\n", encoding="utf-8")

        canary_dir = projects_root / "canary"
        (canary_dir / "lib" / "python" / "mxy" / "canary").mkdir(parents=True)
        (canary_dir / "tests" / "python" / "mxy" / "canary").mkdir(parents=True)
        (
            canary_dir / "lib" / "python" / "mxy" / "canary" / "CanaryProbe.py"
        ).write_text(
            '"""Baseline."""\n\nclass CanaryProbe:\n    """Base."""\n',
            encoding="utf-8",
        )
        (
            canary_dir / "tests" / "python" / "mxy" / "canary" / "TestCanaryProbe.py"
        ).write_text(
            '"""Tests."""\n\nimport unittest\n\n'
            "class TestCanaryProbe(unittest.TestCase):\n"
            '    """Suite."""\n\n'
            "    def test_base(self) -> None:\n"
            '        """Pass."""\n'
            "        self.assertTrue(True)\n",
            encoding="utf-8",
        )
        ev_dir = canary_dir / "data" / "evals" / "micro_banner"
        ev_dir.mkdir(parents=True)
        (ev_dir / "case.json").write_text(
            json.dumps(
                {
                    "id": "micro_banner",
                    "tier": "micro",
                    "title": "Banner smoke test",
                    "changed_files": [
                        "canary/lib/python/mxy/canary/CanaryProbe.py",
                        "canary/tests/python/mxy/canary/TestCanaryProbe.py",
                    ],
                }
            ),
            encoding="utf-8",
        )
        (ev_dir / "prompt.md").write_text("Implement formatBanner.\n", encoding="utf-8")
        (ev_dir / "contract.py").write_text(
            "from mxy.canary.CanaryProbe import CanaryProbe\n"
            "assert CanaryProbe().formatBanner('x') == 'canary:x'\n",
            encoding="utf-8",
        )
        return projects_root, state_agent

    def test_parseContenderSpec(self) -> None:
        """Parse provider, model, effort, and default fast ReAct contenders."""
        cls = services.HarnessComparator
        self.assertEqual(
            cls.DEFAULT_CONTENDERS, ("local_farm:medium-model", "agy@medium")
        )
        farm = cls.parseContenderSpec("spark=local_farm:complex-model", index=1)
        self.assertEqual(farm["label"], "spark")
        self.assertEqual(farm["provider"], "local_farm")
        self.assertEqual(farm["transport"], "openai_http")
        self.assertEqual(farm["model"], "complex-model")

        agy = cls.parseContenderSpec("agy@high", index=2)
        self.assertEqual(agy["provider"], "agy")
        self.assertEqual(agy["transport"], "print")
        self.assertEqual(agy["effort"], "high")
        self.assertEqual(agy["mode"], "auto")

    def test_stageSandbox_stripsContract(self) -> None:
        """Strip held-out contract.py from contender clone and leave source clean."""
        with tempfile.TemporaryDirectory() as td:
            projects_root, state_agent = self._buildWorkspace(Path(td).resolve())
            fake_svc = _FakeEvalHarnessService(projects_root, state_agent)
            cmp_runner = services.HarnessComparator(
                harness_service=fake_svc  # type: ignore[arg-type]
            )
            cases = cmp_runner.listCases()
            self.assertEqual(len(cases), 1)
            self.assertTrue(cases[0]["has_contract"])

            sb = state_agent / "evals" / "sb1"
            clone = cmp_runner.stageSandbox(sb)
            self.assertTrue((sb / ".Makefile.inherit").is_file())
            self.assertTrue((sb / "core").is_symlink())
            self.assertFalse((sb / ".venv").exists())
            self.assertFalse(
                (clone / "data" / "evals" / "micro_banner" / "contract.py").exists()
            )

    def test_stageSandbox_venv(self) -> None:
        """Symlink PROJECTS_ROOT/.venv into sandbox_root when present on host."""
        with tempfile.TemporaryDirectory() as td:
            projects_root, state_agent = self._buildWorkspace(Path(td).resolve())
            venv_dir = projects_root / ".venv"
            (venv_dir / "bin").mkdir(parents=True)
            fake_svc = _FakeEvalHarnessService(projects_root, state_agent)
            cmp_runner = services.HarnessComparator(
                harness_service=fake_svc  # type: ignore[arg-type]
            )
            sb = state_agent / "evals" / "sb_venv"
            cmp_runner.stageSandbox(sb)
            self.assertTrue((sb / ".venv").is_symlink())
            self.assertEqual((sb / ".venv").resolve(), venv_dir.resolve())

    def test_runComparison_heldOutGate(self) -> None:
        """Pass compliant contender, fail reward-hacked contender, and keep clones."""
        with tempfile.TemporaryDirectory() as td:
            projects_root, state_agent = self._buildWorkspace(Path(td).resolve())
            fake_svc = _FakeEvalHarnessService(projects_root, state_agent)
            fixed_now = datetime.datetime(
                2026, 12, 30, 23, 0, tzinfo=datetime.timezone.utc
            )
            cmp_runner = services.HarnessComparator(
                harness_service=fake_svc,  # type: ignore[arg-type]
                now_fn=lambda: fixed_now,
            )
            report = cmp_runner.runComparison(
                case_id="micro_banner",
                contenders=["local_farm:complex-model", "agy@medium"],
                stream=False,
            )
            self.assertFalse(report["ok"])
            r_farm, r_agy = report["results"]
            self.assertTrue(r_farm["ok"], r_farm.get("error"))
            self.assertEqual(r_farm["tokens"], 14200)
            self.assertFalse(r_agy["ok"])
            self.assertTrue(r_agy["evaluation"]["unit_ok"], r_agy.get("error"))
            self.assertFalse(r_agy["evaluation"]["contract_ok"])
            self.assertTrue(Path(r_farm["clone_dir"]).is_dir())
            self.assertTrue(Path(report["ledger_path"]).is_file())

            base_probe = (
                projects_root
                / "canary"
                / "lib"
                / "python"
                / "mxy"
                / "canary"
                / "CanaryProbe.py"
            ).read_text(encoding="utf-8")
            self.assertFalse("formatBanner" in base_probe)

            tbl = cmp_runner.formatComparisonTable(report["results"], max_width=80)
            for line in tbl.splitlines():
                self.assertLessEqual(len(line), 80, line)

    def test_runComparison_preflight(self) -> None:
        """Emit preflight warning to stderr when a requested contender is MISS."""
        with tempfile.TemporaryDirectory() as td:
            projects_root, state_agent = self._buildWorkspace(Path(td).resolve())
            rows = [
                {"id": "local_farm", "ready": True, "reason": "Ready"},
                {"id": "agy", "ready": False, "reason": "Binary not on PATH (agy)"},
            ]
            fake_svc = _FakeEvalHarnessService(
                projects_root, state_agent, provider_rows=rows
            )
            err_buf = io.StringIO()
            cmp_runner = services.HarnessComparator(
                harness_service=fake_svc,  # type: ignore[arg-type]
                err_stream=err_buf,
            )
            report = cmp_runner.runComparison(
                case_id="micro_banner",
                contenders=["local_farm:medium-model", "agy@medium"],
                stream=False,
                skip_missing=False,
            )
            self.assertEqual(len(report["warnings"]), 1)
            self.assertTrue("agy@medium" in err_buf.getvalue())
            self.assertTrue("Binary not on PATH" in err_buf.getvalue())
            self.assertEqual(report["skipped_contenders"], [])
            self.assertEqual(fake_svc.seen_providers, ["local_farm", "agy"])

    def test_runComparison_skipMissing(self) -> None:
        """Skip MISS contenders when skip_missing=True and raise if zero remain."""
        with tempfile.TemporaryDirectory() as td:
            projects_root, state_agent = self._buildWorkspace(Path(td).resolve())
            rows = [
                {"id": "local_farm", "ready": True, "reason": "Ready"},
                {"id": "agy", "ready": False, "reason": "Binary not on PATH (agy)"},
            ]
            fake_svc = _FakeEvalHarnessService(
                projects_root, state_agent, provider_rows=rows
            )
            err_buf = io.StringIO()
            cmp_runner = services.HarnessComparator(
                harness_service=fake_svc,  # type: ignore[arg-type]
                err_stream=err_buf,
            )
            report = cmp_runner.runComparison(
                case_id="micro_banner",
                contenders=["local_farm:medium-model", "agy@medium"],
                stream=False,
                skip_missing=True,
            )
            self.assertTrue(report["ok"])
            self.assertEqual(report["skipped_contenders"], ["agy@medium"])
            self.assertEqual(fake_svc.seen_providers, ["local_farm"])

            all_miss = _FakeEvalHarnessService(
                projects_root,
                state_agent,
                provider_rows=[
                    {"id": "local_farm", "ready": False, "reason": "Unconfigured"},
                    {"id": "agy", "ready": False, "reason": "Missing"},
                ],
            )
            cmp_miss = services.HarnessComparator(
                harness_service=all_miss,  # type: ignore[arg-type]
                err_stream=io.StringIO(),
            )
            with self.assertRaises(ValueError):
                cmp_miss.runComparison(
                    case_id="micro_banner",
                    contenders=["local_farm:medium-model", "agy@medium"],
                    stream=False,
                    skip_missing=True,
                )

    def test_evaluateClone_isolation(self) -> None:
        """Discover PEP 420 namespace tests and isolate clones from live .pth paths."""
        with tempfile.TemporaryDirectory() as td:
            projects_root, state_agent = self._buildWorkspace(Path(td).resolve())
            fake_svc = _FakeEvalHarnessService(projects_root, state_agent)
            cmp_runner = services.HarnessComparator(
                harness_service=fake_svc  # type: ignore[arg-type]
            )
            case = cmp_runner.loadCase("micro_banner")
            sb = state_agent / "evals" / "iso_check"
            clone = cmp_runner.stageSandbox(sb)
            self.assertFalse((clone / "tests" / "python" / "__init__.py").exists())
            fake_svc.runTask({"provider": "local_farm", "cwd": str(clone)})
            verdict = cmp_runner.evaluateClone(sb, case)
            self.assertTrue(verdict["ok"], verdict.get("errors"))
            self.assertTrue(verdict["unit_ok"])
            self.assertTrue(verdict["contract_ok"])


if __name__ == "__main__":
    unittest.main()
