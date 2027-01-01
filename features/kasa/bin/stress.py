#!/usr/bin/env python3
"""Zero-CWD CPU stress progression runner with VictoriaMetrics power polling."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
from typing import List, Optional, Sequence
import urllib.parse
import urllib.request

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parents[2]
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core, hardware  # Device, HardwareRegistry, HostPaths  # noqa: E402

SSH_BASE_OPTS: List[str] = [
    "ssh",
    "-o",
    "StrictHostKeyChecking=accept-new",
    "-o",
    "LogLevel=ERROR",
]


def getKasaWatts(
    device_alias: str, tsdb_url: Optional[str] = None
) -> Optional[float]:
    """Query VictoriaMetrics for instantaneous kasa_power_watts on device."""
    base_url = (
        tsdb_url.rstrip("/")
        if tsdb_url
        else core.HostPaths.resolveTsdbUrl(
            core.HostPaths.inferAgentRoot(__file__)
        )
    )
    params = urllib.parse.urlencode(
        {"query": f'kasa_power_watts{{device="{device_alias}"}}'}
    )
    try:
        req = urllib.request.Request(f"{base_url}/api/v1/query?{params}")
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        results = (data.get("data") or {}).get("result") or []
        if results:
            return float(results[0]["value"][1])
    except Exception:
        return None
    return None


def _targetAddress(node: hardware.Device) -> str:
    """Resolve SSH target IP or hostname from a HardwareRegistry Device."""
    return str(node.ip or node.name or node.uid)


def getNodeCpuCount(node: hardware.Device) -> int:
    """Determine logical CPU count from ComputeNode metadata or remote nproc."""
    cached = getattr(node, "cpus", None)
    if isinstance(cached, int) and cached > 0:
        return cached
    try:
        res = subprocess.run(
            [*SSH_BASE_OPTS, _targetAddress(node), "nproc"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        out = res.stdout.strip()
        if res.returncode == 0 and out.isdigit():
            return int(out)
    except OSError:
        pass
    return 1


def buildCpuSteps(max_cpus: int) -> List[int]:
    """Build doubling CPU worker progression 1, 2, 4, ... up to max_cpus."""
    steps: List[int] = []
    cur = 1
    while cur < max_cpus:
        steps.append(cur)
        cur *= 2
    if not steps or steps[-1] != max_cpus:
        steps.append(max_cpus)
    return steps


def _fmtWatts(val: Optional[float]) -> str:
    """Format an optional wattage reading for console progression logs."""
    return f"{val:.2f} W" if val is not None else "N/A"


def _runStressStep(
    node: hardware.Device,
    alias: str,
    step_idx: int,
    total_steps: int,
    cpus: int,
    duration: int,
    pause: int,
    tsdb_url: str,
) -> None:
    """Execute one timed stress-ng step while sampling Kasa power telemetry."""
    print(f"\n--- [Step {step_idx}/{total_steps}] {cpus} CPU(s) for {duration}s ---")
    print(
        f"  [T-0s] Power before stress start: "
        f"{_fmtWatts(getKasaWatts(alias, tsdb_url))}"
    )

    cmd = f"stress-ng --cpu {cpus} --timeout {duration}s"
    proc = subprocess.Popen(
        [*SSH_BASE_OPTS, _targetAddress(node), cmd],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    t_start = min(5, max(1, duration // 2))
    time.sleep(t_start)
    print(
        f"  [T+{t_start}s] Power into stress:         "
        f"{_fmtWatts(getKasaWatts(alias, tsdb_url))}"
    )

    rem_stress = duration - (t_start + 5)
    if rem_stress > 0:
        time.sleep(rem_stress)
    print(
        f"  [T-5s] Power before stress end:   "
        f"{_fmtWatts(getKasaWatts(alias, tsdb_url))}"
    )

    time.sleep(5)
    proc.wait()

    t_pause = min(5, max(1, pause // 2))
    time.sleep(t_pause)
    print(
        f"  [Pause+{t_pause}s] Power into pause:      "
        f"{_fmtWatts(getKasaWatts(alias, tsdb_url))}"
    )
    if pause - t_pause > 0:
        time.sleep(pause - t_pause)


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI parser for node CPU stress and wattage progression."""
    parser = argparse.ArgumentParser(
        description="CPU Stress Testing Utility with TSDB Power Monitoring."
    )
    parser.add_argument("--host", required=True, help="Target compute node name.")
    parser.add_argument("--duration", type=int, default=30)
    parser.add_argument("--pause", type=int, default=10)
    parser.add_argument(
        "--tsdb-url", default=None, help="Optional VictoriaMetrics base URL."
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Resolve target compute node and execute doubling CPU stress steps."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    tsdb_url = (
        str(args.tsdb_url).rstrip("/")
        if args.tsdb_url
        else core.HostPaths.resolveTsdbUrl(agent_root)
    )
    registry = hardware.HardwareRegistry(agent_root=agent_root)
    target_node = registry.findNode(args.host)
    if target_node is None:
        sys.stderr.write(
            f"ERROR: Could not resolve compute node '{args.host}' in HardwareRegistry.\n"
        )
        return 1

    alias = target_node.name or args.host
    max_cpus = getNodeCpuCount(target_node)
    steps = buildCpuSteps(max_cpus)
    print(f"Target Host: {alias} | Resolved Max CPUs: {max_cpus} | TSDB: {tsdb_url}")
    print(f"Starting CPU stress progression sequence: {steps}")
    print("=" * 70)
    for idx, cpus in enumerate(steps, 1):
        _runStressStep(
            target_node,
            alias,
            idx,
            len(steps),
            cpus,
            int(args.duration),
            int(args.pause),
            tsdb_url,
        )
    print("\n" + "=" * 70)
    print("Stress testing sequence completed successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
