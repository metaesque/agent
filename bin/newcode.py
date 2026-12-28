#!/usr/bin/env python3
"""Zero-CWD legacy manifest packager and delimited file block applier."""

import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Dict, List, Optional, Sequence, Set, TextIO, Tuple

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core, taxonomy  # HostPaths, ServiceCatalog  # noqa: E402

OPEN_DELIM = "====\x3e"
CLOSE_DELIM = "\x3c===="


def _resolvePath(agent_root: Path, raw_path: str) -> Path:
    """Resolve raw_path relative to agent_root unless already absolute."""
    cand = Path(raw_path).expanduser()
    return cand.resolve() if cand.is_absolute() else (agent_root / cand).resolve()


def diffFiles(old_path: Path, new_content: str) -> bool:
    """Print side-by-side diff for old_path and return True when changed."""
    old_content = old_path.read_text(encoding="utf-8", errors="replace")
    if old_content == new_content:
        print(f"No changes detected for {old_path}. Skipping backup and write.")
        return False

    bar = "-" * 80
    print(f"\n{bar}\nDiff for {old_path}:\n{bar}")
    temp_path = Path(f"{old_path}.tmp")
    temp_path.write_text(new_content, encoding="utf-8")
    try:
        subprocess.run(
            [
                "diff",
                "--width=160",
                "--suppress-common-lines",
                "-y",
                str(old_path),
                str(temp_path),
            ],
            check=False,
        )
    except FileNotFoundError:
        print("System 'diff' command not found. Please install it.")
    finally:
        temp_path.unlink(missing_ok=True)
    print(f"{bar}\n")
    return True


def _confirmWrite(prompt_label: str, filename: str, batch: bool) -> bool:
    """Prompt operator to confirm applying or creating filename unless batch."""
    if batch:
        return True
    while True:
        choice = input(f"{prompt_label} {filename}? (y/n/q): ").strip().lower()
        if choice in ("y", "yes"):
            return True
        if choice in ("n", "no"):
            print(f"Skipping {filename}.")
            return False
        if choice in ("q", "quit"):
            print("Aborting processing.")
            raise SystemExit(0)


def processBlock(
    text: str, catalog: taxonomy.ServiceCatalog, batch: bool = False
) -> None:
    """Extract delimited file blocks from text and persist via ServiceCatalog."""
    anchor = "^" + OPEN_DELIM
    pattern = re.compile(
        anchor
        + r"\s*(.*?)\s*"
        + CLOSE_DELIM
        + r"\n(.*?)(?="
        + anchor
        + r"|\Z)",
        re.MULTILINE | re.DOTALL,
    )
    file_contents: Dict[str, str] = {}
    for raw_name, raw_body in pattern.findall(text):
        filename = raw_name.strip().removeprefix("./")
        cleaned = "\n".join(ln.rstrip() for ln in raw_body.splitlines()) + "\n"
        if filename in file_contents:
            bang = "!" * 80
            print(f"\n{bang}")
            print(f"! WARNING: Multiple blocks for '{filename}'; keeping last.")
            print(f"{bang}\n")
        file_contents[filename] = cleaned

    agent_root = catalog.rootDir()
    for filename, content in file_contents.items():
        hashes = "#" * 80
        print(f"\n{hashes}\n# PROCESSING: {filename}\n{hashes}")
        target = _resolvePath(agent_root, filename)
        if target.is_file():
            if diffFiles(target, content) and _confirmWrite(
                "Apply changes to", filename, batch
            ):
                catalog.saveFile(filename, content)
        elif _confirmWrite("Create new file", filename, batch):
            catalog.saveFile(filename, content)


def generateSetupOutput(
    agent_root: Path,
    setup_file: Path,
    output_file: Optional[Path] = None,
    lines_limit: int = 0,
) -> int:
    """Concatenate files listed in setup_file into delimited manifest chunks."""
    if not setup_file.is_file():
        sys.stderr.write(f"Error: Setup file '{setup_file}' not found.\n")
        return 1

    rel_paths = [
        ln.strip()
        for ln in setup_file.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    ]
    out_handle: Optional[TextIO] = None
    file_index = 1
    current_lines = 0

    def rotateOutput() -> None:
        nonlocal out_handle, file_index, current_lines
        if output_file is None:
            return
        if out_handle is not None:
            out_handle.close()
            file_index += 1
            current_lines = 0
        if file_index == 1:
            dest = output_file
        else:
            dest = output_file.with_name(
                f"{output_file.stem}{file_index}{output_file.suffix}"
            )
        dest.parent.mkdir(parents=True, exist_ok=True)
        out_handle = dest.open("w", encoding="utf-8")
        sys.stderr.write(f"Writing to {dest}...\n")

    if output_file is not None:
        rotateOutput()

    try:
        for rel_entry in rel_paths:
            src = _resolvePath(agent_root, rel_entry)
            if not src.is_file():
                sys.stderr.write(
                    f"Warning: File '{rel_entry}' not found. Skipping.\n"
                )
                continue
            header = f"{OPEN_DELIM} {rel_entry} {CLOSE_DELIM}\n"
            body = src.read_text(encoding="utf-8", errors="replace")
            if not body.endswith("\n"):
                body += "\n"
            if out_handle is not None:
                out_handle.write(header + body)
                current_lines += header.count("\n") + body.count("\n")
                if lines_limit > 0 and current_lines >= lines_limit:
                    rotateOutput()
            else:
                sys.stdout.write(header + body)
    finally:
        if out_handle is not None:
            out_handle.close()
    return 0


