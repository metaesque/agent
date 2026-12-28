#!/usr/bin/env python3
"""Zero-CWD directory size aggregator for multi-SSD find -ls inventory dumps."""

import argparse
from pathlib import Path
import sys
from typing import Dict, Optional, Sequence


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD argument parser for SSD directory tree size profiling."""
    parser = argparse.ArgumentParser(
        description="Aggregate multi-SSD find -ls dumps into a size-filtered tree."
    )
    parser.add_argument(
        "cluster_file",
        metavar="CLUSTER_FILE",
        help="Path to the find -ls dump file containing # host or SSD headers.",
    )
    parser.add_argument(
        "threshold",
        nargs="?",
        type=int,
        default=250,
        help="Minimum directory size in MiB to display (default: 250).",
    )
    return parser


def _parseClusterDump(cluster_path: Path) -> Dict[str, Dict[str, int]]:
    """Read cluster_path and accumulate rolled-up byte totals per SSD and path."""
    ssd_trees: Dict[str, Dict[str, int]] = {}
    current_ssd = "UNKNOWN_SSD"
    with cluster_path.open("r", encoding="utf-8", errors="ignore") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith("#"):
                current_ssd = line.lstrip("#").strip() or "UNKNOWN_SSD"
                ssd_trees.setdefault(current_ssd, {})
                continue
            parts = line.split()
            if len(parts) < 11:
                continue
            try:
                size_bytes = int(parts[6])
            except ValueError:
                continue
            rel = " ".join(parts[10:])
            if rel.startswith("./"):
                rel = rel[1:]
            if not rel.startswith("/"):
                rel = "/" + rel
            segs = [seg for seg in rel.split("/") if seg]
            bucket = ssd_trees.setdefault(current_ssd, {})
            for depth in range(1, len(segs) + 1):
                dir_key = "/" + "/".join(segs[:depth])
                bucket[dir_key] = bucket.get(dir_key, 0) + size_bytes
    return ssd_trees


def buildTree(cluster_path: Path, min_mb: int = 250) -> int:
    """Aggregate and print directory sizes >= min_mb across each SSD section."""
    try:
        ssd_trees = _parseClusterDump(cluster_path)
    except OSError as exc:
        sys.stderr.write(f"Error reading {cluster_path}: {exc}\n")
        return 1

    for ssd, dirs in ssd_trees.items():
        print("=" * 50)
        print(f"SSD / HOST: {ssd}")
        print("=" * 50)
        for dir_key in sorted(dirs.keys()):
            size_mb = dirs[dir_key] / (1024 * 1024)
            if size_mb < min_mb:
                continue
            indent = "  " * (dir_key.count("/") - 1)
            dir_name = dir_key.rsplit("/", 1)[-1]
            if size_mb > 1024:
                print(f"{indent}|-- {dir_name}/ ({size_mb / 1024:.2f} GB)")
            else:
                print(f"{indent}|-- {dir_name}/ ({size_mb:.0f} MB)")
        print("")
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Parse CLI arguments and print rolled-up SSD directory trees."""
    args = buildParser().parse_args(argv)
    return buildTree(Path(args.cluster_file).expanduser(), min_mb=args.threshold)


if __name__ == "__main__":
    raise SystemExit(main())
