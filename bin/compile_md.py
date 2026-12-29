#!/usr/bin/env python3
"""Zero-CWD CLI compiling service taxonomy Markdown catalogs and HTML guides."""

import argparse
from pathlib import Path
import sys
from typing import Optional, Sequence

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core, taxonomy  # DocCompiler, HostPaths  # noqa: E402
from mxy.core import platform  # AtomicUtf8Io  # noqa: E402


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI parser for Markdown AST and HTML compilation."""
    parser = argparse.ArgumentParser(
        description="Parse Markdown to AST, render HTML, or build catalog docs."
    )
    parser.add_argument("-i", "--input", help="Input Markdown file path.")
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        help="Optional explicit output HTML path outside tracked worktrees.",
    )
    parser.add_argument(
        "--html", action="store_true", help="Write styled HTML guide."
    )
    parser.add_argument(
        "-s",
        "--setup",
        action="store_true",
        help="Auto-generate PLANES.md, TIERS.md, SERVICES.md, and index.md.",
    )
    return parser


def resolveInputPath(raw_input: str, agent_root: Path) -> Path:
    """Resolve input Markdown path directly or relative to agent_root."""
    cand = Path(raw_input).expanduser()
    if cand.is_file():
        return cand.resolve()
    if not cand.is_absolute():
        in_root = (agent_root / cand).resolve()
        if in_root.is_file():
            return in_root
    return cand.resolve()


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Compile taxonomy Markdown catalogs or render one file to HTML."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    compiler = taxonomy.DocCompiler(agent_root=agent_root)

    if args.setup:
        compiler.compileCatalog()
        print("Setup complete. Auto-generated service markdown files.")
        if not args.input:
            return 0

    if not args.input:
        print("Error: -i/--input is required when not running setup mode.")
        return 1

    in_path = resolveInputPath(args.input, agent_root)
    if args.output:
        if not in_path.is_file():
            print(f"Error: {args.input} not found.")
            return 1
        raw_text = platform.AtomicUtf8Io.readText(in_path)
        compiler.parseAst(raw_text)
        if args.html:
            out_path = Path(args.output).expanduser().resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            html_doc = compiler.toHtml(raw_text, title=in_path.stem)
            platform.AtomicUtf8Io.writeTextAtomic(out_path, html_doc)
        else:
            print(
                f"Parsed {in_path} to AST. "
                "No --html flag provided, skipping HTML generation."
            )
        return 0

    try:
        compiler.compileFile(in_path, write_html=bool(args.html), backup=False)
    except FileNotFoundError as exc:
        print(exc)
        return 1

    if not args.html:
        print(
            f"Parsed {in_path} to AST. "
            "No --html flag provided, skipping HTML generation."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
