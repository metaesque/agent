"""Unit tests for mxy.agent.core.FarmEnvBootstrapper dry-run and apply flows."""

import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import List, Sequence
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[5]
PROJECTS_ROOT = PROJECT_ROOT.parent
for _lib in (
    PROJECT_ROOT / "lib" / "python",
    PROJECTS_ROOT / "core" / "lib" / "python",
):
    if _lib.is_dir() and str(_lib) not in sys.path:
        sys.path.insert(0, str(_lib))

from mxy.agent import core  # FarmEnvBootstrapper  # noqa: E402


class TestFarmEnvBootstrapper(unittest.TestCase):
    """Verifies OpenSSH bootstrap scripts, ~/.bashrc migration, and parity."""

    @staticmethod
    def _scaffoldCluster(base: Path) -> tuple[Path, Path]:
        """Create synthetic nested agent root and 2-node cluster profile.json."""
        parent = base / "umbrella"
        agent_root = parent / "workspace" / "src" / "projects" / "agent"
        for sub in ("bin", "services", "lib"):
            (agent_root / sub).mkdir(parents=True, exist_ok=True)
        profile = {
            "nodes": [
                {
                    "hostname": "control",
                    "ssh_user": "wmh",
                    "hardware": {"ip_address": "100.64.0.1"},
                },
                {
                    "hostname": "spark1",
                    "ssh_user": "wmh",
                    "hardware": {"ip_address": "100.64.0.2"},
                },
            ]
        }
        prof_path = parent / "state" / "agent" / "profile.json"
        prof_path.parent.mkdir(parents=True, exist_ok=True)
        prof_path.write_text(json.dumps(profile, indent=2), encoding="utf-8")
        return agent_root, prof_path

    def test_resolveSshKey(self) -> None:
        """Resolve ~/.ssh/id_ed25519_metaesque when present and None otherwise."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, _ = self._scaffoldCluster(base)
            fake_home = base / "home"
            boot = core.FarmEnvBootstrapper(
                agent_root=agent_root, home_dir=fake_home, environ={}
            )
            self.assertIsNone(boot.resolveSshKey())
            key_file = fake_home / ".ssh" / "id_ed25519_metaesque"
            key_file.parent.mkdir(parents=True)
            key_file.write_text("KEY", encoding="utf-8")
            self.assertEqual(boot.resolveSshKey(), str(key_file))

    def test_filterNodes(self) -> None:
        """Filter cluster nodes by short hostname case-insensitively."""
        nodes = [
            {"hostname": "control.ts.net"},
            {"hostname": "spark1"},
            {"hostname": "spark2"},
        ]
        filtered = core.FarmEnvBootstrapper.filterNodes(
            nodes, selected=["CONTROL", "spark2"]
        )
        self.assertEqual([n["hostname"] for n in filtered], ["control.ts.net", "spark2"])
        self.assertEqual(len(core.FarmEnvBootstrapper.filterNodes(nodes, None)), 3)

    def test_buildRemoteScript_dryRun(self) -> None:
        """Audit uv, ~/.bashrc legacy lines, and backup without mutating."""
        script = core.FarmEnvBootstrapper.buildRemoteScript("spark1", apply=False)
        self.assertTrue("command -v uv" in script)
        self.assertTrue(".bashrc.pre-mxy" in script)
        self.assertTrue("source bin/.venv/bin/activate" in script)
        self.assertTrue("MXY_BOOT|" in script)
        self.assertFalse("astral.sh/uv/install.sh" in script)
        self.assertFalse("make -C" in script)

    def test_buildRemoteScript_apply(self) -> None:
        """Install uv, back up ~/.bashrc, rewrite init.sh, and run headless check."""
        script = core.FarmEnvBootstrapper.buildRemoteScript("spark1", apply=True)
        self.assertTrue("astral.sh/uv/install.sh" in script)
        self.assertTrue('cp -p "$RC" "$BAK"' in script)
        self.assertTrue("config/init.sh" in script)
        self.assertTrue('make -C "$METAXY_ROOT" install-env' in script)
        self.assertTrue("install_workspace_env.py" in script)
        self.assertTrue("--no-node-check" in script)
        self.assertTrue('mv "$TMP_RC" "$RC"' in script)

    def test_buildRemoteScript_legacy(self) -> None:
        """Export MXY_AUTO_ACTIVATE=1 and strip legacy metaxy_env.sh lines."""
        dry_s = core.FarmEnvBootstrapper.buildRemoteScript("control", False)
        apply_s = core.FarmEnvBootstrapper.buildRemoteScript("control", True)
        self.assertTrue("config/shell/metaxy_env.sh" in dry_s)
        self.assertTrue("export MXY_AUTO_ACTIVATE=1" in dry_s)
        self.assertTrue("config/shell/metaxy_env.sh" in apply_s)
        self.assertTrue("export MXY_AUTO_ACTIVATE=1" in apply_s)

    def test_parseTelemetry(self) -> None:
        """Extract MXY_BOOT structured fields while ignoring prior log lines."""
        raw = (
            "installing uv...\n"
            "MXY_BOOT|spark1|installed|migrated|created|ok|applied\n"
        )
        rec = core.FarmEnvBootstrapper.parseTelemetry("spark1", raw)
        self.assertIsNotNone(rec)
        assert rec is not None
        self.assertEqual(rec["node"], "spark1")
        self.assertEqual(rec["uv"], "installed")
        self.assertEqual(rec["bashrc"], "migrated")
        self.assertEqual(rec["backup"], "created")
        self.assertEqual(rec["env"], "ok")
        self.assertEqual(rec["action"], "applied")

    def test_bootstrapCluster_dryRun(self) -> None:
        """Execute dry-run over local sh and accept-new OpenSSH cleanly."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, prof_path = self._scaffoldCluster(base)
            calls: List[List[str]] = []

            def fake_run(
                cmd: Sequence[str], _timeout: int
            ) -> subprocess.CompletedProcess[str]:
                argv = list(cmd)
                calls.append(argv)
                if argv[0] == "sh":
                    out = "MXY_BOOT|control|present|managed|exists|ready|dry_run\n"
                else:
                    out = "MXY_BOOT|spark1|missing|has_legacy|would_bak|ready|dry_run\n"
                return subprocess.CompletedProcess(argv, 0, out, "")

            buf = io.StringIO()
            boot = core.FarmEnvBootstrapper(
                agent_root=agent_root,
                hostname="control",
                home_dir=base / "home",
                environ={"USER": "wmh"},
                runner=fake_run,
                stream=buf,
            )
            res = boot.bootstrapCluster(profile_path=prof_path, apply=False)
            self.assertTrue(res["ok"])
            ssh_call = next(c for c in calls if c[0] == "ssh")
            self.assertTrue("StrictHostKeyChecking=accept-new" in ssh_call)
            self.assertFalse("StrictHostKeyChecking=no" in ssh_call)
            rendered = buf.getvalue()
            self.assertTrue("DRY_OK" in rendered)
            self.assertTrue("[OK] Farm environment bootstrap (dry-run)" in rendered)

    def test_bootstrapCluster_apply(self) -> None:
        """Execute apply mode across nodes and fail closed on make_err."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, prof_path = self._scaffoldCluster(base)

            def fake_run(
                cmd: Sequence[str], _timeout: int
            ) -> subprocess.CompletedProcess[str]:
                argv = list(cmd)
                if argv[0] == "sh":
                    out = "MXY_BOOT|control|present|migrated|exists|ok|applied\n"
                else:
                    out = "MXY_BOOT|spark1|installed|migrated|created|make_err|err\n"
                return subprocess.CompletedProcess(argv, 0, out, "")

            buf = io.StringIO()
            boot = core.FarmEnvBootstrapper(
                agent_root=agent_root,
                hostname="control",
                home_dir=base / "home",
                environ={"USER": "wmh"},
                runner=fake_run,
                stream=buf,
            )
            res = boot.bootstrapCluster(profile_path=prof_path, apply=True)
            self.assertFalse(res["ok"])
            rendered = buf.getvalue()
            self.assertTrue("APPLIED" in rendered)
            self.assertTrue("APPLY_ERR" in rendered)

    def test_bootstrapCluster_sshfail(self) -> None:
        """Fail closed with SSH_ERR when a remote host is unreachable."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, prof_path = self._scaffoldCluster(base)

            def fake_run(
                cmd: Sequence[str], _timeout: int
            ) -> subprocess.CompletedProcess[str]:
                argv = list(cmd)
                if argv[0] == "ssh":
                    return subprocess.CompletedProcess(argv, 255, "", "No route")
                out = "MXY_BOOT|control|present|managed|exists|ready|dry_run\n"
                return subprocess.CompletedProcess(argv, 0, out, "")

            buf = io.StringIO()
            boot = core.FarmEnvBootstrapper(
                agent_root=agent_root,
                hostname="control",
                home_dir=base / "home",
                environ={"USER": "wmh"},
                runner=fake_run,
                stream=buf,
            )
            res = boot.bootstrapCluster(profile_path=prof_path, apply=False)
            self.assertFalse(res["ok"])
            self.assertTrue("SSH_ERR" in buf.getvalue())

    def test_renderSummaryTable(self) -> None:
        """Keep rendered TextTable header and divider aligned to 80 columns."""
        report = {
            "ok": True,
            "apply": True,
            "errors": [],
            "rows": [
                {
                    "node": "spark1",
                    "uv": "installed",
                    "bashrc": "migrated",
                    "backup": "created",
                    "env": "ok",
                    "state": "APPLIED",
                }
            ],
        }
        rendered = core.FarmEnvBootstrapper.renderSummaryTable(
            report, title="Bootstrap"
        )
        lines = rendered.splitlines()
        self.assertEqual(lines[0], "Bootstrap")
        self.assertEqual(len(lines[2]), 80)


if __name__ == "__main__":
    unittest.main()
