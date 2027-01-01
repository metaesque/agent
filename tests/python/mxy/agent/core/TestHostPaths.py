"""Unit tests for mxy.agent.core.HostPaths across nested and legacy layouts."""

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

from mxy.agent import core  # HostPaths  # noqa: E402


class TestHostPaths(unittest.TestCase):
    """Verifies zero-CWD parent, workspace, config, external, and state paths."""

    @staticmethod
    def _scaffoldNested(base: Path) -> tuple[Path, Path]:
        """Build synthetic METACLAW_PARENT/workspace/src/projects/agent layout."""
        parent = base / "mc_umbrella"
        agent_root = parent / "workspace" / "src" / "projects" / "agent"
        for sub in ("bin", "services", "lib"):
            (agent_root / sub).mkdir(parents=True, exist_ok=True)
        (agent_root.parent / "core" / "lib" / "python").mkdir(
            parents=True, exist_ok=True
        )
        (agent_root.parent / "config" / "prompts").mkdir(
            parents=True, exist_ok=True
        )
        return parent, agent_root

    def test_isNestedInProjects(self) -> None:
        """Detect workspace/src/projects/agent vs legacy top-level repo."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            parent, agent_root = self._scaffoldNested(base)
            legacy_repo = parent / "legacy_only"
            legacy_repo.mkdir(parents=True)
            self.assertTrue(core.HostPaths.isNestedInProjects(agent_root))
            self.assertFalse(core.HostPaths.isNestedInProjects(legacy_repo))

    def test_inferAgentRoot_nested(self) -> None:
        """Infer agent root from nested script path and symlinked repo path."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            parent, agent_root = self._scaffoldNested(base)
            (parent / "repo").symlink_to(
                Path("workspace") / "src" / "projects" / "agent"
            )
            via_link = parent / "repo" / "bin" / "pull_sync.py"
            self.assertEqual(
                core.HostPaths.inferAgentRoot(via_link, environ={}),
                agent_root,
            )

    def test_resolveParentDir_nested(self) -> None:
        """Climb four levels from workspace/src/projects/agent to parent."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            parent, agent_root = self._scaffoldNested(base)
            self.assertEqual(
                core.HostPaths.resolveParentDir(agent_root, environ={}),
                parent,
            )

    def test_resolveParentDir_legacy(self) -> None:
        """Climb one level for unmigrated legacy METACLAW_PARENT/repo nodes."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            parent = base / "farm_home"
            legacy = parent / "repo"
            (legacy / "bin").mkdir(parents=True)
            (legacy / "services").mkdir(parents=True)
            self.assertEqual(
                core.HostPaths.resolveParentDir(legacy, environ={}),
                parent,
            )

    def test_resolveProjectsDir(self) -> None:
        """Resolve PROJECTS_ROOT directly above nested agent repository."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            parent, agent_root = self._scaffoldNested(base)
            self.assertEqual(
                core.HostPaths.resolveProjectsDir(agent_root, environ={}),
                parent / "workspace" / "src" / "projects",
            )

    def test_resolveWorkspace_heals(self) -> None:
        """Ignore drifted workspace/src/workspace .env values and return workspace."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            parent, agent_root = self._scaffoldNested(base)
            drifted = parent / "workspace" / "src" / "workspace"
            (agent_root / ".env").write_text(
                f"METACLAW_WORKSPACE={drifted}\n", encoding="utf-8"
            )
            self.assertEqual(
                core.HostPaths.resolveWorkspace(agent_root, environ={}),
                parent / "workspace",
            )

    def test_resolveConfigDir_local(self) -> None:
        """Prefer METACLAW_PARENT/local over legacy METACLAW_PARENT/config."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            parent, agent_root = self._scaffoldNested(base)
            (parent / "config").mkdir(parents=True)
            self.assertEqual(
                core.HostPaths.resolveConfigDir(agent_root, environ={}),
                parent / "config",
            )
            (parent / "local").mkdir(parents=True)
            self.assertEqual(
                core.HostPaths.resolveConfigDir(agent_root, environ={}),
                parent / "local",
            )

    def test_resolveConfigDir_guards(self) -> None:
        """Reject PROJECTS_ROOT/config collision so Metaxy prompts stay safe."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            parent, agent_root = self._scaffoldNested(base)
            (parent / "config").mkdir(parents=True)
            bad_cfg = parent / "workspace" / "src" / "projects" / "config"
            self.assertEqual(
                core.HostPaths.resolveConfigDir(
                    agent_root, environ={"METACLAW_CONFIG": str(bad_cfg)}
                ),
                parent / "config",
            )

    def test_resolveLocalOverlayDir(self) -> None:
        """Prefer METAXY_ROOT/local, then PROJECTS_ROOT/local/.git, else parent."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            parent, agent_root = self._scaffoldNested(base)
            self.assertEqual(
                core.HostPaths.resolveLocalOverlayDir(agent_root, environ={}),
                parent / "local",
            )
            proj_local = parent / "workspace" / "src" / "projects" / "local"
            (proj_local / ".git").mkdir(parents=True)
            self.assertEqual(
                core.HostPaths.resolveLocalOverlayDir(agent_root, environ={}),
                proj_local,
            )
            custom_root = base / "custom_mxy"
            self.assertEqual(
                core.HostPaths.resolveLocalOverlayDir(
                    agent_root, environ={"METAXY_ROOT": str(custom_root)}
                ),
                custom_root / "local",
            )

    def test_resolveExternalDir(self) -> None:
        """Resolve default external storage path under METACLAW_PARENT."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            parent, agent_root = self._scaffoldNested(base)
            self.assertEqual(
                core.HostPaths.resolveExternalDir(agent_root, environ={}),
                parent / "external" / "metaclaw",
            )

    def test_resolveSecretsDir(self) -> None:
        """Resolve isolated secrets directory under user .config/mxy/agent."""
        with tempfile.TemporaryDirectory() as td:
            fake_home = Path(td).resolve() / "alice"
            self.assertEqual(
                core.HostPaths.resolveSecretsDir(home_dir=fake_home, environ={}),
                fake_home / ".config" / "mxy" / "agent",
            )

    def test_resolveStateDir(self) -> None:
        """Resolve state and state/agent directories under METACLAW_PARENT."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            parent, agent_root = self._scaffoldNested(base)
            self.assertEqual(
                core.HostPaths.resolveStateDir(agent_root, environ={}),
                parent / "state",
            )
            self.assertEqual(
                core.HostPaths.resolveAgentStateDir(agent_root, environ={}),
                parent / "state" / "agent",
            )

    def test_resolveTargetStateDir(self) -> None:
        """Mirror root and provider directories under state/agent and read .env."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            parent, agent_root = self._scaffoldNested(base)
            prov = agent_root / "services" / "proxies" / "litellm"
            prov.mkdir(parents=True)
            state_root = parent / "state" / "agent"
            self.assertEqual(
                core.HostPaths.resolveTargetStateDir(agent_root, agent_root, {}),
                state_root,
            )
            self.assertEqual(
                core.HostPaths.resolveTargetStateDir(prov, agent_root, {}),
                state_root / "services" / "proxies" / "litellm",
            )
            self.assertEqual(
                core.HostPaths.resolveTargetStateDir(
                    state_root / "custom", agent_root, {}
                ),
                state_root / "custom",
            )
            state_root.mkdir(parents=True, exist_ok=True)
            custom_ext = parent / "external" / "nvme_pool"
            (state_root / ".env").write_text(
                f"EXTERNAL_DRIVE_PATH={custom_ext}\n", encoding="utf-8"
            )
            self.assertEqual(
                core.HostPaths.resolveExternalDir(agent_root, environ={}),
                custom_ext,
            )

    def test_resolveProfilePath(self) -> None:
        """Prefer state/agent/profile.json with transparent legacy fallback."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            parent, agent_root = self._scaffoldNested(base)
            state_prof = parent / "state" / "agent" / "profile.json"
            leg_prof = agent_root / "profile.json"
            self.assertEqual(
                core.HostPaths.resolveProfilePath(agent_root, environ={}),
                state_prof,
            )
            leg_prof.write_text("{}\n", encoding="utf-8")
            self.assertEqual(
                core.HostPaths.resolveProfilePath(agent_root, environ={}),
                leg_prof,
            )
            state_prof.parent.mkdir(parents=True, exist_ok=True)
            state_prof.write_text("{}\n", encoding="utf-8")
            self.assertEqual(
                core.HostPaths.resolveProfilePath(agent_root, environ={}),
                state_prof,
            )

    def test_resolveAutoPwd_parent(self) -> None:
        """Map root AUTO_PWD[../...] templates to METACLAW_PARENT siblings."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            parent, agent_root = self._scaffoldNested(base)
            (parent / "config").mkdir(parents=True)
            self.assertEqual(
                core.HostPaths.resolveAutoPwd(agent_root, None, agent_root, {}),
                agent_root,
            )
            self.assertEqual(
                core.HostPaths.resolveAutoPwd(
                    agent_root, "../workspace", agent_root, {}
                ),
                parent / "workspace",
            )
            self.assertEqual(
                core.HostPaths.resolveAutoPwd(
                    agent_root, "../config", agent_root, {}
                ),
                parent / "config",
            )
            self.assertEqual(
                core.HostPaths.resolveAutoPwd(
                    agent_root, "../external/metaclaw", agent_root, {}
                ),
                parent / "external" / "metaclaw",
            )

    def test_resolveTsdbUrl(self) -> None:
        """Resolve VictoriaMetrics URL from env, .env.cluster, or loopback."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            parent, agent_root = self._scaffoldNested(base)
            self.assertEqual(
                core.HostPaths.resolveTsdbUrl(agent_root, environ={}),
                "http://127.0.0.1:8428",
            )
            state_root = parent / "state" / "agent"
            state_root.mkdir(parents=True, exist_ok=True)
            (state_root / ".env.cluster").write_text(
                "ACTIVE_TSDB_HOST=100.64.0.10\nVICTORIAMETRICS_PORT=8429\n",
                encoding="utf-8",
            )
            self.assertEqual(
                core.HostPaths.resolveTsdbUrl(agent_root, environ={}),
                "http://100.64.0.10:8429",
            )
            self.assertEqual(
                core.HostPaths.resolveTsdbUrl(
                    agent_root,
                    environ={"VICTORIAMETRICS_URL": "http://10.0.0.5:8428/"},
                ),
                "http://10.0.0.5:8428",
            )


if __name__ == "__main__":
    unittest.main()
