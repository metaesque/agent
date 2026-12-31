"""Zero-CWD service taxonomy loader, validator, destructurer, and file writer."""

import os
from pathlib import Path
import shutil
import sys
import time
from typing import Any, Dict, List, Mapping, Optional, TextIO, Tuple

from mxy.agent import core  # HostPaths
from mxy.core import platform  # AtomicUtf8Io


class ServiceCatalog:
    """Loads, validates, and persists modular service and plane taxonomy JSON."""

    REQUIRED_SERVICE_KEYS: Tuple[str, ...] = (
        "uid",
        "uids",
        "name",
        "names",
        "category",
        "purpose",
    )
    REQUIRED_PROVIDER_KEYS: Tuple[str, ...] = (
        "uid",
        "name",
        "overview",
        "details",
    )

    def __init__(
        self,
        agent_root: Optional[str | Path] = None,
        environ: Optional[Mapping[str, str]] = None,
        stream: Optional[TextIO] = None,
    ) -> None:
        """Bind agent root, environment mapping, output stream, and mtime cache."""
        self.environ: Mapping[str, str] = (
            environ if environ is not None else os.environ
        )
        self.agent_root: Path = (
            Path(agent_root).expanduser().resolve()
            if agent_root is not None
            else core.HostPaths.inferAgentRoot(environ=self.environ)
        )
        self._stream: TextIO = stream if stream is not None else sys.stdout
        self._structure: Optional[Dict[str, Any]] = None
        self._max_mtime: float = -1.0

    def rootDir(self) -> Path:
        """Return resolved agent repository root directory."""
        return self.agent_root

    def _resolveTarget(self, file_path: str | Path) -> Path:
        """Resolve file_path relative to agent_root when not already absolute."""
        cand = Path(file_path).expanduser()
        if cand.is_absolute():
            return cand.resolve()
        return (self.agent_root / cand).resolve()

    def _gatherFiles(self) -> List[Path]:
        """Collect modular JSON taxonomy files while skipping runtime symlinks."""
        files: List[Path] = []
        for top_name in (".tiers.json", ".planes.json"):
            top_path = self.agent_root / top_name
            if top_path.is_file():
                files.append(top_path)

        services_dir = self.agent_root / "services"
        if not services_dir.is_dir():
            return files

        for svc_dir in sorted(services_dir.iterdir()):
            if not svc_dir.is_dir() or svc_dir.is_symlink():
                continue
            svc_json = svc_dir / ".service.json"
            if svc_json.is_file():
                files.append(svc_json)
            for prov_dir in sorted(svc_dir.iterdir()):
                if not prov_dir.is_dir() or prov_dir.is_symlink():
                    continue
                prov_json = prov_dir / ".provider.json"
                if prov_json.is_file():
                    files.append(prov_json)
        return files

    @staticmethod
    def _readServiceDir(svc_dir: Path) -> Optional[Tuple[str, Dict[str, Any]]]:
        """Read one service category folder and its nested provider metadata."""
        svc_json = svc_dir / ".service.json"
        if not svc_json.is_file():
            return None
        try:
            loaded = platform.AtomicUtf8Io.readJson(svc_json, default=None)
        except (OSError, ValueError):
            return None
        if not isinstance(loaded, dict):
            return None

        svc_data = dict(loaded)
        svc_key = str(svc_data.get("uid") or svc_dir.name)
        providers: Dict[str, Dict[str, Any]] = {}
        for prov_dir in sorted(svc_dir.iterdir()):
            if not prov_dir.is_dir() or prov_dir.is_symlink():
                continue
            prov_json = prov_dir / ".provider.json"
            if not prov_json.is_file():
                continue
            try:
                p_loaded = platform.AtomicUtf8Io.readJson(prov_json, default=None)
            except (OSError, ValueError):
                continue
            if isinstance(p_loaded, dict):
                p_copy = dict(p_loaded)
                p_key = str(p_copy.get("uid") or prov_dir.name)
                providers[p_key] = p_copy

        svc_data["providers"] = providers
        return svc_key, svc_data

    def loadStructure(self, force_reload: bool = False) -> Dict[str, Any]:
        """Reconstruct and cache tiers, planes, and services taxonomy fragments."""
        relevant = self._gatherFiles()
        max_mtime = 0.0
        for fpath in relevant:
            try:
                mtime = fpath.stat().st_mtime
            except OSError:
                continue
            if mtime > max_mtime:
                max_mtime = mtime

        if (
            not force_reload
            and self._structure is not None
            and max_mtime <= self._max_mtime
        ):
            return self._structure

        struct: Dict[str, Any] = {"services": {}}
        tiers_path = self.agent_root / ".tiers.json"
        if tiers_path.is_file():
            tiers = platform.AtomicUtf8Io.readJson(tiers_path, default={})
            if isinstance(tiers, dict):
                struct["tiers"] = tiers

        planes_path = self.agent_root / ".planes.json"
        if planes_path.is_file():
            planes = platform.AtomicUtf8Io.readJson(planes_path, default={})
            if isinstance(planes, dict):
                struct["planes"] = planes

        services_dir = self.agent_root / "services"
        if services_dir.is_dir():
            for svc_dir in sorted(services_dir.iterdir()):
                if not svc_dir.is_dir() or svc_dir.is_symlink():
                    continue
                parsed = self._readServiceDir(svc_dir)
                if parsed is not None:
                    struct["services"][parsed[0]] = parsed[1]

        self._structure = struct
        self._max_mtime = max_mtime
        return struct

    def subpath(
        self,
        service: Optional[str] = None,
        provider: Optional[str] = None,
        subdir: Optional[str] = None,
        base: Optional[str] = None,
    ) -> Path:
        """Resolve a service, provider, subdirectory, or file path in agent_root."""
        result = self.agent_root
        if service:
            services = self.loadStructure().get("services") or {}
            sdata = services.get(service)
            if not isinstance(sdata, Mapping) or not sdata.get("uids"):
                raise ValueError(f'Invalid service uid "{service}"')
            result = result / "services" / str(sdata["uids"])
            if provider:
                result = result / str(provider)
        elif subdir:
            result = result / str(subdir)
        if base:
            result = result / str(base)
        return result

    def validate(self, emit: bool = True) -> Dict[str, Any]:
        """Inspect loaded service taxonomy for missing required metadata fields."""
        services = self.loadStructure().get("services") or {}
        issues: List[str] = []
        lines: List[str] = []

        for svc_key in sorted(services):
            lines.append("-" * 80)
            lines.append(f"Service {svc_key}")
            svc_val = services[svc_key]
            missing_svc = [
                k for k in self.REQUIRED_SERVICE_KEYS if not svc_val.get(k)
            ]
            if missing_svc:
                joined = ", ".join(missing_svc)
                issues.append(f"service:{svc_key}:{joined}")
                lines.append(f"  WARN: missing/empty fields: {joined}")

            installed: List[str] = []
            providers = svc_val.get("providers") or {}
            for prov_key in sorted(providers):
                prov_val = providers[prov_key]
                missing_prov = [
                    k for k in self.REQUIRED_PROVIDER_KEYS if not prov_val.get(k)
                ]
                lines.append(f"  Provider {prov_key}")
                prov_dir = self.subpath(service=svc_key, provider=prov_key)
                files = (
                    sorted(p.name for p in prov_dir.iterdir())
                    if prov_dir.is_dir()
                    else []
                )
                if missing_prov:
                    p_joined = ", ".join(missing_prov)
                    issues.append(f"provider:{svc_key}/{prov_key}:{p_joined}")
                    lines.append(f"    missing keys: {p_joined}")
                lines.append(f"    files: {', '.join(files)}")
                if ".env.template" in files:
                    installed.append(prov_key)

            if installed:
                lines.append("")
                lines.append(f"  INSTALLED: {', '.join(sorted(installed))}")

        report = "\n".join(lines) + ("\n" if lines else "")
        if emit and report:
            self._stream.write(report)
        return {"ok": not issues, "issues": issues, "report": report}

    def destructure(
        self, struct_data: Mapping[str, Any], quiet: bool = False
    ) -> List[Path]:
        """Split a monolithic taxonomy mapping into modular JSON fragment files."""
        import json

        written: List[Path] = []
        tiers = struct_data.get("tiers")
        if isinstance(tiers, Mapping) and tiers:
            written.append(
                self.saveFile(
                    ".tiers.json",
                    json.dumps(dict(tiers), indent=2) + "\n",
                    backup=False,
                    quiet=quiet,
                )
            )

        planes = struct_data.get("planes")
        if isinstance(planes, Mapping) and planes:
            written.append(
                self.saveFile(
                    ".planes.json",
                    json.dumps(dict(planes), indent=2) + "\n",
                    backup=False,
                    quiet=quiet,
                )
            )

        services = struct_data.get("services")
        if isinstance(services, Mapping):
            for svc_key, raw_svc in services.items():
                if not isinstance(raw_svc, Mapping):
                    continue
                svc_copy = dict(raw_svc)
                providers = svc_copy.pop("providers", None)
                uids = str(svc_copy.get("uids") or svc_key)
                svc_rel = Path("services") / uids / ".service.json"
                written.append(
                    self.saveFile(
                        svc_rel,
                        json.dumps(svc_copy, indent=2) + "\n",
                        backup=False,
                        quiet=quiet,
                    )
                )
                if isinstance(providers, Mapping):
                    for prov_key, prov_val in providers.items():
                        if not isinstance(prov_val, Mapping):
                            continue
                        prov_rel = (
                            Path("services") / uids / str(prov_key) / ".provider.json"
                        )
                        written.append(
                            self.saveFile(
                                prov_rel,
                                json.dumps(dict(prov_val), indent=2) + "\n",
                                backup=False,
                                quiet=quiet,
                            )
                        )
        self._structure = None
        return written

    def backupFile(
        self, file_path: str | Path, quiet: bool = False
    ) -> Optional[Path]:
        """Move an existing file into state/agent/.versions/ with mtime suffix."""
        target = self._resolveTarget(file_path)
        if not target.is_file():
            return None
        try:
            rel_path = target.relative_to(self.agent_root)
        except ValueError:
            rel_path = Path(target.name)

        mtime = target.stat().st_mtime
        stamp = time.strftime("%Y%m%d%H%M%S", time.localtime(mtime))
        state_dir = core.HostPaths.resolveAgentStateDir(
            self.agent_root, environ=self.environ
        )
        backup_dir = state_dir / ".versions" / rel_path.parent
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / f"{target.name}.{stamp}"
        shutil.move(str(target), str(backup_path))
        if not quiet:
            self._stream.write(f"Backed up {file_path} to {backup_path}\n")
        return backup_path

    def saveFile(
        self,
        file_path: str | Path,
        content: str,
        backup: bool = True,
        quiet: bool = False,
    ) -> Path:
        """Write UTF-8 text atomically to file_path with optional .versions backup."""
        target = self._resolveTarget(file_path)
        if backup and target.is_file():
            self.backupFile(target, quiet=quiet)
        platform.AtomicUtf8Io.writeTextAtomic(target, content)
        if not quiet:
            self._stream.write(f"Wrote updated {file_path}\n")
        return target
