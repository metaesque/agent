"""Unit tests for mxy.agent.core.SecretStore isolation and migration."""

import json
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

from mxy.agent import core  # SecretStore  # noqa: E402


class TestSecretStore(unittest.TestCase):
    """Verifies 0600 permissions, scope naming, fallback reads, and migration."""

    @staticmethod
    def _makeStore(base: Path) -> tuple[Path, Path, core.SecretStore]:
        """Create temporary agent_root, secrets_dir, and SecretStore."""
        agent_root = base / "workspace" / "src" / "projects" / "agent"
        (agent_root / "services" / "proxies" / "litellm").mkdir(parents=True)
        sec_root = base / "user_home" / ".config" / "mxy" / "agent"
        store = core.SecretStore(
            agent_root=agent_root, secrets_dir=sec_root, environ={}
        )
        return agent_root, sec_root, store

    def test_scopeKey_root(self) -> None:
        """Map repository root directory to canonical root scope stem."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, _sec, store = self._makeStore(Path(td).resolve())
            self.assertEqual(store.scopeKey(agent_root), "root")

    def test_scopeKey_service(self) -> None:
        """Map nested provider directory to deterministic double-underscore key."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, _sec, store = self._makeStore(Path(td).resolve())
            prov = agent_root / "services" / "proxies" / "litellm"
            self.assertEqual(
                store.scopeKey(prov), "services__proxies__litellm"
            )

    def test_saveScope_permissions(self) -> None:
        """Write secret JSON with 0600 file mode inside 0700 directory."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, _sec, store = self._makeStore(Path(td).resolve())
            prov = agent_root / "services" / "proxies" / "litellm"
            written = store.saveScope(prov, {"ACTIVE_PROXY_KEY": "sk-test123"})
            self.assertTrue(written.is_file())
            file_mode = stat.S_IMODE(written.stat().st_mode)
            dir_mode = stat.S_IMODE(store.secrets_dir.stat().st_mode)
            self.assertEqual(file_mode, 0o600)
            self.assertEqual(dir_mode, 0o700)
            self.assertEqual(
                store.loadScope(prov), {"ACTIVE_PROXY_KEY": "sk-test123"}
            )

    def test_loadScope_fallback(self) -> None:
        """Merge legacy in-tree .env.json values when external store is empty."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, _sec, store = self._makeStore(Path(td).resolve())
            prov = agent_root / "services" / "proxies" / "litellm"
            leg = prov / ".env.json"
            leg.write_text(
                json.dumps({"GEMINI_API_KEY": "legacy-val"}), encoding="utf-8"
            )
            loaded = store.loadScope(prov, migrate_legacy=False)
            self.assertEqual(loaded, {"GEMINI_API_KEY": "legacy-val"})
            self.assertTrue(leg.is_file())

    def test_loadScope_empty(self) -> None:
        """Ignore zero-byte or malformed legacy .env.json files gracefully."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, _sec, store = self._makeStore(Path(td).resolve())
            prov = agent_root / "services" / "proxies" / "litellm"
            (prov / ".env.json").write_text("", encoding="utf-8")
            (agent_root / ".env.json").write_text("{bad", encoding="utf-8")
            self.assertEqual(store.loadScope(prov, migrate_legacy=True), {})
            res = store.migrateTree(delete_legacy=True)
            self.assertEqual(res["count"], 0)
            self.assertFalse((prov / ".env.json").exists())
            self.assertFalse((agent_root / ".env.json").exists())

    def test_deleteScope(self) -> None:
        """Delete both external secret JSON and legacy in-tree .env.json."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, _sec, store = self._makeStore(Path(td).resolve())
            leg = agent_root / ".env.json"
            leg.write_text('{"A": "1"}\n', encoding="utf-8")
            store.saveScope(agent_root, {"A": "1"}, remove_legacy=False)
            self.assertTrue(store.deleteScope(agent_root, remove_legacy=True))
            self.assertFalse(leg.exists())
            self.assertFalse(store.secretPath(agent_root).exists())

    def test_migrateTree(self) -> None:
        """Evacuate root and provider .env.json files into 0600 secret storage."""
        with tempfile.TemporaryDirectory() as td:
            agent_root, _sec, store = self._makeStore(Path(td).resolve())
            prov = agent_root / "services" / "proxies" / "litellm"
            (agent_root / ".env.json").write_text(
                '{"NETWORK_NAME": "openclaw-network"}\n', encoding="utf-8"
            )
            (prov / ".env.json").write_text(
                '{"ACTIVE_PROXY_KEY": "sk-live"}\n', encoding="utf-8"
            )
            keep_res = store.migrateTree(delete_legacy=False)
            self.assertEqual(keep_res["count"], 2)
            self.assertTrue((prov / ".env.json").is_file())

            del_res = store.migrateTree(delete_legacy=True)
            self.assertEqual(del_res["count"], 2)
            self.assertFalse((agent_root / ".env.json").exists())
            self.assertFalse((prov / ".env.json").exists())
            self.assertEqual(
                store.loadScope(prov), {"ACTIVE_PROXY_KEY": "sk-live"}
            )


if __name__ == "__main__":
    unittest.main()
