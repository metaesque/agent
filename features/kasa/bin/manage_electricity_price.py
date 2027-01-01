#!/usr/bin/env python3
"""Zero-CWD VictoriaMetrics electricity_price_cad_per_kwh management CLI."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Optional, Sequence
import urllib.error
import urllib.request

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parents[2]
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # HostPaths  # noqa: E402

METRIC_NAME = "electricity_price_cad_per_kwh"


def _resolveBaseUrl(override: Optional[str] = None) -> str:
    """Resolve VictoriaMetrics base URL from CLI flag or HostPaths."""
    if override:
        return override.rstrip("/")
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    return core.HostPaths.resolveTsdbUrl(agent_root)


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    """Build and parse CLI arguments for electricity price management."""
    parser = argparse.ArgumentParser(
        description="Manage electricity price metric in VictoriaMetrics."
    )
    parser.add_argument(
        "--price", type=float, help="Price per kWh in CAD (e.g. 0.0845)"
    )
    parser.add_argument(
        "--date",
        type=str,
        default=None,
        help="Effective date YYYY-MM-DD (defaults to current time)",
    )
    parser.add_argument(
        "--dump",
        action="store_true",
        help="Dump all historical price entries in an ASCII table",
    )
    parser.add_argument(
        "--tsdb-url",
        type=str,
        default=None,
        help="Optional VictoriaMetrics base URL override.",
    )
    return parser.parse_args(argv)


def dump_history(vm_base_url: Optional[str] = None) -> None:
    """Query VictoriaMetrics export endpoint and print historical prices."""
    base_url = _resolveBaseUrl(vm_base_url)
    url = f"{base_url}/api/v1/export?match[]={METRIC_NAME}"
    try:
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=10) as resp:
            lines = resp.read().decode("utf-8").strip().split("\n")

            points = []
            for line in lines:
                if not line:
                    continue
                data = json.loads(line)
                values = data.get("values", [])
                timestamps = data.get("timestamps", [])
                for val, ts_ms in zip(values, timestamps):
                    dt = datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc)
                    points.append((dt.strftime("%Y-%m-%d %H:%M:%S UTC"), val))

            if not points:
                print(f"No historical records found for metric '{METRIC_NAME}'.")
                return

            print("+-------------------------+---------------+")
            print("| Effective Date (UTC)    | Price (CAD)   |")
            print("+-------------------------+---------------+")
            for dt_str, val in sorted(points, key=lambda x: x[0]):
                print(f"| {dt_str:<23} | ${val:<12.4f} |")
            print("+-------------------------+---------------+")
    except Exception as exc:
        print(f"ERROR: Failed to dump history from VictoriaMetrics: {exc}")
        sys.exit(1)


def verify_write(
    expected_price: float,
    timestamp_ms: int,
    vm_base_url: Optional[str] = None,
) -> bool:
    """Verify that the submitted electricity price point exists in TSDB."""
    base_url = _resolveBaseUrl(vm_base_url)
    url = f"{base_url}/api/v1/export?match[]={METRIC_NAME}"
    try:
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=10) as resp:
            lines = resp.read().decode("utf-8").strip().split("\n")
            for line in lines:
                if not line:
                    continue
                data = json.loads(line)
                values = data.get("values", [])
                timestamps = data.get("timestamps", [])
                for val, ts_ms in zip(values, timestamps):
                    if (
                        abs(ts_ms - timestamp_ms) < 1000
                        and abs(val - expected_price) < 1e-5
                    ):
                        return True
        return False
    except Exception:
        return False


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Write or dump electricity_price_cad_per_kwh in VictoriaMetrics."""
    args = parse_args(argv)
    base_url = _resolveBaseUrl(args.tsdb_url)

    if args.dump:
        dump_history(base_url)
        return 0

    if args.price is None:
        print("ERROR: Must specify either --price or --dump.")
        return 1

    if args.date:
        try:
            dt = datetime.strptime(args.date, "%Y-%m-%d").replace(
                tzinfo=timezone.utc
            )
            timestamp_ms = int(dt.timestamp() * 1000)
        except ValueError:
            print("ERROR: Date format must be YYYY-MM-DD")
            return 1
    else:
        dt = datetime.now(timezone.utc)
        timestamp_ms = int(dt.timestamp() * 1000)

    payload = f"{METRIC_NAME} {args.price} {timestamp_ms}\n".encode("utf-8")
    import_url = f"{base_url}/api/v1/import/prometheus"
    req = urllib.request.Request(
        import_url, data=payload, headers={"Content-Type": "text/plain"}
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            if resp.status not in (200, 204):
                print(f"ERROR: VictoriaMetrics returned HTTP status {resp.status}")
                return 1
    except urllib.error.URLError as exc:
        print(f"ERROR: Failed to write to VictoriaMetrics at {import_url}: {exc}")
        return 1

    date_str = args.date if args.date else dt.strftime("%Y-%m-%d")
    print(f"[Write] Submitted ${args.price:.4f} CAD/kWh for [{date_str}]. Verifying...")
    if verify_write(args.price, timestamp_ms, base_url):
        print(
            f"SUCCESS: Verified write against VictoriaMetrics for timestamp [{date_str}]."
        )
        return 0
    print(
        "FATAL: Verification failed! VictoriaMetrics did not return the written data point."
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
