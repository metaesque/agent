#!/usr/bin/env python3
"""Zero-CWD viewer for OpenClaw Gateway per-agent JSONL session transcripts."""

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
from typing import Any, Dict, Optional, Sequence

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # HostPaths  # noqa: E402

COLOR_RESET = "\033[0m"
COLOR_HUMAN = "\033[94m"
COLOR_ASSISTANT = "\033[92m"
COLOR_TOOL = "\033[93m"
COLOR_TIME = "\033[90m"
COLOR_ERROR = "\033[91m"


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD argument parser for OpenClaw session transcript viewing."""
    parser = argparse.ArgumentParser(
        description="Render human prompts, assistant replies, and tool calls for an agent."
    )
    parser.add_argument(
        "agent_name",
        metavar="AGENT_NAME",
        help="Agent persona slug under OpenClaw gateway config.",
    )
    parser.add_argument(
        "--agent-root",
        default=None,
        help="Optional explicit override path to agent repository root.",
    )
    parser.add_argument(
        "--state-dir",
        default=None,
        help="Optional explicit OpenClaw state directory override.",
    )
    return parser


def formatTimestamp(ts_str: str) -> str:
    """Convert ISO-8601 UTC timestamp strings into concise YYYY-MM-DD HH:MM:SS."""
    try:
        dt = datetime.strptime(ts_str, "%Y-%m-%dT%H:%M:%S.%fZ")
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return ts_str


def resolveSessionDir(
    agent_name: str,
    agent_root: Path,
    state_dir: Optional[str] = None,
) -> Path:
    """Resolve OpenClaw session directory under state/agent with legacy fallback."""
    openclaw_dir = agent_root / "services" / "gateways" / "openclaw"
    target_state = (
        Path(state_dir).expanduser().resolve()
        if state_dir
        else core.HostPaths.resolveTargetStateDir(openclaw_dir, agent_root)
    )
    state_sessions = target_state / "config" / "agents" / agent_name / "sessions"
    if state_sessions.is_dir():
        return state_sessions
    legacy_sessions = openclaw_dir / "config" / "agents" / agent_name / "sessions"
    if legacy_sessions.is_dir():
        return legacy_sessions
    return state_sessions


def _renderMessageRecord(data: Dict[str, Any], agent_name: str) -> None:
    """Print one user or assistant message record from a session JSONL line."""
    if data.get("type") != "message":
        return
    msg_obj = data.get("message") or {}
    role = msg_obj.get("role")
    timestamp = formatTimestamp(str(data.get("timestamp") or ""))
    if role == "user":
        print(
            f"\n{COLOR_TIME}[{timestamp}]{COLOR_RESET} "
            f"{COLOR_HUMAN}> HUMAN (Prompt){COLOR_RESET}"
        )
        print("-" * 40)
        print(msg_obj.get("content", ""))
        print("-" * 40)
    elif role == "assistant":
        upper = agent_name.upper()
        for item in msg_obj.get("content") or []:
            if not isinstance(item, dict):
                continue
            if item.get("type") == "text":
                print(
                    f"\n{COLOR_TIME}[{timestamp}]{COLOR_RESET} "
                    f"{COLOR_ASSISTANT}> {upper} (Response){COLOR_RESET}"
                )
                print("-" * 40)
                print(item.get("text", ""))
                print("-" * 40)
            elif item.get("type") == "toolCall":
                tool_name = item.get("name", "unknown")
                print(
                    f"\n{COLOR_TIME}[{timestamp}]{COLOR_RESET} "
                    f"{COLOR_TOOL}* {upper} executed tool: {tool_name}{COLOR_RESET}"
                )


def _renderSessionFile(file_path: Path, agent_name: str) -> None:
    """Read and display all message records inside one JSONL session log."""
    print("=" * 80)
    print(f"SESSION ID: {file_path.stem}")
    print("=" * 80)
    try:
        lines = file_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        print(f"{COLOR_ERROR}Error reading file {file_path}: {exc}{COLOR_RESET}\n")
        return
    for line_num, raw_line in enumerate(lines, 1):
        line = raw_line.strip()
        if not line:
            continue
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError:
            print(
                f"{COLOR_ERROR}[Parse Error] Line {line_num}: Invalid JSON{COLOR_RESET}"
            )
            continue
        if isinstance(parsed, dict):
            _renderMessageRecord(parsed, agent_name)
    print("\n")


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Locate OpenClaw session JSONL logs for agent_name and print transcripts."""
    args = buildParser().parse_args(argv)
    agent_root = (
        Path(args.agent_root).expanduser().resolve()
        if args.agent_root
        else core.HostPaths.inferAgentRoot(__file__)
    )
    session_dir = resolveSessionDir(
        args.agent_name, agent_root, state_dir=args.state_dir
    )
    if not session_dir.is_dir():
        print(
            f"{COLOR_ERROR}ERROR: Session directory not found for agent "
            f"'{args.agent_name}'.{COLOR_RESET}"
        )
        print(f"Looked in: {session_dir}")
        return 1

    jsonl_files = sorted(session_dir.glob("*.jsonl"))
    if not jsonl_files:
        print(f"No session logs (*.jsonl) found in {session_dir}")
        return 0

    print(
        f"Found {len(jsonl_files)} session log(s) for agent '{args.agent_name}'.\n"
    )
    for file_path in jsonl_files:
        _renderSessionFile(file_path, args.agent_name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
