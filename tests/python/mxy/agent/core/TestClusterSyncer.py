"""Unit tests for mxy.agent.core.ClusterSyncer fast-forward and SHA parity."""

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

from mxy.agent import core  # ClusterSyncer  # noqa: E402

SHA_WS = "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2"
SHA_MXY = "f6ce007111111111111111111111111111111111"
SHA_AGT = "6276f92222222222222222222222222222222222"
SHA_OLD = "50c77c7333333333333333333333333333333333"


class TestClusterSyncer(unittest.TestCase):
    """Verifies tracked vs untracked pulls, SHA parity, and fail-closed exits."""

    @staticmethod
    def _scaffoldCluster(base: Path) -> tuple[Path, Path]:
        """Create synthetic nested agent root, config dir, and 2-node profile."""
        parent = base / "umbrella"
        agent_root = parent / "workspace" / "src" / "projects" / "agent"
        for sub in ("bin", "services", "lib"):
            (agent_root / sub).mkdir(parents=True, exist_ok=True)
        (parent / "local").mkdir(parents=True, exist_ok=True)
        profile = {
            "nodes": [
                {
                    "hostname": "control",
                    "ssh_user": "wmh",
                    "hardware": {"ip_address": "100.64.0.1"},
                },
                {
                    "hostname": "compute",
                    "ssh_user": "wmh",
                    "hardware": {"ip_address": "100.64.0.2"},
                },
            ]
        }
        prof_path = agent_root / "profile.json"
        prof_path.write_text(json.dumps(profile, indent=2), encoding="utf-8")
        return agent_root, prof_path

    @staticmethod
    def _syncLines(
        ws_line: str,
        mxy_sha: str = SHA_MXY,
        agt_sha: str = SHA_AGT,
        agt_dirty: int = 0,
        agt_untrk: int = 0,
        agt_act: str = "ok",
    ) -> str:
        """Build synthetic MXY_SYNC stdout payload for three repositories."""
        return "\n".join(
            [
                ws_line,
                f"MXY_SYNC|metaxy|main|{mxy_sha}|{mxy_sha}|0|0|ok",
                f"MXY_SYNC|agent|main|{agt_sha}|{agt_sha}|{agt_dirty}|{agt_untrk}|{agt_act}",
            ]
        ) + "\n"

    def test_resolveSshKey(self) -> None:
        """Resolve ~/.ssh/id_ed25519_metaesque when present and None otherwise."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, _ = self._scaffoldCluster(base)
            fake_home = base / "home"
            syncer = core.ClusterSyncer(
                agent_root=agent_root, home_dir=fake_home, environ={}
            )
            self.assertIsNone(syncer.resolveSshKey())
            key_file = fake_home / ".ssh" / "id_ed25519_metaesque"
            key_file.parent.mkdir(parents=True)
            key_file.write_text("PRIVATE", encoding="utf-8")
            self.assertEqual(syncer.resolveSshKey(), str(key_file))

    def test_loadProfile_state(self) -> None:
        """Prefer evacuated state/agent/profile.json with legacy fallback."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, leg_prof = self._scaffoldCluster(base)
            syncer = core.ClusterSyncer(
                agent_root=agent_root, home_dir=base / "home", environ={}
            )
            self.assertEqual(len(syncer.loadProfile()["nodes"]), 2)

            state_prof = base / "umbrella" / "state" / "agent" / "profile.json"
            state_prof.parent.mkdir(parents=True, exist_ok=True)
            state_prof.write_text(
                json.dumps(
                    {
                        "nodes": [
                            {
                                "hostname": "control",
                                "hardware": {"ip_address": "100.64.0.1"},
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            leg_prof.unlink()
            loaded = syncer.loadProfile()
            self.assertEqual(len(loaded["nodes"]), 1)
            self.assertEqual(loaded["nodes"][0]["hostname"], "control")

    def test_buildGitProbeCmd(self) -> None:
        """Use --untracked-files=no without utterances git checkout hack."""
        cmd = core.ClusterSyncer.buildGitProbeCmd(
            "agent", 'REPO_DIR="/tmp/agent"', mode="pull", force_hard=False
        )
        self.assertTrue("--untracked-files=no" in cmd)
        self.assertTrue("grep '^?? '" in cmd)
        self.assertTrue("git pull --ff-only" in cmd)
        self.assertFalse("utterances-agents.yaml" in cmd)
        self.assertFalse("git checkout --" in cmd)

    def test_parseProbeOutput_clean(self) -> None:
        """Parse structured MXY_SYNC stdout lines ignoring unrelated log noise."""
        raw = (
            "noise before\n"
            f"MXY_SYNC|metaxy|main|{SHA_MXY}|{SHA_MXY}|0|2|updated\n"
        )
        recs = core.ClusterSyncer.parseProbeOutput("spark1", raw)
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["node"], "spark1")
        self.assertEqual(recs[0]["repo"], "metaxy")
        self.assertEqual(recs[0]["untracked"], 2)
        self.assertEqual(recs[0]["action"], "updated")

    def test_checkShaParity_match(self) -> None:
        """Pass parity when metaxy and agent SHAs match and compute skips ws."""
        node_results = [
            {
                "node": "control",
                "ssh_ok": True,
                "rsync_ok": True,
                "records": core.ClusterSyncer.parseProbeOutput(
                    "control",
                    self._syncLines(
                        f"MXY_SYNC|workspace|main|{SHA_WS}|{SHA_WS}|0|0|ok"
                    ),
                ),
            },
            {
                "node": "compute",
                "ssh_ok": True,
                "rsync_ok": True,
                "records": core.ClusterSyncer.parseProbeOutput(
                    "compute",
                    self._syncLines(
                        "MXY_SYNC|workspace|ABSENT|-|-|0|0|absent",
                        agt_untrk=3,
                    ),
                ),
            },
        ]
        parity = core.ClusterSyncer.checkShaParity(node_results, mode="pull")
        self.assertTrue(parity["ok"])
        self.assertEqual(parity["canonical_shas"]["agent"], "6276f92")
        self.assertEqual(parity["warnings"], ["compute:agent(untracked=3)"])

    def test_checkShaParity_skew(self) -> None:
        """Fail closed when HEAD SHA diverges across cluster nodes."""
        node_results = [
            {
                "node": "control",
                "ssh_ok": True,
                "rsync_ok": True,
                "records": core.ClusterSyncer.parseProbeOutput(
                    "control",
                    self._syncLines("MXY_SYNC|workspace|ABSENT|-|-|0|0|absent"),
                ),
            },
            {
                "node": "compute",
                "ssh_ok": True,
                "rsync_ok": True,
                "records": core.ClusterSyncer.parseProbeOutput(
                    "compute",
                    self._syncLines(
                        "MXY_SYNC|workspace|ABSENT|-|-|0|0|absent",
                        agt_sha=SHA_OLD,
                    ),
                ),
            },
        ]
        parity = core.ClusterSyncer.checkShaParity(node_results, mode="status")
        self.assertFalse(parity["ok"])
        self.assertEqual(parity["skewed_repos"], ["agent"])
        states = [r["state"] for r in parity["rows"] if r["repo"] == "agent"]
        self.assertEqual(states, ["SHA_SKEW", "SHA_SKEW"])

    def test_checkShaParity_siblings(self) -> None:
        """Enforce SHA parity on present sibling repos while skipping absent ones."""
        sha_t1 = "1111111111111111111111111111111111111111"
        sha_t2 = "2222222222222222222222222222222222222222"
        ctl_lines = self._syncLines(
            f"MXY_SYNC|workspace|main|{SHA_WS}|{SHA_WS}|0|0|ok"
        ) + f"MXY_SYNC|tasks|main|{sha_t1}|{sha_t1}|0|0|ok\nMXY_SYNC|mail|main|{sha_t1}|{sha_t1}|0|0|ok\n"
        cmp_lines = self._syncLines(
            "MXY_SYNC|workspace|ABSENT|-|-|0|0|absent"
        ) + f"MXY_SYNC|tasks|main|{sha_t2}|{sha_t2}|0|0|ok\nMXY_SYNC|mail|ABSENT|-|-|0|0|absent\n"
        node_results = [
            {
                "node": "control",
                "ssh_ok": True,
                "rsync_ok": True,
                "records": core.ClusterSyncer.parseProbeOutput("control", ctl_lines),
            },
            {
                "node": "compute",
                "ssh_ok": True,
                "rsync_ok": True,
                "records": core.ClusterSyncer.parseProbeOutput("compute", cmp_lines),
            },
        ]
        parity = core.ClusterSyncer.checkShaParity(
            node_results,
            mode="status",
            repo_order=["workspace", "metaxy", "tasks", "mail", "agent"],
        )
        self.assertFalse(parity["ok"])
        self.assertEqual(parity["skewed_repos"], ["tasks"])
        self.assertEqual(parity["canonical_shas"]["mail"], "1111111")

    def test_syncCluster_untracked(self) -> None:
        """Succeed with hygiene warning and accept-new SSH when SHAs match."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, prof_path = self._scaffoldCluster(base)
            calls: List[List[str]] = []

            def fake_run(
                cmd: Sequence[str], _timeout: int
            ) -> subprocess.CompletedProcess[str]:
                argv = list(cmd)
                calls.append(argv)
                if argv[0] == "rsync":
                    return subprocess.CompletedProcess(argv, 0, "", "")
                if argv[0] == "sh":
                    out = self._syncLines(
                        f"MXY_SYNC|workspace|main|{SHA_WS}|{SHA_WS}|0|0|ok",
                        agt_act="updated",
                    )
                else:
                    out = self._syncLines(
                        "MXY_SYNC|workspace|ABSENT|-|-|0|0|absent",
                        agt_untrk=2,
                        agt_act="updated",
                    )
                return subprocess.CompletedProcess(argv, 0, out, "")

            buf = io.StringIO()
            syncer = core.ClusterSyncer(
                agent_root=agent_root,
                hostname="control.tailnet.ts.net",
                home_dir=base / "home",
                environ={"USER": "wmh"},
                runner=fake_run,
                stream=buf,
            )
            res = syncer.syncCluster(profile_path=prof_path)
            self.assertTrue(res["ok"])
            self.assertEqual(len(calls), 3)
            ssh_call = next(c for c in calls if c[0] == "ssh")
            rsync_call = next(c for c in calls if c[0] == "rsync")
            self.assertTrue("StrictHostKeyChecking=accept-new" in ssh_call)
            self.assertFalse("StrictHostKeyChecking=no" in ssh_call)
            self.assertTrue(
                "StrictHostKeyChecking=accept-new" in " ".join(rsync_call)
            )
            rendered = buf.getvalue()
            self.assertTrue("UPD (untrk:2)" in rendered)
            self.assertTrue("[OK] Cluster SHA parity verified" in rendered)

    def test_syncCluster_dirty(self) -> None:
        """Fail closed when tracked dirty files cause a node to skip git pull."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, prof_path = self._scaffoldCluster(base)

            def fake_run(
                cmd: Sequence[str], _timeout: int
            ) -> subprocess.CompletedProcess[str]:
                argv = list(cmd)
                if argv[0] == "rsync":
                    return subprocess.CompletedProcess(argv, 0, "", "")
                act = "skipped_dirty" if argv[0] == "ssh" else "ok"
                dirty = 1 if argv[0] == "ssh" else 0
                out = self._syncLines(
                    "MXY_SYNC|workspace|ABSENT|-|-|0|0|absent",
                    agt_dirty=dirty,
                    agt_act=act,
                )
                return subprocess.CompletedProcess(argv, 0, out, "")

            buf = io.StringIO()
            syncer = core.ClusterSyncer(
                agent_root=agent_root,
                hostname="control",
                home_dir=base / "home",
                environ={"USER": "wmh"},
                runner=fake_run,
                stream=buf,
            )
            res = syncer.syncCluster(profile_path=prof_path)
            self.assertFalse(res["ok"])
            self.assertTrue("SKIP:DIRTY" in buf.getvalue())

    def test_syncCluster_sshfail(self) -> None:
        """Fail closed with SSH_ERR table row when a remote host fails SSH."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, prof_path = self._scaffoldCluster(base)

            def fake_run(
                cmd: Sequence[str], _timeout: int
            ) -> subprocess.CompletedProcess[str]:
                argv = list(cmd)
                if argv[0] == "ssh":
                    return subprocess.CompletedProcess(
                        argv, 255, "", "No route to host"
                    )
                out = self._syncLines("MXY_SYNC|workspace|ABSENT|-|-|0|0|absent")
                return subprocess.CompletedProcess(argv, 0, out, "")

            buf = io.StringIO()
            syncer = core.ClusterSyncer(
                agent_root=agent_root,
                hostname="control",
                home_dir=base / "home",
                environ={"USER": "wmh"},
                runner=fake_run,
                stream=buf,
            )
            res = syncer.syncCluster(profile_path=prof_path)
            self.assertFalse(res["ok"])
            self.assertTrue("SSH_ERR" in buf.getvalue())

    def test_statusCluster_parity(self) -> None:
        """Render quiet status table and fail closed on missing required repo."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, prof_path = self._scaffoldCluster(base)

            def fake_run(
                cmd: Sequence[str], _timeout: int
            ) -> subprocess.CompletedProcess[str]:
                argv = list(cmd)
                if argv[0] == "ssh":
                    out = (
                        "MXY_SYNC|workspace|ABSENT|-|-|0|0|absent\n"
                        f"MXY_SYNC|metaxy|main|{SHA_MXY}|{SHA_MXY}|0|0|ok\n"
                        "MXY_SYNC|agent|ABSENT|-|-|0|0|absent\n"
                    )
                else:
                    out = self._syncLines(
                        "MXY_SYNC|workspace|ABSENT|-|-|0|0|absent"
                    )
                return subprocess.CompletedProcess(argv, 0, out, "")

            buf = io.StringIO()
            syncer = core.ClusterSyncer(
                agent_root=agent_root,
                hostname="control",
                home_dir=base / "home",
                environ={"USER": "wmh"},
                runner=fake_run,
                stream=buf,
            )
            res = syncer.statusCluster(profile_path=prof_path)
            self.assertFalse(res["ok"])
            self.assertTrue("MISSING" in buf.getvalue())

    def test_renderSummaryTable(self) -> None:
        """Keep rendered TextTable header and divider aligned to 80 columns."""
        parity = {
            "ok": True,
            "errors": [],
            "warnings": [],
            "canonical_shas": {"metaxy": "f6ce007", "agent": "6276f92"},
            "rows": [
                {
                    "node": "control",
                    "repo": "agent",
                    "branch": "main",
                    "head": "6276f92",
                    "upstream": "6276f92",
                    "dirty": 0,
                    "untracked": 0,
                    "state": "OK",
                }
            ],
        }
        rendered = core.ClusterSyncer.renderSummaryTable(parity, title="Parity")
        lines = rendered.splitlines()
        self.assertEqual(lines[0], "Parity")
        self.assertEqual(len(lines[2]), 80)

    def test_flow_hardReset(self) -> None:
        """Emit git reset --hard commands when force_hard is enabled."""
        cmd = core.ClusterSyncer.buildGitProbeCmd(
            "agent", 'REPO_DIR="/tmp/agent"', mode="pull", force_hard=True
        )
        self.assertTrue("git reset --hard" in cmd)

    def test_syncCluster_overlay(self) -> None:
        """Clone local overlay via sparse-checkout and verify SHA parity."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, prof_path = self._scaffoldCluster(base)
            sha_loc = "7777777777777777777777777777777777777777"
            calls: List[List[str]] = []

            def fake_run(
                cmd: Sequence[str], _timeout: int
            ) -> subprocess.CompletedProcess[str]:
                argv = list(cmd)
                calls.append(argv)
                if argv[0] == "rsync":
                    return subprocess.CompletedProcess(argv, 0, "", "")
                loc_act = "cloned" if argv[0] == "ssh" else "ok"
                out = (
                    self._syncLines("MXY_SYNC|workspace|ABSENT|-|-|0|0|absent")
                    + f"MXY_SYNC|local|main|{sha_loc}|{sha_loc}|0|0|{loc_act}\n"
                )
                return subprocess.CompletedProcess(argv, 0, out, "")

            buf = io.StringIO()
            syncer = core.ClusterSyncer(
                agent_root=agent_root,
                hostname="control",
                home_dir=base / "home",
                environ={"USER": "wmh"},
                runner=fake_run,
                stream=buf,
            )
            res = syncer.syncCluster(
                profile_path=prof_path,
                local_url="git@github.com:metawade/metaxy-local.git",
                sparse_dirs=("config", "agent"),
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["canonical_shas"]["local"], "7777777")
            ssh_call = next(c for c in calls if c[0] == "ssh")
            self.assertTrue("git sparse-checkout set config agent" in ssh_call[-1])
            self.assertTrue("CLONED" in buf.getvalue())

    def test_syncCluster_dryClone(self) -> None:
        """Render DRY_CLONE without mutating when dry_run and local_url set."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, prof_path = self._scaffoldCluster(base)
            sha_loc = "8888888888888888888888888888888888888888"
            calls: List[List[str]] = []

            def fake_run(
                cmd: Sequence[str], _timeout: int
            ) -> subprocess.CompletedProcess[str]:
                argv = list(cmd)
                calls.append(argv)
                if argv[0] == "ssh":
                    loc_line = "MXY_SYNC|local|ABSENT|-|-|0|0|dry_clone\n"
                else:
                    loc_line = f"MXY_SYNC|local|main|{sha_loc}|{sha_loc}|0|0|dry_run\n"
                out = self._syncLines("MXY_SYNC|workspace|ABSENT|-|-|0|0|absent") + loc_line
                return subprocess.CompletedProcess(argv, 0, out, "")

            buf = io.StringIO()
            syncer = core.ClusterSyncer(
                agent_root=agent_root,
                hostname="control",
                home_dir=base / "home",
                environ={"USER": "wmh"},
                runner=fake_run,
                stream=buf,
            )
            res = syncer.syncCluster(
                profile_path=prof_path,
                dry_run=True,
                local_url="git@github.com:metawade/metaxy-local.git",
            )
            self.assertTrue(res["ok"])
            ssh_call = next(c for c in calls if c[0] == "ssh")
            self.assertFalse("git clone" in ssh_call[-1])
            self.assertTrue("DRY_CLONE" in buf.getvalue())

    def test_checkShaParity_localSkew(self) -> None:
        """Fail closed when local overlay HEAD SHA diverges across nodes."""
        sha_l1 = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
        sha_l2 = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
        ctl = (
            self._syncLines("MXY_SYNC|workspace|ABSENT|-|-|0|0|absent")
            + f"MXY_SYNC|local|main|{sha_l1}|{sha_l1}|0|0|ok\n"
        )
        cmp = (
            self._syncLines("MXY_SYNC|workspace|ABSENT|-|-|0|0|absent")
            + f"MXY_SYNC|local|main|{sha_l2}|{sha_l2}|0|0|ok\n"
        )
        node_results = [
            {
                "node": "control",
                "ssh_ok": True,
                "rsync_ok": True,
                "records": core.ClusterSyncer.parseProbeOutput("control", ctl),
            },
            {
                "node": "compute",
                "ssh_ok": True,
                "rsync_ok": True,
                "records": core.ClusterSyncer.parseProbeOutput("compute", cmp),
            },
        ]
        parity = core.ClusterSyncer.checkShaParity(node_results, mode="pull")
        self.assertFalse(parity["ok"])
        self.assertEqual(parity["skewed_repos"], ["local"])


if __name__ == "__main__":
    unittest.main()
