#!/usr/bin/env python3
"""Zero-CWD LiteLLM PostgreSQL spend-log query and summary CLI."""

import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys
from typing import Any, List, Mapping, Optional, Sequence
import urllib.parse

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # HostPaths, SecretStore  # noqa: E402

DEFAULT_DB_URL = (
    "postgresql://litellm_app:change_me_to_AUTO_PASSWORD@127.0.0.1:5432/litellm_db"
)


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD argument parser for LiteLLM PostgreSQL spend analysis."""
    parser = argparse.ArgumentParser(
        description="Analyze LiteLLM spend logs from the PostgreSQL database."
    )
    parser.add_argument(
        "--spend",
        action="store_true",
        help="Fetch recent spend log records from LiteLLM PostgreSQL tables.",
    )
    parser.add_argument(
        "--hours",
        type=int,
        default=1,
        help="Lookback window in hours for spend log queries.",
    )
    parser.add_argument(
        "-j",
        "--json",
        action="store_true",
        help="Emit machine-readable JSON array output.",
    )
    return parser


def _loadDotenvFiles(agent_root: Path) -> None:
    """Load evacuated state/agent dotenvs and SecretStore scopes."""
    state_root = core.HostPaths.resolveAgentStateDir(agent_root)
    pg_dir = agent_root / "services" / "reldbs" / "postgres"
    prx_dir = agent_root / "services" / "proxies" / "litellm"

    for env_file in (
        state_root / "services" / "reldbs" / "postgres" / ".env",
        state_root / "services" / "proxies" / "litellm" / ".env",
        state_root / ".env",
        pg_dir / ".env",
        prx_dir / ".env",
        agent_root / ".env",
    ):
        if not env_file.is_file():
            continue
        for raw_line in env_file.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            clean_k = key.strip()
            if clean_k and clean_k not in os.environ:
                os.environ[clean_k] = val.strip().strip("\"'")

    store = core.SecretStore(agent_root=agent_root)
    for scope_dir in (pg_dir, prx_dir, agent_root):
        for key, val in store.loadScope(scope_dir).items():
            if key not in os.environ and val is not None:
                os.environ[str(key)] = str(val)


def _resolveSafeDbUrl(agent_root: Path) -> str:
    """Resolve and URL-encode loopback PostgreSQL connection string."""
    _loadDotenvFiles(agent_root)
    raw_url = os.path.expandvars(
        os.environ.get("ACTIVE_RELDB_URL_PROXY")
        or os.environ.get("DATABASE_URL")
        or DEFAULT_DB_URL
    )
    host_url = raw_url.replace("active-reldb", "127.0.0.1").replace(
        "@localhost:", "@127.0.0.1:"
    )
    try:
        scheme, rest = host_url.split("://", 1)
        creds, target = rest.rsplit("@", 1)
        user, pwd = creds.split(":", 1)
        safe_pwd = urllib.parse.quote_plus(urllib.parse.unquote_plus(pwd))
        return f"{scheme}://{user}:{safe_pwd}@{target}"
    except ValueError:
        return host_url


def _emitSpendRows(
    rows: Sequence[Mapping[str, Any]], hours: int, as_json: bool
) -> None:
    """Format queried LiteLLM spend rows as JSON or aligned text columns."""
    if as_json:
        payload: List[dict] = []
        for row in rows:
            item = dict(row)
            if isinstance(item.get("startTime"), datetime):
                item["startTime"] = item["startTime"].isoformat()
            if item.get("spend") is not None:
                item["spend"] = float(item["spend"])
            payload.append(item)
        print(json.dumps(payload, indent=2))
        return

    print(f"\n--- LiteLLM Proxy Service Spend Logs (Last {hours} Hours) ---\n")
    if not rows:
        print("No logs found.")
        return
    header = (
        f"{'startTime':<25} | {'model':<30} | {'prompt_tokens':<13} | "
        f"{'completion_tokens':<17} | {'total_tokens':<12} | {'spend'}"
    )
    print(header)
    print("-" * len(header))
    for row in rows:
        st_txt = str(row["startTime"])[:23]
        print(
            f"{st_txt:<25} | {str(row['model']):<30} | "
            f"{str(row['prompt_tokens']):<13} | "
            f"{str(row['completion_tokens']):<17} | "
            f"{str(row['total_tokens']):<12} | {str(row['spend'])}"
        )


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Connect to LiteLLM PostgreSQL database and report requested spend window."""
    args = buildParser().parse_args(argv)
    agent_root = core.HostPaths.inferAgentRoot(__file__)
    try:
        import psycopg2
        import psycopg2.extras
    except ImportError:
        sys.stderr.write(
            "FATAL: psycopg2 is not installed in the active Python environment.\n"
        )
        return 1

    safe_db_url = _resolveSafeDbUrl(agent_root)
    try:
        conn = psycopg2.connect(safe_db_url)
        cursor = conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
    except Exception as exc:
        sys.stderr.write(
            f"FATAL: Could not connect to PostgreSQL.\nError: {exc}\n"
        )
        return 1

    try:
        if args.spend:
            cutoff = datetime.now(timezone.utc) - timedelta(hours=args.hours)
            try:
                cursor.execute(
                    'SELECT "startTime", "model", "prompt_tokens", '
                    '"completion_tokens", "total_tokens", "spend" '
                    'FROM "LiteLLM_SpendLogs" WHERE "startTime" >= %s '
                    'ORDER BY "startTime" DESC',
                    (cutoff,),
                )
            except psycopg2.errors.UndefinedTable:
                conn.rollback()
                cursor.execute(
                    'SELECT "startTime", model, prompt_tokens, '
                    "completion_tokens, total_tokens, spend "
                    'FROM litellm_spendlogs WHERE "startTime" >= %s '
                    'ORDER BY "startTime" DESC',
                    (cutoff,),
                )
            _emitSpendRows(cursor.fetchall(), args.hours, bool(args.json))
    finally:
        cursor.close()
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