def _loadManifestIgnores(
    agent_root: Path, input_file: Path
) -> Tuple[Set[str], Set[str], List[re.Pattern[str]]]:
    """Load directory, file, and regex exclusions from .MANIFEST.files.ignore."""
    ignore_dirs: Set[str] = {".git"}
    try:
        rel_in = input_file.relative_to(agent_root).as_posix()
    except ValueError:
        rel_in = input_file.name
    ignore_files: Set[str] = {
        rel_in,
        "tmp/metaclaw.txt",
        "docs/.MANIFEST.files.ignore",
    }
    ignore_patterns: List[re.Pattern[str]] = []

    ignore_path = agent_root / "docs" / ".MANIFEST.files.ignore"
    if not ignore_path.is_file():
        return ignore_dirs, ignore_files, ignore_patterns

    for raw_line in ignore_path.read_text(encoding="utf-8").splitlines():
        line = re.sub(r"\s+#.*$", "", raw_line.strip())
        if not line or line.startswith("#"):
            continue
        if line.startswith("~"):
            ignore_patterns.append(re.compile(line.removeprefix("~")))
        elif line.endswith("/"):
            ignore_dirs.add(line.removesuffix("/"))
        else:
            ignore_dirs.add(line)
            ignore_files.add(line)
    return ignore_dirs, ignore_files, ignore_patterns


def verifyStructure(
    agent_root: Path, input_file: Path, batch: bool = False
) -> None:
    """Compare on-disk files under agent_root against docs/MANIFEST.files."""
    struct_file = agent_root / "docs" / "MANIFEST.files"
    if not struct_file.is_file():
        print("\nWarning: docs/MANIFEST.files not found for verification.")
        return

    expected = {
        ln.strip()
        for ln in struct_file.read_text(encoding="utf-8").splitlines()
        if ln.strip()
    }
    ignore_dirs, ignore_files, ignore_patterns = _loadManifestIgnores(
        agent_root, input_file
    )
    actual: Set[str] = set()
    for root_str, dirs, files in os.walk(agent_root):
        root_p = Path(root_str)
        dirs[:] = [
            d
            for d in dirs
            if (root_p / d).relative_to(agent_root).as_posix() not in ignore_dirs
        ]
        for fname in files:
            rel_p = (root_p / fname).relative_to(agent_root).as_posix()
            if rel_p in ignore_files:
                continue
            if any(pat.search(rel_p) for pat in ignore_patterns):
                continue
            actual.add(rel_p)

    missing = sorted(expected - actual)
    unexpected = sorted(actual - expected)
    bar = "-" * 80
    if missing:
        print(f"\n{bar}\nMissing Expected Files:\n{bar}")
        for item in missing:
            print(f"  - {item}")
    if unexpected and not batch:
        print(f"\n{bar}\nUnexpected Files Found:\n{bar}")
        for item in unexpected:
            ans = input(f"Delete unexpected file '{item}'? (y/N): ").strip().lower()
            if ans in ("y", "yes"):
                (agent_root / item).unlink(missing_ok=True)
                print(f"  -> Deleted {item}")


def applyExecutablePermissions(agent_root: Path) -> None:
    """Apply +x mode bits to paths listed in agent_root/.executable.txt."""
    manifest = agent_root / ".executable.txt"
    if not manifest.is_file():
        return
    for rel_line in manifest.read_text(encoding="utf-8").splitlines():
        cleaned = rel_line.strip()
        if not cleaned:
            continue
        target = _resolvePath(agent_root, cleaned)
        if target.exists():
            os.chmod(target, target.stat().st_mode | 0o111)


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI parser for newcode block packing and unpacking."""
    parser = argparse.ArgumentParser(
        description="Process delimited code blocks or generate manifest packs."
    )
    parser.add_argument("input_file", nargs="?", default=None)
    parser.add_argument("-s", "--setup", default="")
    parser.add_argument("-b", "--batch", action="store_true")
    parser.add_argument("-o", "--output", default="")
    parser.add_argument("-l", "--lines", type=int, default=0)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Execute manifest pack generation or delimited block unpacking."""
    parser = buildParser()
    args = parser.parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    catalog = taxonomy.ServiceCatalog(agent_root=agent_root)

    if args.setup:
        setup_p = _resolvePath(agent_root, args.setup)
        out_p = _resolvePath(agent_root, args.output) if args.output else None
        return generateSetupOutput(agent_root, setup_p, out_p, int(args.lines))

    if not args.input_file:
        parser.print_help()
        return 1

    in_path = _resolvePath(agent_root, args.input_file)
    if not in_path.is_file():
        sys.stderr.write(f"Error: {in_path} not found.\n")
        return 1

    processBlock(
        in_path.read_text(encoding="utf-8"), catalog=catalog, batch=bool(args.batch)
    )
    applyExecutablePermissions(agent_root)
    verifyStructure(agent_root, in_path, batch=bool(args.batch))
    if not args.batch:
        ans = input(f"\nDelete input file '{in_path}'? (y/N): ").strip().lower()
        if ans in ("y", "yes"):
            in_path.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
