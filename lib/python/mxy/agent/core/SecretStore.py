"""Isolated 0600 JSON secret store outside agent workspace mounts."""

import os
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

from mxy.core import platform  # AtomicUtf8Io

from .HostPaths import HostPaths


class SecretStore:
    """Manages 0600 per-service secret JSON files in ~/.config/mxy/agent."""

    LEGACY_FILENAME: str = ".env.json"
    SECRETS_SUBDIR: str = "secrets"
    DIR_MODE: int = 0o700
    FILE_MODE: int = 0o600

    def __init__(
        self,
        agent_root: Optional[str | Path] = None,
        secrets_dir: Optional[str | Path] = None,
        home_dir: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
    ) -> None:
        """Bind agent root, isolated secrets directory, and environment seam."""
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
        import json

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
