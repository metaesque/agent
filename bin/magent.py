#!/usr/bin/env python3
"""Zero-CWD Meta(Agent) CLI entrypoint for cluster sync, setup, and diagnostics."""

import argparse
import importlib.util
import inspect
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # HostPaths  # noqa: E402

SUBCOMMAND_SCRIPTS: Dict[str, Tuple[str, str]] = {
    "status": (
        "cluster_status.py",
        "Verify cluster Git SHA parity and optional service health.",
    ),
    "pull": (
        "pull_sync.py",
        "Fast-forward cluster Git worktrees, sync config, and check SHA parity.",
    ),
    "setup": (
        "cluster_setup.py",
        "Profile cluster hardware topology and configure 0600 secrets.",
    ),
    "orchestrate": (
        "orchestrate.py",
        "Reconcile local node service symlinks and .env.cluster DNS.",
    ),
    "symlinks": (
        "orchestrate.py",
        "Alias for orchestrate local service symlink reconciliation.",
    ),
    "env": (
        "env_instantiate.py",
        "Instantiate .env templates or migrate legacy secrets to SecretStore.",
    ),
    "todo": (
        "todo.py",
        "Display roadmap and validate service taxonomy metadata.",
    ),
}


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD top-level argument parser for magent."""
    lines = [
        "Available subcommands:",
        "  doctor        Inspect zero-CWD HostPaths, secrets root, and node state.",
        "  secrets       Encrypt or restore mode 0600 SecretStore scopes via age.",
    ]
    for sub_name, (_script, summary_txt) in SUBCOMMAND_SCRIPTS.items():
        lines.append(f"  {sub_name:<12}  {summary_txt}")
    parser = argparse.ArgumentParser(
        prog="magent",
        description="Zero-CWD Meta(Agent) cluster and service orchestration CLI.",
        epilog="\n".join(lines),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--agent-root",
        default=None,
        help="Optional explicit override for the Meta(Agent) project directory.",
    )
    parser.add_argument(
        "subcommand",
        nargs="?",
        default=None,
        metavar="SUBCOMMAND",
        help=(
            "Target subcommand (doctor, secrets, status, pull, setup, "
            "orchestrate, env, todo)."
        ),
    )
    parser.add_argument(
        "args",
        nargs=argparse.REMAINDER,
        help="Trailing arguments forwarded to the selected subcommand.",
    )
    return parser


def collectDoctorReport(agent_root: Path) -> Dict[str, Any]:
    """Build zero-CWD HostPaths and local readiness dictionary for agent_root."""
    resolved = Path(agent_root).expanduser().resolve()
    venv_py = resolved / "bin" / ".venv" / "bin" / "python"
    prof_path = core.HostPaths.resolveProfilePath(resolved)
    checks = {
        "project_json": (resolved / "project.json").is_file(),
        "planes_json": (resolved / ".planes.json").is_file(),
        "tiers_json": (resolved / ".tiers.json").is_file(),
        "services_dir": (resolved / "services").is_dir(),
    }
    return {
        "ok": all(checks.values()),
        "agent_root": str(resolved),
        "projects_root": str(core.HostPaths.resolveProjectsDir(resolved)),
        "parent_dir": str(core.HostPaths.resolveParentDir(resolved)),
        "workspace_dir": str(core.HostPaths.resolveWorkspace(resolved)),
        "config_dir": str(core.HostPaths.resolveConfigDir(resolved)),
        "external_dir": str(core.HostPaths.resolveExternalDir(resolved)),
        "secrets_dir": str(core.HostPaths.resolveSecretsDir()),
        "state_dir": str(core.HostPaths.resolveStateDir(resolved)),
        "agent_state_dir": str(core.HostPaths.resolveAgentStateDir(resolved)),
        "profile_path": str(prof_path),
        "nested_in_projects": core.HostPaths.isNestedInProjects(resolved),
        "profile_present": prof_path.is_file(),
        "venv_present": venv_py.is_file(),
        "checks": checks,
    }


def runDoctor(agent_root: Path, argv: Sequence[str]) -> int:
    """Execute magent doctor diagnostics and emit human or JSON output."""
    doc_parser = argparse.ArgumentParser(
        prog="magent doctor",
        description="Inspect resolved zero-CWD Meta(Agent) paths and readiness.",
    )
    doc_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON diagnostics.",
    )
    parsed = doc_parser.parse_args(list(argv))
    report = collectDoctorReport(agent_root)
    if parsed.json:
        print(json.dumps(report, indent=2))
        return 0 if report["ok"] else 1
    verdict = "OK" if report["ok"] else "FAIL"
    print(f"[{verdict}] Meta(Agent) zero-CWD environment diagnostics")
    for key in (
        "agent_root",
        "projects_root",
        "parent_dir",
        "workspace_dir",
        "config_dir",
        "external_dir",
        "secrets_dir",
        "state_dir",
        "agent_state_dir",
        "profile_path",
        "nested_in_projects",
        "profile_present",
        "venv_present",
    ):
        print(f"  {key:<19} : {report[key]}")
    return 0 if report["ok"] else 1

def buildSecretsParser() -> argparse.ArgumentParser:
    """Build zero-CWD argument parser for magent secrets backup and restore."""
    sec_parser = argparse.ArgumentParser(
        prog="magent secrets",
        description="Backup or restore mode 0600 SecretStore scopes via age.",
    )
    sub = sec_parser.add_subparsers(dest="action", required=True)

    b_cmd = sub.add_parser(
        "backup",
        help="Encrypt mode 0600 secret scopes into METACLAW_CONFIG/secrets.age.",
    )
    b_cmd.add_argument(
        "-r",
        "--recipient",
        default=None,
        help="Explicit age recipient public key (or METACLAW_AGE_RECIPIENT).",
    )
    b_cmd.add_argument(
        "-R",
        "--recipients-file",
        default=None,
        help="Path to age recipients file (or METACLAW_AGE_RECIPIENTS_FILE).",
    )
    b_cmd.add_argument(
        "-o",
        "--archive",
        default=None,
        help="Override destination secrets.age path outside tracked repo.",
    )
    b_cmd.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON backup summary.",
    )

    r_cmd = sub.add_parser(
        "restore",
        help="Decrypt secrets.age back into mode 0600 SecretStore scopes.",
    )
    r_cmd.add_argument(
        "-i",
        "--identity",
        default=None,
        help="Path to age private identity key (defaults to ~/.config/mxy/agent/age.key).",
    )
    r_cmd.add_argument(
        "-a",
        "--archive",
        default=None,
        help="Override source secrets.age path.",
    )
    r_cmd.add_argument(
        "--no-overwrite",
        action="store_true",
        help="Preserve existing local mode 0600 scope files without overwriting.",
    )
    r_cmd.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON restore summary.",
    )
    return sec_parser


def runSecrets(agent_root: Path, argv: Sequence[str]) -> int:
    """Execute age-encrypted SecretStore backup or restore subcommands."""
    sec_parser = buildSecretsParser()
    if not argv or argv[0] in ("-h", "--help"):
        sec_parser.print_help()
        return 0
    parsed = sec_parser.parse_args(list(argv))
    store = core.SecretStore(agent_root=agent_root)
    try:
        if parsed.action == "backup":
            res = store.backupArchive(
                recipient=parsed.recipient,
                recipients_file=parsed.recipients_file,
                archive_path=parsed.archive,
            )
            verb = "Backed up"
        else:
            res = store.restoreArchive(
                identity_file=parsed.identity,
                archive_path=parsed.archive,
                overwrite=(not bool(parsed.no_overwrite)),
            )
            verb = "Restored"
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        sys.stderr.write(f"FATAL: {exc}\n")
        return 1

    if parsed.json:
        print(json.dumps(res, indent=2))
    else:
        print(
            f"[OK] {verb} {res['count']} SecretStore scope(s) "
            f"({res['archive_path']})."
        )
    return 0

def dispatchScript(
    agent_root: Path, subcommand: str, forwarded: Sequence[str]
) -> int:
    """Load and execute target agent/bin script in-process without CWD drift."""
    script_rel, _desc = SUBCOMMAND_SCRIPTS[subcommand]
    script_path = (agent_root / "bin" / script_rel).resolve()
    if not script_path.is_file():
        sys.stderr.write(f"[ERROR] Missing CLI target: {script_path}\n")
        return 1
    mod_name = f"_magent_cmd_{script_path.stem}"
    spec = importlib.util.spec_from_file_location(mod_name, script_path)
    if spec is None or spec.loader is None:
        sys.stderr.write(f"[ERROR] Unable to load CLI target: {script_path}\n")
        return 1
    module = importlib.util.module_from_spec(spec)
    bin_dir = str(script_path.parent)
    if bin_dir not in sys.path:
        sys.path.insert(0, bin_dir)
    spec.loader.exec_module(module)
    entry_fn = getattr(module, "main", None)
    if not callable(entry_fn):
        return 0
    params = inspect.signature(entry_fn).parameters
    if params:
        rc = entry_fn(list(forwarded))
        return int(rc) if isinstance(rc, int) else 0
    prev_argv = sys.argv[:]
    try:
        sys.argv = [str(script_path), *list(forwarded)]
        rc = entry_fn()
        return int(rc) if isinstance(rc, int) else 0
    finally:
        sys.argv = prev_argv


def _extractRootOverride(
    raw_args: Sequence[str],
) -> Tuple[Optional[str], List[str]]:
    """Strip leading --agent-root override before subcommand dispatch."""
    override: Optional[str] = None
    cleaned: List[str] = []
    idx = 0
    items = list(raw_args)
    while idx < len(items):
        tok = items[idx]
        if tok == "--agent-root" and idx + 1 < len(items):
            override = items[idx + 1]
            idx += 2
            continue
        if tok.startswith("--agent-root="):
            override = tok.split("=", 1)[1]
            idx += 1
            continue
        cleaned.extend(items[idx:])
        break
    return override, cleaned


def runCli(argv: Optional[Sequence[str]] = None) -> int:
    """Parse argv, dispatch requested magent subcommand, and return exit code."""
    raw = list(argv) if argv is not None else sys.argv[1:]
    root_override, rest = _extractRootOverride(raw)
    parser = buildParser()
    if not rest or rest[0] in ("-h", "--help"):
        parser.print_help()
        return 0
    agent_root = (
        Path(root_override).expanduser().resolve()
        if root_override
        else core.HostPaths.inferAgentRoot(__file__)
    )
    subcommand = rest[0]
    forwarded = rest[1:]
    if forwarded and forwarded[0] == "--":
        forwarded = forwarded[1:]
    if subcommand == "doctor":
        return runDoctor(agent_root, forwarded)
    if subcommand == "secrets":
        return runSecrets(agent_root, forwarded)
    if subcommand in SUBCOMMAND_SCRIPTS:
        return dispatchScript(agent_root, subcommand, forwarded)
    sys.stderr.write(
        f"[ERROR] Unknown magent subcommand: {subcommand}. "
        "Run magent --help for usage.\n"
    )
    return 2


def main() -> int:
    """CLI entrypoint returning POSIX exit status."""
    return runCli()


if __name__ == "__main__":
    raise SystemExit(main())
