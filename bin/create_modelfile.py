#!/usr/bin/env python3
"""Zero-CWD CLI to build and register custom Ollama Modelfile wrappers."""

import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import Optional, Sequence

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # HostPaths  # noqa: E402


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD argument parser for custom Ollama Modelfile creation."""
    parser = argparse.ArgumentParser(
        description="Create a custom Ollama Modelfile wrapper for MetaClaw models."
    )
    parser.add_argument(
        "-b",
        "--base-model",
        required=True,
        help="Original model name (e.g., llama4-scout-q4:109b)",
    )
    parser.add_argument(
        "-n",
        "--new-model",
        required=True,
        help="New custom model name (e.g., metaclaw-llama4-scout)",
    )
    parser.add_argument(
        "-s",
        "--system",
        type=str,
        help="Path to a text file containing the system prompt, or a raw string",
    )
    parser.add_argument(
        "-t", "--temperature", type=float, help="Temperature parameter override"
    )
    parser.add_argument(
        "-c", "--num-ctx", type=int, help="Context window size override"
    )
    parser.add_argument(
        "--stop",
        action="append",
        help="Stop tokens (can be provided multiple times)",
    )
    parser.add_argument(
        "--template",
        type=str,
        help="Path to a text file containing a custom Jinja chat template",
    )
    parser.add_argument(
        "--agent-root",
        type=str,
        default=None,
        help="Optional explicit override path to agent repository root.",
    )
    return parser


def buildModelfile(args: argparse.Namespace) -> str:
    """Assemble Ollama Modelfile text from parsed CLI options."""
    lines = [f"FROM {args.base_model}"]
    if args.temperature is not None:
        lines.append(f"PARAMETER temperature {args.temperature}")
    if args.num_ctx is not None:
        lines.append(f"PARAMETER num_ctx {args.num_ctx}")
    for stop_token in args.stop or []:
        lines.append(f'PARAMETER stop "{stop_token}"')

    if args.system:
        sys_path = Path(args.system).expanduser()
        sys_body = (
            sys_path.read_text(encoding="utf-8")
            if sys_path.is_file()
            else str(args.system)
        )
        lines.append(f'SYSTEM """\n{sys_body}\n"""')

    if args.template:
        tpl_path = Path(args.template).expanduser()
        if not tpl_path.is_file():
            raise FileNotFoundError(f"Template file {args.template} not found.")
        tpl_body = tpl_path.read_text(encoding="utf-8")
        lines.append(f'TEMPLATE """\n{tpl_body}\n"""')

    return "\n".join(lines) + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Generate an ephemeral Modelfile in temp storage and invoke ollama create."""
    args = buildParser().parse_args(argv)
    try:
        modelfile_content = buildModelfile(args)
    except FileNotFoundError as exc:
        print(f"FATAL: {exc}")
        return 1

    agent_root = (
        Path(args.agent_root).expanduser().resolve()
        if args.agent_root
        else core.HostPaths.inferAgentRoot(__file__)
    )
    ollama_path = agent_root / "services" / "runners" / "ollama" / "bin" / "ollama"
    if ollama_path.is_file():
        ollama_bin = str(ollama_path)
    else:
        print(
            f"Warning: Hermetic Ollama binary not found at {ollama_path}. "
            "Falling back to system PATH."
        )
        ollama_bin = "ollama"

    env = os.environ.copy()
    env.setdefault("OLLAMA_HOST", "127.0.0.1:11434")

    safe_name = args.new_model.replace(":", "_").replace("/", "_")
    with tempfile.TemporaryDirectory(prefix="mxy_modelfile_") as tmp_dir:
        modelfile_path = Path(tmp_dir) / f"Modelfile.{safe_name}"
        modelfile_path.write_text(modelfile_content, encoding="utf-8")
        print(f"Generated {modelfile_path}:\n")
        print(modelfile_content)
        print("-" * 80)

        cmd = [ollama_bin, "create", args.new_model, "-f", str(modelfile_path)]
        print(f"Executing: {' '.join(cmd)}")
        try:
            subprocess.run(cmd, env=env, check=True)
        except subprocess.CalledProcessError as exc:
            print(f"\nFAILURE: Model creation failed. {exc}")
            return 1

    print(f"\nSUCCESS: Custom model '{args.new_model}' generated successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
