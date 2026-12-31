#!/usr/bin/env python3
"""Zero-CWD CLI to render .env files and migrate .env.json secrets."""

import os
#!/usr/bin/env python3
"""Zero-CWD CLI to render .env files and migrate .env.json secrets."""

import argparse
import json
from pathlib import Path
import sys
from typing import Dict, Mapping, Optional, Sequence, TextIO

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # EnvInstantiator, HostPaths, SecretStore  # noqa: E402


def _inferTargetDir(
    agent_root: Path,
    explicit_dir: Optional[str],
    environ: Optional[Mapping[str, str]] = None,
) -> Path:
    """Resolve target directory strictly from --dir or agent_root (zero PWD)."""
    _ = environ
    if explicit_dir:
        cand = Path(explicit_dir).expanduser()
        if not cand.is_absolute():
            cand = agent_root / cand
        return cand.resolve()
    return agent_root


def _applySetPairs(
    store: core.SecretStore,
    target_dir: Path,
    pairs: Sequence[str],
    delete_legacy: bool = True,
) -> int:
    """Upsert KEY=VALUE pairs into isolated 0600 SecretStore for target_dir."""
    data = store.loadScope(
        target_dir, migrate_legacy=True, delete_legacy=delete_legacy
    )
    updated = 0
    for item in pairs:
        if "=" not in item:
            continue
        key, val = item.split("=", 1)
        clean_key = key.strip()
        if clean_key:
            data[clean_key] = val
            updated += 1
    store.saveScope(target_dir, data, remove_legacy=delete_legacy)
    return updated

def _applySetStdin(
    store: core.SecretStore,
    target_dir: Path,
    stream: TextIO,
    delete_legacy: bool = True,
) -> int:
    """Read a JSON object from stream and upsert entries into SecretStore."""
    raw = stream.read()
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("--set-stdin requires a JSON object of key/value pairs.")
    data = store.loadScope(
        target_dir, migrate_legacy=True, delete_legacy=delete_legacy
    )
    updated = 0
    for key, val in payload.items():
        clean_key = str(key).strip()
        if clean_key:
            data[clean_key] = "" if val is None else str(val)
            updated += 1
    store.saveScope(target_dir, data, remove_legacy=delete_legacy)
    return updated

def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI argument parser for env_instantiate.py."""
    parser = argparse.ArgumentParser(
        description="Instantiate .env files or manage isolated 0600 secrets."
    )
    parser.add_argument(
        "--dir",
        default=None,
        help="Target service or root directory containing .env.template.",
    )
    parser.add_argument(
        "--set",
        dest="set_pairs",
        action="append",
        default=[],
        metavar="KEY=VAL",
        help="Upsert KEY=VAL into SecretStore for target directory.",
    )
    parser.add_argument(
        "--set-stdin",
        action="store_true",
        help="Read JSON object of KEY/VALUE pairs from stdin into SecretStore.",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Instantiate root and all active symlinked service directories.",
    )
    parser.add_argument(
        "--teardown",
        action="store_true",
        help="Remove rendered .env files instead of creating them.",
    )
    parser.add_argument(
        "--migrate-secrets",
        action="store_true",
        help="Migrate in-tree .env.json secrets into ~/.config/mxy/agent.",
    )
    parser.add_argument(
        "--delete-legacy",
        action="store_true",
        help="Delete legacy in-tree .env.json files during secret migration.",
    )
    parser.add_argument(
        "--keep-legacy",
        action="store_true",
        help="Preserve legacy in-tree .env.json files when writing secrets.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        default=False,
        help="Print generated variables to stdout.",
    )
    return parser

def main(
    argv: Optional[Sequence[str]] = None,
    stdin_stream: Optional[TextIO] = None,
) -> int:
    """Execute .env rendering, teardown, key upserts, or secret migration."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    store = core.SecretStore(agent_root=agent_root)

    if args.migrate_secrets:
        res = store.migrateTree(delete_legacy=bool(args.delete_legacy))
        mode_note = "deleted legacy" if res["deleted_legacy"] else "kept legacy"
        print(
            f"[SecretStore] Migrated {res['count']} scope(s) to "
            f"{res['secrets_dir']} ({mode_note})."
        )
        return 0

    target_dir = _inferTargetDir(agent_root, args.dir)
    did_upsert = False
    if args.set_pairs:
        _applySetPairs(
            store,
            target_dir,
            args.set_pairs,
            delete_legacy=(not bool(args.keep_legacy)),
        )
        did_upsert = True
    if args.set_stdin:
        _applySetStdin(
            store,
            target_dir,
            stdin_stream if stdin_stream is not None else sys.stdin,
            delete_legacy=(not bool(args.keep_legacy)),
        )
        did_upsert = True
    if did_upsert:
        if not args.all and not (target_dir / ".env.template").is_file():
            return 0
        if not args.all and not args.verbose and not args.teardown:
            return 0

    inst = core.EnvInstantiator(
        agent_root=agent_root,
        secret_store=store,
        keep_legacy_json=bool(args.keep_legacy),
    )
    if args.all:
        inst.instantiateAll(teardown=bool(args.teardown), verbose=bool(args.verbose))
        return 0

    inst.instantiateDir(
        target_dir, teardown=bool(args.teardown), verbose=bool(args.verbose)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
