#!/usr/bin/env python3
"""Zero-CWD verifier confirming managed containers and runners have stopped."""

import argparse
import subprocess
from typing import List, Optional, Sequence

OBSERVABILITY_CONTAINERS = frozenset({
    "victorialogs-logger",
    "victoriametrics-tsdb",
    "telegraf-collector",
    "fluentbit-forwarder",
    "grafana-visualizer",
    "grafana-init-visualizer",
    "tailscale-network",
    "signoz-tracer",
})

MANAGED_RUNNER_CONTAINERS = frozenset({
    "vllm-runner",
})

MANAGED_BARE_PROCESSES = ("ollama", "agentbrowser", "vllm", "vllm-runner")


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD argument parser for local shutdown and halt verification."""
    parser = argparse.ArgumentParser(
        description="Verify managed Docker containers and bare-metal runners are stopped."
    )
    parser.add_argument(
        "mode",
        nargs="?",
        choices=("down", "halt"),
        default="down",
        help="Verification mode: full down or observability-preserving halt.",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Check running containers and bare-metal processes against shutdown mode."""
    args = buildParser().parse_args(argv)
    issues: List[str] = []

    try:
        res = subprocess.run(
            ["docker", "ps", "-a", "--format", "{{.Names}}"],
            capture_output=True,
            text=True,
            check=True,
        )
        containers = [c.strip() for c in res.stdout.splitlines() if c.strip()]
        for name in containers:
            if name in MANAGED_RUNNER_CONTAINERS:
                issues.append(f"Leftover runner container: {name}")
                continue
            if args.mode == "halt":
                if (
                    name not in OBSERVABILITY_CONTAINERS
                    and not name.startswith("portainer")
                    and "network" not in name
                ):
                    issues.append(f"Unexpected running container: {name}")
            elif not name.startswith("portainer"):
                issues.append(f"Leftover container: {name}")
    except (FileNotFoundError, subprocess.CalledProcessError):
        pass

    try:
        proc_res = subprocess.run(
            ["ps", "-A", "-o", "comm"], capture_output=True, text=True, check=False
        )
        processes = {ln.strip() for ln in proc_res.stdout.splitlines() if ln.strip()}
        for bare_bin in MANAGED_BARE_PROCESSES:
            if bare_bin in processes:
                issues.append(f"Leftover bare-metal process: {bare_bin}")
    except OSError:
        pass

    label = args.mode.upper()
    if issues:
        print(f"--- SHUTDOWN ANOMALIES DETECTED ({label}) ---")
        for issue in issues:
            print(f" [!] {issue}")
        return 1
    print(f"SUCCESS: Shutdown verified ({label}). No anomalous processes detected.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
