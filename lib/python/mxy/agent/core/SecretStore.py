"""Isolated 0600 JSON secret store and age backup manager outside workspace."""

import json
import os
from pathlib import Path
import re
import subprocess
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

from mxy.core import platform  # AtomicUtf8Io

from .HostPaths import HostPaths

AgeRunner = Callable[[Sequence[str], bytes], subprocess.CompletedProcess[bytes]]


class SecretStore:
    """Manages 0600 per-service secret JSON files in ~/.config/mxy/agent."""

    LEGACY_FILENAME: str = ".env.json"
    SECRETS_SUBDIR: str = "secrets"
    ARCHIVE_FILENAME: str = "secrets.age"
    SCOPE_KEY_RE: re.Pattern[str] = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    DIR_MODE: int = 0o700
    FILE_MODE: int = 0o600

    def __init__(
        self,
        agent_root: Optional[str | Path] = None,
        secrets_dir: Optional[str | Path] = None,
        home_dir: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
        age_runner: Optional[AgeRunner] = None,
    ) -> None:
        """Bind agent root, isolated secrets directory, and subprocess seams."""
        self.environ: Mapping[str, str] = (
            environ if environ is not None else os.environ
        )
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else HostPaths.inferAgentRoot(environ=self.environ)
        )
        base_secrets = (
            Path(secrets_dir).expanduser().resolve()
            if secrets_dir is not None
            else HostPaths.resolveSecretsDir(
                home_dir=home_dir, environ=self.environ
            )
        )
        self.base_dir: Path = base_secrets
        self.secrets_dir: Path = base_secrets / self.SECRETS_SUBDIR
        self._age_runner: AgeRunner = age_runner or self._defaultAgeRun

    @staticmethod
    def _defaultAgeRun(
        cmd: Sequence[str], stdin_bytes: bytes
    ) -> subprocess.CompletedProcess[bytes]:
        """Execute age CLI with in-memory stdin bytes and capture output."""
        try:
            return subprocess.run(
                list(cmd),
                input=stdin_bytes,
                capture_output=True,
                timeout=30,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return subprocess.CompletedProcess(
                list(cmd), 127, b"", str(exc).encode("utf-8", errors="replace")
            )

    def scopeKey(self, target_dir: Optional[str | Path] = None) -> str:
        """Map target_dir inside agent_root to a safe flat secret stem."""
        resolved = (
            Path(target_dir).expanduser().resolve()
            if target_dir is not None
            else self.agent_root
        )
        if resolved == self.agent_root:
            return "root"
        try:
            rel = resolved.relative_to(self.agent_root).as_posix()
        except ValueError:
            rel = resolved.name or "external"
        cleaned = rel.strip("/").replace("/", "__").replace(".", "_")
        return cleaned or "root"

    def secretPath(self, target_dir: Optional[str | Path] = None) -> Path:
        """Return resolved 0600 JSON file path for target_dir scope."""
        return self.secrets_dir / f"{self.scopeKey(target_dir)}.json"

    @classmethod
    def legacyPath(cls, target_dir: str | Path) -> Path:
        """Return legacy in-tree .env.json path inside target_dir."""
        return Path(target_dir).expanduser().resolve() / cls.LEGACY_FILENAME

    def _isTrackedRepoPath(self, candidate: Path) -> bool:
        """Return True when candidate sits inside tracked agent_root paths."""
        resolved = candidate.expanduser().resolve()
        data_local = (self.agent_root / "data" / "local").resolve()
        if resolved == data_local or resolved.is_relative_to(data_local):
            return False
        return resolved == self.agent_root or resolved.is_relative_to(
            self.agent_root
        )

    def defaultArchivePath(
        self, archive_path: Optional[str | Path] = None
    ) -> Path:
        """Resolve encrypted secrets.age destination under METACLAW_CONFIG."""
        dest = (
            Path(archive_path).expanduser().resolve()
            if archive_path is not None
            else (
                HostPaths.resolveConfigDir(
                    self.agent_root, environ=self.environ
                )
                / self.ARCHIVE_FILENAME
            ).resolve()
        )
        if self._isTrackedRepoPath(dest):
            raise ValueError(
                f"Secret archive path must stay outside tracked repo: {dest}"
            )
        return dest

    def ensureDir(self) -> Path:
        """Create isolated secrets store directory with 0700 permissions."""
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.secrets_dir.mkdir(parents=True, exist_ok=True)
        for folder in (self.base_dir, self.secrets_dir):
            try:
                os.chmod(folder, self.DIR_MODE)
            except OSError:
                pass
        return self.secrets_dir

    @staticmethod
    def _readDict(file_path: Path) -> Dict[str, Any]:
        """Read a UTF-8 JSON object from file_path, returning empty dict on error."""
        if not file_path.is_file():
            return {}
        try:
            loaded = platform.AtomicUtf8Io.readJson(
                file_path, default={}, missing_ok=True
            )
        except (OSError, ValueError):
            return {}
        return dict(loaded) if isinstance(loaded, dict) else {}

    def loadScope(
        self,
        target_dir: Optional[str | Path] = None,
        migrate_legacy: bool = False,
        delete_legacy: bool = False,
    ) -> Dict[str, Any]:
        """Load secrets for target_dir, optionally migrating legacy .env.json."""
        resolved_dir = (
            Path(target_dir).expanduser().resolve()
            if target_dir is not None
            else self.agent_root
        )
        sec_path = self.secretPath(resolved_dir)
        leg_path = self.legacyPath(resolved_dir)
        stored = self._readDict(sec_path)
        legacy = self._readDict(leg_path)
        merged: Dict[str, Any] = {**legacy, **stored}
        if migrate_legacy and legacy:
            self.saveScope(
                resolved_dir, merged, remove_legacy=delete_legacy
            )
        elif delete_legacy and leg_path.is_file():
            leg_path.unlink(missing_ok=True)
        return merged

    def saveScope(
        self,
        target_dir: Optional[str | Path],
        values: Mapping[str, Any],
        remove_legacy: bool = False,
    ) -> Path:
        """Persist secrets atomically with 0600 mode and optional legacy cleanup."""
        resolved_dir = (
            Path(target_dir).expanduser().resolve()
            if target_dir is not None
            else self.agent_root
        )
        self.ensureDir()
        sec_path = self.secretPath(resolved_dir)
        rendered = json.dumps(dict(values), indent=2) + "\n"
        platform.AtomicUtf8Io.writeTextAtomic(
            sec_path, rendered, posix_mode=self.FILE_MODE
        )
        try:
            os.chmod(sec_path, self.FILE_MODE)
        except OSError:
            pass
        if remove_legacy:
            self.legacyPath(resolved_dir).unlink(missing_ok=True)
        return sec_path

    def deleteScope(
        self,
        target_dir: Optional[str | Path] = None,
        remove_legacy: bool = True,
    ) -> bool:
        """Delete stored secrets for target_dir and optional legacy .env.json."""
        resolved_dir = (
            Path(target_dir).expanduser().resolve()
            if target_dir is not None
            else self.agent_root
        )
        removed = False
        sec_path = self.secretPath(resolved_dir)
        if sec_path.is_file():
            sec_path.unlink()
            removed = True
        if remove_legacy:
            leg_path = self.legacyPath(resolved_dir)
            if leg_path.is_file():
                leg_path.unlink()
                removed = True
        return removed

    def migrateTree(self, delete_legacy: bool = False) -> Dict[str, Any]:
        """Migrate all in-tree .env.json files into isolated 0600 storage."""
        candidates: List[Path] = []
        root_leg = self.legacyPath(self.agent_root)
        if root_leg.is_file():
            candidates.append(self.agent_root)
        services_dir = self.agent_root / "services"
        if services_dir.is_dir():
            for svc_cat in sorted(services_dir.iterdir()):
                if not svc_cat.is_dir() or svc_cat.is_symlink():
                    continue
                for prov_dir in sorted(svc_cat.iterdir()):
                    if not prov_dir.is_dir() or prov_dir.is_symlink():
                        continue
                    if self.legacyPath(prov_dir).is_file():
                        candidates.append(prov_dir)

        migrated: List[str] = []
        for scope_dir in candidates:
            merged = self.loadScope(
                scope_dir, migrate_legacy=True, delete_legacy=delete_legacy
            )
            if merged:
                migrated.append(self.scopeKey(scope_dir))
        return {
            "secrets_dir": str(self.secrets_dir),
            "migrated_scopes": migrated,
            "count": len(migrated),
            "deleted_legacy": bool(delete_legacy),
        }

    def backupArchive(
        self,
        recipient: Optional[str] = None,
        recipients_file: Optional[str | Path] = None,
        archive_path: Optional[str | Path] = None,
    ) -> Dict[str, Any]:
        """Encrypt all 0600 secret scopes via age into METACLAW_CONFIG."""
        clean_rec = str(
            recipient or self.environ.get("METACLAW_AGE_RECIPIENT") or ""
        ).strip()
        raw_rfile = (
            str(recipients_file)
            if recipients_file is not None
            else str(self.environ.get("METACLAW_AGE_RECIPIENTS_FILE") or "")
        ).strip()
        if not clean_rec and not raw_rfile:
            raise ValueError(
                "age recipient or recipients_file is required for backup."
            )

        cmd: List[str] = ["age", "-a"]
        if clean_rec:
            cmd.extend(["-r", clean_rec])
        if raw_rfile:
            rfile_path = Path(raw_rfile).expanduser().resolve()
            if not rfile_path.is_file():
                raise FileNotFoundError(
                    f"age recipients file not found: {rfile_path}"
                )
            cmd.extend(["-R", str(rfile_path)])

        dest = self.defaultArchivePath(archive_path)
        scopes: Dict[str, Dict[str, Any]] = {}
        if self.secrets_dir.is_dir():
            for item in sorted(self.secrets_dir.glob("*.json")):
                if self.SCOPE_KEY_RE.match(item.stem):
                    data = self._readDict(item)
                    if data:
                        scopes[item.stem] = data

        payload_bytes = (
            json.dumps(
                {"schema_version": 1, "scopes": scopes},
                indent=2,
                sort_keys=True,
            )
            + "\n"
        ).encode("utf-8")
        res = self._age_runner(cmd, payload_bytes)
        if res.returncode != 0 or not res.stdout:
            err = (res.stderr or b"").decode("utf-8", errors="replace").strip()
            raise RuntimeError(
                f"age encryption failed (rc={res.returncode}): {err}"
            )

        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp_dest = dest.parent / f".{dest.name}.tmp"
        tmp_dest.write_bytes(res.stdout)
        try:
            os.chmod(tmp_dest, self.FILE_MODE)
        except OSError:
            pass
        os.replace(tmp_dest, dest)
        return {
            "archive_path": str(dest),
            "backed_up_scopes": sorted(scopes.keys()),
            "count": len(scopes),
        }

    def restoreArchive(
        self,
        identity_file: Optional[str | Path] = None,
        archive_path: Optional[str | Path] = None,
        overwrite: bool = True,
    ) -> Dict[str, Any]:
        """Decrypt an age archive back into mode 0600 per-scope secret files."""
        src = self.defaultArchivePath(archive_path)
        if not src.is_file():
            raise FileNotFoundError(f"Secret archive not found: {src}")

        raw_id = (
            str(identity_file)
            if identity_file is not None
            else str(self.environ.get("METACLAW_AGE_IDENTITY") or "")
        ).strip()
        id_path = (
            Path(raw_id).expanduser().resolve()
            if raw_id
            else (self.base_dir / "age.key").resolve()
        )
        if not id_path.is_file():
            raise FileNotFoundError(
                f"age identity key file not found: {id_path}"
            )

        res = self._age_runner(
            ["age", "-d", "-i", str(id_path)], src.read_bytes()
        )
        if res.returncode != 0:
            err = (res.stderr or b"").decode("utf-8", errors="replace").strip()
            raise RuntimeError(
                f"age decryption failed (rc={res.returncode}): {err}"
            )

        loaded = json.loads(res.stdout.decode("utf-8"))
        raw_scopes = (
            loaded.get("scopes") if isinstance(loaded, Mapping) else None
        )
        if not isinstance(raw_scopes, Mapping):
            raise ValueError(f"Invalid secret archive schema in {src}")

        self.ensureDir()
        restored: List[str] = []
        for scope_key in sorted(raw_scopes.keys()):
            values = raw_scopes[scope_key]
            if not self.SCOPE_KEY_RE.match(str(scope_key)) or not isinstance(
                values, Mapping
            ):
                continue
            sec_file = self.secrets_dir / f"{scope_key}.json"
            if not overwrite and sec_file.is_file():
                continue
            rendered = json.dumps(dict(values), indent=2) + "\n"
            platform.AtomicUtf8Io.writeTextAtomic(
                sec_file, rendered, posix_mode=self.FILE_MODE
            )
            try:
                os.chmod(sec_file, self.FILE_MODE)
            except OSError:
                pass
            restored.append(str(scope_key))

        return {
            "archive_path": str(src),
            "restored_scopes": restored,
            "count": len(restored),
        }
