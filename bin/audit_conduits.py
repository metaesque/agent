#!/usr/bin/env python3
"""Zero-CWD 3-segment cable, switch, router, WAN, USB hub, and SSD auditor."""

import concurrent.futures
import getpass
import os
import re
import shlex
import socket
import subprocess
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple
import urllib.request
import argparse
import json
from pathlib import Path
import sys
import time
from typing import Any, Dict, Mapping, Optional, Sequence

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core, hardware  # ConduitAuditor, ConduitProber, HostPaths  # noqa: E402


def emitProgress(stream: Optional[Any], label: str, elapsed_s: float) -> None:
    """Delegate progress formatting to hardware.ConduitAuditor."""
    hardware.ConduitAuditor.emitProgress(stream, label, elapsed_s)


def formatNegotiated(
    speed_mbps: Optional[int], kind: str = "net", mtu: Optional[int] = None
) -> str:
    """Delegate link-speed formatting to hardware.ConduitAuditor."""
    return hardware.ConduitAuditor.formatNegotiated(speed_mbps, kind, mtu)



def classifyConduit(
    actual_mbs: Optional[float],
    theo_mbs: float,
    neg_mbps: Optional[int] = None,
    mtu: Optional[int] = None,
    end_a_mbs: Optional[float] = None,
    end_b_mbs: Optional[float] = None,
) -> str:
    """Delegate 3-segment conduit classification to hardware.ConduitAuditor."""
    return hardware.ConduitAuditor.classifyConduit(
        actual_mbs, theo_mbs, neg_mbps, mtu, end_a_mbs, end_b_mbs
    )



def resolveRoceEndpoint(
    iface: str,
    ips: Sequence[str],
    net_root: Path = Path("/sys/class/net"),
    ib_root: Path = Path("/sys/class/infiniband"),
) -> Optional[Dict[str, Any]]:
    """Delegate RoCEv2 endpoint lookup to hardware.ConduitProber."""
    return hardware.ConduitProber(net_root=net_root, ib_root=ib_root).resolveRoceEndpoint(
        iface, ips
    )



def _makeRow(*args: Any, **kwargs: Any) -> Dict[str, Any]:
    """Delegate 3-segment row construction to hardware.ConduitAuditor."""
    return hardware.ConduitAuditor.makeRow(*args, **kwargs)



def renderConduitTable(
    rows: Sequence[Mapping[str, Any]], details: bool = False
) -> str:
    """Delegate TextTable rendering to hardware.ConduitAuditor."""
    return hardware.ConduitAuditor.renderConduitTable(rows, details=details)


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI parser for farm cable, switch, WAN, and SSD audits."""
    parser = argparse.ArgumentParser(
        description="Compare theoretical, negotiated, and actual MB/s across farm conduits."
    )
    parser.add_argument("--sample-mb", type=int, default=None)
    parser.add_argument("--wan-mbps", type=int, default=1000)
    parser.add_argument(
        "--details",
        action="store_true",
        help="Show 160-col 3-segment (END-A/CABLE/END-B) ratings and multi-queue benchmarks.",
    )
    parser.add_argument("--no-progress", action="store_true")
    parser.add_argument("--skip-disk", action="store_true")
    parser.add_argument("--skip-net", action="store_true")
    parser.add_argument("--skip-wan", action="store_true")
    parser.add_argument("--local-only", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--json-local", action="store_true")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Execute local or cluster-wide conduit audit via hardware.ConduitAuditor."""
    args = buildParser().parse_args(argv)
    sample_mb = (
        args.sample_mb
        if args.sample_mb is not None
        else (1024 if args.details else 256)
    )
    if args.json_local:
        payload = hardware.ConduitProber().probeLocalPayload(
            sample_mb, skip_disk=args.skip_disk, details=args.details
        )
        print(json.dumps(payload), flush=True)
        return 0
    pstream = None if args.no_progress else (sys.stderr if args.json else sys.stdout)
    t_all = time.monotonic()
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    auditor = hardware.ConduitAuditor(agent_root=agent_root)
    rows = auditor.collectClusterRows(
        sample_mb=sample_mb,
        skip_disk=args.skip_disk,
        skip_net=args.skip_net,
        skip_wan=args.skip_wan,
        local_only=args.local_only,
        wan_mbps=args.wan_mbps,
        details=args.details,
        pstream=pstream,
    )
    auditor.emitProgress(pstream, "audit complete", time.monotonic() - t_all)
    if args.json:
        print(json.dumps(rows, indent=2), flush=True)
    else:
        if pstream is sys.stdout:
            print("", flush=True)
        print(auditor.renderConduitTable(rows, details=args.details), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
