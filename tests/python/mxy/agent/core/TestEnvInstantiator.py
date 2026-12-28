"""Unit tests for mxy.agent.core.EnvInstantiator template rendering."""

from pathlib import Path
import stat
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

from mxy.agent import core  # EnvInstantiator, SecretStore  # noqa: E402


class TestEnvInstantiator(unittest.TestCase):
    """Verifies AUTO_PWD parent anchoring, 0600 secrets, prompts, and teardown."""

    @staticmethod
    def _scaffoldFixture(base: Path) -> tuple[Path, Path, core.SecretStore]:
        """Create nested workspace/src/projects/agent fixture and SecretStore."""
        parent = base / "mc_parent"
        (parent / "config").mkdir(parents=True)
        (parent / "workspace").mkdir(parents=True)
        agent_root = parent / "workspace" / "src" / "projects" / "agent"
        (agent_root / "bin").mkdir(parents=True)
        (agent_root / "services" / "proxies" / "litellm").mkdir(parents=True)
        (agent_root.parent / "core" / "lib" / "python").mkdir(parents=True)
        (agent_root.parent / "config").mkdir(parents=True)
        store = core.SecretStore(
            agent_root=agent_root,
            secrets_dir=base / "home" / ".config" / "mxy" / "agent",
            environ={},
        )
        return parent, agent_root, store

    def test_generatePassword(self) -> None:
        """Mint cryptographic tokens with expected length and sk- prefix."""
        tok = core.EnvInstantiator.generatePassword(length=20, prefix="sk-")
        self.assertTrue(tok.startswith("sk-"))
        self.assertEqual(len(tok), 23)

    def test_instantiateDir_defaults(self) -> None:
        """Resolve root AUTO_PWD[../...] against METACLAW_PARENT without drift."""
        with tempfile.TemporaryDirectory() as td:
            parent, agent_root, store = self._scaffoldFixture(Path(td).resolve())
            (agent_root / ".env.template").write_text(
                "METACLAW_ROOT=change_me_to_AUTO_PWD\n"
                "METACLAW_WORKSPACE=change_me_to_AUTO_PWD[../workspace]\n"
                "METACLAW_CONFIG=change_me_to_AUTO_PWD[../config]\n"
                "EXTERNAL_DRIVE_PATH=change_me_to_AUTO_PWD[../external/metaclaw]\n",
                encoding="utf-8",
            )
            inst = core.EnvInstantiator(
                agent_root=agent_root,
                secret_store=store,
                environ={},
                input_fn=lambda _p: "",
                keep_legacy_json=False,
            )
            res = inst.instantiateDir(agent_root, interactive=True)
            self.assertFalse(res["skipped"])
            body = (agent_root / ".env").read_text(encoding="utf-8")
            self.assertTrue(f"METACLAW_ROOT={agent_root}\n" in body)
            self.assertTrue(f"METACLAW_WORKSPACE={parent / 'workspace'}\n" in body)
            self.assertTrue(f"METACLAW_CONFIG={parent / 'config'}\n" in body)
            self.assertTrue(
                f"EXTERNAL_DRIVE_PATH={parent / 'external' / 'metaclaw'}\n" in body
            )
            mode = stat.S_IMODE((agent_root / ".env").stat().st_mode)
            self.assertEqual(mode, 0o600)
            self.assertFalse((agent_root / ".env.json").exists())

    def test_instantiateDir_cached(self) -> None:
        """Heal drifted cached workspace/src/config values automatically."""
        with tempfile.TemporaryDirectory() as td:
            parent, agent_root, store = self._scaffoldFixture(Path(td).resolve())
            drifted = parent / "workspace" / "src" / "config"
            store.saveScope(agent_root, {"METACLAW_CONFIG": str(drifted)})
            (agent_root / ".env.template").write_text(
                "METACLAW_CONFIG=change_me_to_AUTO_PWD[../config]\n",
                encoding="utf-8",
            )
            inst = core.EnvInstantiator(
                agent_root=agent_root,
                secret_store=store,
                environ={},
                input_fn=lambda _p: "",
            )
            inst.instantiateDir(agent_root, interactive=True)
            self.assertEqual(
                store.loadScope(agent_root)["METACLAW_CONFIG"],
                str(parent / "config"),
            )

    def test_instantiateDir_prompt(self) -> None:
        """Capture interactive user input into isolated SecretStore."""
        with tempfile.TemporaryDirectory() as td:
            _parent, agent_root, store = self._scaffoldFixture(Path(td).resolve())
            prov = agent_root / "services" / "proxies" / "litellm"
            (prov / ".env.template").write_text(
                "GEMINI_API_KEY=change_me_to_GEMINI_API_KEY[]\n"
                "ACTIVE_PROXY_KEY=change_me_to_AUTO_PASSWORD_SK\n",
                encoding="utf-8",
            )
            answers = iter(["test-gem-key", ""])
            inst = core.EnvInstantiator(
                agent_root=agent_root,
                secret_store=store,
                environ={},
                input_fn=lambda _p: next(answers),
                keep_legacy_json=False,
            )
            inst.instantiateDir(prov, interactive=True)
            saved = store.loadScope(prov)
            self.assertEqual(saved["GEMINI_API_KEY"], "test-gem-key")
            self.assertTrue(str(saved["ACTIVE_PROXY_KEY"]).startswith("sk-"))

    def test_instantiateDir_teardown(self) -> None:
        """Remove rendered .env while leaving isolated SecretStore intact."""
        with tempfile.TemporaryDirectory() as td:
            _parent, agent_root, store = self._scaffoldFixture(Path(td).resolve())
            (agent_root / ".env").write_text("A=1\n", encoding="utf-8")
            store.saveScope(agent_root, {"A": "1"})
            inst = core.EnvInstantiator(
                agent_root=agent_root, secret_store=store, environ={}
            )
            res = inst.instantiateDir(agent_root, teardown=True)
            self.assertTrue(res["removed"])
            self.assertFalse((agent_root / ".env").exists())
            self.assertEqual(store.loadScope(agent_root), {"A": "1"})

    def test_instantiateAll(self) -> None:
        """Render root and active symlinked service .env files in one pass."""
        with tempfile.TemporaryDirectory() as td:
            _parent, agent_root, store = self._scaffoldFixture(Path(td).resolve())
            (agent_root / ".env.template").write_text(
                "NETWORK_NAME=openclaw-network\n", encoding="utf-8"
            )
            prov = agent_root / "services" / "proxies" / "litellm"
            (prov / ".env.template").write_text(
                "LITELLM_PORT=4000\n", encoding="utf-8"
            )
            (agent_root / "services" / "proxy").symlink_to(
                Path("proxies") / "litellm"
            )
            inst = core.EnvInstantiator(
                agent_root=agent_root,
                secret_store=store,
                environ={"OPENCLAW_SKIP_ENV": "1"},
            )
            summary = inst.instantiateAll()
            self.assertEqual(summary["count"], 2)
            self.assertTrue((agent_root / ".env").is_file())
            self.assertTrue((prov / ".env").is_file())


if __name__ == "__main__":
    unittest.main()
