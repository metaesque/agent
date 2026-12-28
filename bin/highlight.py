#!/usr/bin/env python3
"""Zero-CWD ANSI terminal substring highlighter for plain-text log files."""

import argparse
from pathlib import Path
import sys
from typing import Optional, Sequence

COLOR_START = "\033[38;5;208m"
COLOR_END = "\033[0m"


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD argument parser for ANSI log highlighting."""
    parser = argparse.ArgumentParser(
        description="Highlight target substrings inside a text log file."
    )
    parser.add_argument(
        "logfile",
        metavar="LOGFILE",
        help="Path to the log file to print.",
    )
    parser.add_argument(
        "targets",
        nargs="*",
        metavar="TOKEN",
        help="Optional substrings to highlight in ANSI orange.",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Read logfile, highlight requested target tokens, and write to stdout."""
    args = buildParser().parse_args(argv)
    log_path = Path(args.logfile).expanduser()
    if not log_path.is_file():
        sys.stderr.write(f"Error: {args.logfile} not found.\n")
        return 1

    content = log_path.read_text(encoding="utf-8", errors="replace")
    for target in args.targets:
        if target:
            content = content.replace(target, f"{COLOR_START}{target}{COLOR_END}")
    sys.stdout.write(content)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
