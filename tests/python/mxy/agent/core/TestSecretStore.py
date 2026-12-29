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

    def test_defaultArchivePath(self) -> None:
        """Resolve secrets.age in METACLAW_CONFIG and block tracked repo paths."""
        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root, _sec, store = self._makeStore(base)
            self.assertEqual(
                store.defaultArchivePath(), base / "config" / "secrets.age"
            )
            allowed_local = agent_root / "data" / "local" / "secrets.age"
            self.assertEqual(
                store.defaultArchivePath(allowed_local), allowed_local
            )
            with self.assertRaises(ValueError):
                store.defaultArchivePath(agent_root / "secrets.age")

    def test_backupArchive(self) -> None:
        """Encrypt 0600 scopes through age runner into mode 0600 secrets.age."""
        import subprocess

        recorded: list[list[str]] = []

        def fake_age(
            cmd: list[str], stdin_bytes: bytes
        ) -> subprocess.CompletedProcess[bytes]:
            recorded.append(list(cmd))
            return subprocess.CompletedProcess(
                list(cmd), 0, b"AGE-ARMOR:" + stdin_bytes, b""
            )

        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root = base / "workspace" / "src" / "projects" / "agent"
            prov = agent_root / "services" / "proxies" / "litellm"
            prov.mkdir(parents=True)
            sec_root = base / "user_home" / ".config" / "mxy" / "agent"
            store = core.SecretStore(
                agent_root=agent_root,
                secrets_dir=sec_root,
                environ={},
                age_runner=fake_age,
            )
            store.saveScope(agent_root, {"NETWORK_NAME": "openclaw-network"})
            store.saveScope(prov, {"ACTIVE_PROXY_KEY": "sk-backup-1"})

            with self.assertRaises(ValueError):
                store.backupArchive()

            res = store.backupArchive(recipient="age1testrecipientxyz")
            self.assertEqual(res["count"], 2)
            archive = Path(res["archive_path"])
            self.assertTrue(archive.is_file())
            self.assertEqual(stat.S_IMODE(archive.stat().st_mode), 0o600)
            self.assertEqual(
                recorded[0], ["age", "-a", "-r", "age1testrecipientxyz"]
            )

    def test_restoreArchive(self) -> None:
        """Decrypt secrets.age back into mode 0600 per-scope JSON files."""
        import subprocess

        def fake_age(
            cmd: list[str], stdin_bytes: bytes
        ) -> subprocess.CompletedProcess[bytes]:
            if "-d" in cmd:
                plain = stdin_bytes.removeprefix(b"AGE-ARMOR:")
                return subprocess.CompletedProcess(list(cmd), 0, plain, b"")
            return subprocess.CompletedProcess(
                list(cmd), 0, b"AGE-ARMOR:" + stdin_bytes, b""
            )

        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root = base / "workspace" / "src" / "projects" / "agent"
            prov = agent_root / "services" / "proxies" / "litellm"
            prov.mkdir(parents=True)
            src_store = core.SecretStore(
                agent_root=agent_root,
                secrets_dir=base / "src_home" / ".config" / "mxy" / "agent",
                environ={"METACLAW_AGE_RECIPIENT": "age1testrecipientxyz"},
                age_runner=fake_age,
            )
            src_store.saveScope(prov, {"ACTIVE_PROXY_KEY": "sk-restored-9"})
            backup_res = src_store.backupArchive()

            dst_sec = base / "dst_home" / ".config" / "mxy" / "agent"
            dst_sec.mkdir(parents=True)
            key_file = dst_sec / "age.key"
            key_file.write_text("AGE-SECRET-KEY-1TEST\n", encoding="utf-8")
            dst_store = core.SecretStore(
                agent_root=agent_root,
                secrets_dir=dst_sec,
                environ={},
                age_runner=fake_age,
            )
            rest_res = dst_store.restoreArchive(
                archive_path=backup_res["archive_path"]
            )
            self.assertEqual(rest_res["count"], 1)
            self.assertEqual(
                dst_store.loadScope(prov),
                {"ACTIVE_PROXY_KEY": "sk-restored-9"},
            )
            restored_file = dst_store.secretPath(prov)
            self.assertEqual(stat.S_IMODE(restored_file.stat().st_mode), 0o600)

    def test_restoreArchive_preserve(self) -> None:
        """Keep existing local scope files intact when overwrite is False."""
        import subprocess

        def fake_age(
            cmd: list[str], stdin_bytes: bytes
        ) -> subprocess.CompletedProcess[bytes]:
            if "-d" in cmd:
                return subprocess.CompletedProcess(
                    list(cmd), 0, stdin_bytes.removeprefix(b"ENC:"), b""
                )
            return subprocess.CompletedProcess(
                list(cmd), 0, b"ENC:" + stdin_bytes, b""
            )

        with tempfile.TemporaryDirectory() as td:
            base = Path(td).resolve()
            agent_root = base / "workspace" / "src" / "projects" / "agent"
            agent_root.mkdir(parents=True)
            sec_dir = base / "home" / ".config" / "mxy" / "agent"
            store = core.SecretStore(
                agent_root=agent_root,
                secrets_dir=sec_dir,
                environ={},
                age_runner=fake_age,
            )
            store.saveScope(agent_root, {"K": "archive-val"})
            arch = store.backupArchive(recipient="age1rec")["archive_path"]
            store.saveScope(agent_root, {"K": "local-override"})
            key_file = sec_dir / "age.key"
            key_file.write_text("AGE-SECRET-KEY-1TEST\n", encoding="utf-8")

            res = store.restoreArchive(
                identity_file=key_file, archive_path=arch, overwrite=False
            )
            self.assertEqual(res["count"], 0)
            self.assertEqual(
                store.loadScope(agent_root), {"K": "local-override"}
            )


if __name__ == "__main__":
    unittest.main()
