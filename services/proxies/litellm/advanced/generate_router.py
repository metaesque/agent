#!/usr/bin/env python3
"""Zero-CWD compiler rendering LiteLLM utterance YAML into state router.json."""

import argparse
import json
from pathlib import Path
import random
import sys
from typing import Any, Dict, List, Optional, Sequence
import yaml

_SCRIPT_DIR = Path(__file__).resolve().parent
_PROXY_DIR = _SCRIPT_DIR.parent
_AGENT_ROOT = _PROXY_DIR.parents[2]
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # HostPaths  # noqa: E402


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI argument parser for LiteLLM router compilation."""
    parser = argparse.ArgumentParser(
        description="Compile YAML utterances into LiteLLM router.json."
    )
    parser.add_argument(
        "-i",
        "--input",
        default=None,
        help="Optional explicit input YAML path.",
    )
    parser.add_argument(
        "-o",
        "--output",
        default="router.json",
        help="Output JSON path (relative paths resolve under state/agent).",
    )
    parser.add_argument(
        "-k",
        "--kind",
        default="tiers",
        help="Utterance set kind (tiers, interests, agents).",
    )
    parser.add_argument(
        "-u",
        "--per_route",
        type=int,
        default=1000,
        help="Maximum utterances retained per route.",
    )
    parser.add_argument(
        "-r",
        "--random",
        action="store_true",
        help="Randomly sample utterances when exceeding per_route.",
    )
    parser.add_argument(
        "-t",
        "--threshold",
        type=float,
        default=0.70,
        help="Cosine similarity score threshold for semantic routing.",
    )
    return parser


def resolvePaths(
    args: argparse.Namespace,
) -> tuple[Path, Path]:
    """Resolve input utterance YAML and state-backed output router.json paths."""
    agent_root = core.HostPaths.inferAgentRoot(_PROXY_DIR)
    state_dir = core.HostPaths.resolveTargetStateDir(
        _PROXY_DIR, agent_root=agent_root
    )
    if args.input:
        in_path = Path(args.input).expanduser().resolve()
    else:
        state_cand = state_dir / f"utterances-{args.kind}.yaml"
        in_path = (
            state_cand
            if state_cand.is_file()
            else (_PROXY_DIR / f"utterances-{args.kind}.yaml")
        )

    raw_out = Path(args.output).expanduser()
    out_path = (
        raw_out.resolve()
        if raw_out.is_absolute()
        else (state_dir / raw_out).resolve()
    )
    return in_path, out_path


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Compile selected utterances YAML into router.json idempotently."""
    args = buildParser().parse_args(argv)
    input_file, output_file = resolvePaths(args)
    if not input_file.is_file():
        sys.stderr.write(f"Error: Input file '{input_file}' not found.\n")
        return 1

    try:
        utterances_map = (
            yaml.safe_load(input_file.read_text(encoding="utf-8")) or {}
        )
    except yaml.YAMLError as exc:
        sys.stderr.write(f"Error parsing YAML: {exc}\n")
        return 1

    routes: List[Dict[str, Any]] = []
    if isinstance(utterances_map, dict):
        for model_name, utterances in utterances_map.items():
            if not isinstance(utterances, list):
                print(
                    f"Warning: Utterances for '{model_name}' must be a list. "
                    "Skipping."
                )
                continue
            if len(utterances) > args.per_route:
                selected = (
                    random.sample(utterances, args.per_route)
                    if args.random
                    else utterances[: args.per_route]
                )
            else:
                selected = utterances
            routes.append(
                {
                    "name": model_name,
                    "score_threshold": args.threshold,
                    "utterances": selected,
                }
            )

    router_config = {
        "encoder_type": "litellm",
        "encoder_name": "gemini/gemini-embedding-001",
        "routes": routes,
    }
    new_content = json.dumps(router_config, indent=2) + "\n"

    if output_file.is_file():
        old_content = output_file.read_text(encoding="utf-8")
        if old_content == new_content:
            print(f"No changes detected. {output_file} is up to date.")
            return 0

    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(new_content, encoding="utf-8")
    print(
        f"Successfully generated {output_file} from {input_file} "
        f"containing {len(routes)} routes."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
