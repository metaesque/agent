"""Unit tests for mxy.agent.core.ClusterRepoPlan multi-repo and SSH helpers."""

import json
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

from mxy.agent import core  # ClusterRepoPlan  # noqa: E402


class TestClusterRepoPlan(unittest.TestCase):
    """Verifies repos.json discovery, accept-new SSH commands, and probes."""

    @staticmethod
    def _scaffoldWorkspace(base: Path, with_repos: bool = True) -> Path:
        """Create synthetic PROJECTS_ROOT with optional config/repos.json."""
        proj = base / "umbrella" / "workspace" / "src" / "projects"
        agent_root = proj / "agent"
        for sub in ("bin", "services", "lib"):
            (agent_root / sub).mkdir(parents=True, exist_ok=True)
        if with_repos:
            cfg = proj / "config"
            cfg.mkdir(parents=True, exist_ok=True)
            repos_doc = {
                "schema_version": 1,
                "repos": [
                    {"id": "metaxy", "dir": "."},
                    {"id": "tasks", "dir": "tasks"},
                    {"id": "chatx", "dir": "chatx"},
                    {"id": "agent", "dir": "agent"},
                ],
            }
            (cfg / "repos.json").write_text(
                json.dumps(repos_doc, indent=2), encoding="utf-8"
            )
        return agent_root

    def test_loadRepoSpecs_config(self) -> None:
        """Read ordered sibling repos from PROJECTS_ROOT/config/repos.json."""
        with tempfile.TemporaryDirectory() as td:
            agent_root = self._scaffoldWorkspace(Path(td).resolve(), True)
            plan = core.ClusterRepoPlan(agent_root=agent_root, environ={})
            specs = plan.loadRepoSpecs()
            self.assertEqual(
                [s["id"] for s in specs], ["metaxy", "tasks", "chatx", "agent"]
            )
            self.assertEqual(specs[0]["dir"], ".")
            self.assertEqual(specs[1]["dir"], "tasks")

    def test_loadRepoSpecs_fallback(self) -> None:
        """Fall back to required metaxy and agent repos when repos.json absent."""
        with tempfile.TemporaryDirectory() as td:
            agent_root = self._scaffoldWorkspace(Path(td).resolve(), False)
            plan = core.ClusterRepoPlan(agent_root=agent_root, environ={})
            self.assertEqual(
                [s["id"] for s in plan.loadRepoSpecs()], ["metaxy", "agent"]
            )

    def test_repoIds(self) -> None:
        """Include optional workspace and local overlay ids in stable order."""
        with tempfile.TemporaryDirectory() as td:
            agent_root = self._scaffoldWorkspace(Path(td).resolve(), True)
            plan = core.ClusterRepoPlan(agent_root=agent_root, environ={})
            self.assertEqual(
                plan.repoIds(),
                ["workspace", "metaxy", "tasks", "chatx", "agent", "local"],
            )
            self.assertEqual(
                plan.repoIds(include_workspace=False, include_local=False),
                ["metaxy", "tasks", "chatx", "agent"],
            )

    def test_sshBaseCmd(self) -> None:
        """Enforce StrictHostKeyChecking=accept-new and optional SSH key flag."""
        cmd = core.ClusterRepoPlan.sshBaseCmd("wmh", "100.64.0.2", "/tmp/k")
        self.assertTrue("StrictHostKeyChecking=accept-new" in cmd)
        self.assertFalse("StrictHostKeyChecking=no" in cmd)
        self.assertTrue("-i" in cmd and "/tmp/k" in cmd)
        self.assertEqual(cmd[-1], "wmh@100.64.0.2")

    def test_buildRsyncCmd(self) -> None:
        """Use accept-new SSH transport and target ~/local/ for local overlays."""
        with tempfile.TemporaryDirectory() as td:
            cfg = Path(td).resolve() / "local"
            cmd = core.ClusterRepoPlan.buildRsyncCmd(cfg, "wmh", "100.64.0.2")
            e_arg = cmd[cmd.index("-e") + 1]
            self.assertTrue("StrictHostKeyChecking=accept-new" in e_arg)
            self.assertFalse("StrictHostKeyChecking=no" in e_arg)
            self.assertEqual(cmd[-1], "wmh@100.64.0.2:~/local/")

    def test_localSpecs(self) -> None:
        """Map workspace, metaxy, siblings, agent, and local overlay paths."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root = self._scaffoldWorkspace(base, True)
            plan = core.ClusterRepoPlan(agent_root=agent_root, environ={})
            mapped = dict(plan.localSpecs())
            self.assertEqual(mapped["workspace"], base / "umbrella" / "workspace")
            self.assertEqual(
                mapped["metaxy"],
                base / "umbrella" / "workspace" / "src" / "projects",
            )
            self.assertEqual(
                mapped["tasks"],
                base / "umbrella" / "workspace" / "src" / "projects" / "tasks",
            )
            self.assertEqual(mapped["agent"], agent_root)
            self.assertEqual(mapped["local"], base / "umbrella" / "local")
            self.assertFalse("local" in dict(plan.localSpecs(include_local=False)))

    def test_remoteSpecs(self) -> None:
        """Emit POSIX REPO_DIR specs for siblings, agent, and local overlay."""
        with tempfile.TemporaryDirectory() as td:
            agent_root = self._scaffoldWorkspace(Path(td).resolve(), True)
            plan = core.ClusterRepoPlan(agent_root=agent_root, environ={})
            mapped = dict(plan.remoteSpecs())
            self.assertTrue("tasks" in mapped["tasks"])
            self.assertTrue("$HOME/repo" in mapped["agent"])
            self.assertTrue("$METAXY_ROOT/local" in mapped["local"])
            self.assertTrue("$HOME/workspace/src/projects/local" in mapped["local"])
            self.assertTrue("$HOME/local" in mapped["local"])

    def test_buildGitProbeCmd(self) -> None:
        """Emit ff-only pull command with zero utterances git checkout hack."""
        cmd = core.ClusterRepoPlan.buildGitProbeCmd(
            "agent", 'REPO_DIR="/tmp/agent"', mode="pull", force_hard=False
        )
        self.assertTrue("git pull --ff-only" in cmd)
        self.assertTrue("--untracked-files=no" in cmd)
        self.assertFalse("utterances-agents.yaml" in cmd)
        self.assertFalse("git checkout --" in cmd)

    def test_buildLocalOverlayCmd_clone(self) -> None:
        """Initialize sparse-checkout cone with config and agent dirs on clone."""
        cmd = core.ClusterRepoPlan.buildLocalOverlayCmd(
            'REPO_DIR="$HOME/local"',
            mode="pull",
            local_url="git@github.com:metawade/metaxy-local.git",
            sparse_dirs=("config", "agent"),
        )
        self.assertTrue("git clone --no-checkout" in cmd)
        self.assertTrue("git sparse-checkout init --cone" in cmd)
        self.assertTrue("git sparse-checkout set config agent" in cmd)
        self.assertTrue("git checkout" in cmd)
        self.assertTrue('ACTION="cloned"' in cmd)

    def test_buildLocalOverlayCmd_dry(self) -> None:
        """Emit dry_clone sentinel instead of mutating when dry_run is True."""
        cmd = core.ClusterRepoPlan.buildLocalOverlayCmd(
            'REPO_DIR="$HOME/local"',
            mode="pull",
            dry_run=True,
            local_url="git@github.com:metawade/metaxy-local.git",
        )
        self.assertTrue("dry_clone" in cmd)
        self.assertFalse("git clone" in cmd)

    def test_buildRemoteScript_overlay(self) -> None:
        """Wire buildLocalOverlayCmd into remote script when local_url is set."""
        with tempfile.TemporaryDirectory() as td:
            agent_root = self._scaffoldWorkspace(Path(td).resolve(), True)
            plan = core.ClusterRepoPlan(agent_root=agent_root, environ={})
            script = plan.buildRemoteScript(
                mode="pull",
                local_url="git@github.com:metawade/metaxy-local.git",
                sparse_dirs=("config", "agent"),
            )
            self.assertTrue("git sparse-checkout set config agent" in script)
            no_local = plan.buildRemoteScript(mode="pull", include_local=False)
            self.assertFalse("$METAXY_ROOT/local" in no_local)


if __name__ == "__main__":
    unittest.main()
