#!/usr/bin/env python3
"""Zero-CWD OpenClaw GitHub releases analyzer writing into state/agent."""

import argparse
import os
from pathlib import Path
import re
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple
import requests

_SCRIPT_DIR = Path(__file__).resolve().parent
_AGENT_ROOT = _SCRIPT_DIR.parent
for _py_dir in (
    _AGENT_ROOT / "lib" / "python",
    _AGENT_ROOT.parent / "core" / "lib" / "python",
):
    if _py_dir.is_dir() and str(_py_dir) not in sys.path:
        sys.path.insert(0, str(_py_dir))

from mxy.agent import core  # HostPaths  # noqa: E402

RELEVANT_KEYWORDS = re.compile(
    r"\b("
    r"gateway|config|openclaw\.json|plugin|extension|hook|before_model_resolve|"
    r"before_agent_resolve|routing|router|model|provider|litellm|ollama|openai|"
    r"gemini|session|sessions_send|sessions_spawn|sessions_list|sessions_yield|"
    r"subagent|sub-agent|agenttoagent|swarm|tool|loopdetection|sandbox|docker|"
    r"searxng|web_search|web_fetch|browser|memory|context|workspace|soul\.md|"
    r"agents\.md|identity\.md|heartbeat|auth|token|controlui|allowedorigins|"
    r"chatcompletions|http|webhook|update|banner|version|env|timeout|stream|"
    r"thinking|embedding|vector|tui|dashboard|devices"
    r")\b",
    re.IGNORECASE,
)

IRRELEVANT_PREFIXES = re.compile(
    r"^(?:fix|feat|chore|refactor|docs)?\s*(?:\([^)]+\))?:\s*"
    r"(?:ios|macos|android|watchos|whatsapp|telegram|discord|slack|signal|"
    r"imessage|bluebubbles|matrix|msteams|mattermost|line|nostr|twitch|zalo|feishu)\b",
    re.IGNORECASE,
)


def cleanBulletText(text: str) -> str:
    """Strip GitHub PR attribution links and commit hashes from a bullet."""
    text = re.sub(r"\s+by\s+@[A-Za-z0-9_-]+\s+in\s+https?://\S+", "", text)
    text = re.sub(r"\s+in\s+https?://github\.com/\S+/pull/\d+", "", text)
    text = re.sub(r"\s*\(https?://github\.com/\S+\)", "", text)
    text = re.sub(r"\s*\(#\d+\)", "", text)
    text = re.sub(r"\s+Thanks\s+@[A-Za-z0-9_-]+\.?", "", text, flags=re.IGNORECASE)
    return text.strip()


def isRelevantChange(item: str) -> bool:
    """Return True when a changelog bullet affects MetaClaw architecture."""
    if IRRELEVANT_PREFIXES.search(item):
        return False
    return bool(RELEVANT_KEYWORDS.search(item))


def extractSections(
    body_md: str, seen_bullets: Set[str], breaking_only: bool = False
) -> Tuple[List[str], List[str]]:
    """Extract deduplicated Breaking and Changes bullets from release Markdown."""
    breaking: List[str] = []
    changes: List[str] = []
    other_bullets: List[str] = []
    current_section: Optional[str] = None
    change_keys = ("change", "feature", "added", "fix", "what's changed", "highlights")

    for raw_line in (body_md or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        heading_match = re.match(r"^#{1,4}\s+(.*)$", line)
        if heading_match:
            h_text = heading_match.group(1).strip().lower()
            if "breaking" in h_text:
                current_section = "Breaking"
            elif any(k in h_text for k in change_keys):
                current_section = "Changes"
            else:
                current_section = "Other"
            continue

        bullet_match = re.match(r"^[-*+]\s+(.*)$", line)
        if not bullet_match:
            continue
        item = cleanBulletText(bullet_match.group(1))
        if not item or item in seen_bullets:
            continue
        if current_section == "Breaking":
            seen_bullets.add(item)
            breaking.append(item)
        elif not breaking_only or isRelevantChange(item):
            seen_bullets.add(item)
            if current_section == "Changes":
                changes.append(item)
            else:
                other_bullets.append(item)

    if not breaking and not changes and other_bullets:
        changes = other_bullets
    return breaking, changes


def isOfficialStableRelease(rel: Mapping[str, Any]) -> bool:
    """Return True only for official stable vYYYY.M.D releases."""
    if rel.get("prerelease") or rel.get("draft"):
        return False
    tag_name = str(rel.get("tag_name") or "").strip()
    rel_name = str(rel.get("name") or "").strip()
    if "beta" in tag_name.lower() or "beta" in rel_name.lower():
        return False
    return bool(re.match(r"^v?\d{4}\.\d+\.\d+(?:-\d+)?$", tag_name))


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD CLI parser for OpenClaw GitHub release extraction."""
    parser = argparse.ArgumentParser(
        description="Parse OpenClaw GitHub releases via the GitHub REST API."
    )
    parser.add_argument(
        "-t",
        "--term",
        type=str,
        default="v2026.6.8",
        help="Stopping version term (e.g., 'v2026.6.8').",
    )
    parser.add_argument(
        "-u",
        "--until",
        type=str,
        default="",
        help="Optional upper-bound version term skipping newer releases.",
    )
    parser.add_argument(
        "--include-betas",
        action="store_true",
        help="Include beta and pre-release versions.",
    )
    parser.add_argument(
        "-b",
        "--breaking",
        action="store_true",
        help="Filter output to Breaking and MetaClaw-relevant changes only.",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=str,
        default=None,
        help="Output Markdown path (defaults to state/agent/openclaw_releases.md).",
    )
    parser.add_argument(
        "--agent-root",
        type=str,
        default=None,
        help="Optional explicit override path to agent repository root.",
    )
    return parser


def fetchReleases(
    term: str,
    until: str,
    include_betas: bool,
    breaking_only: bool,
    headers: Mapping[str, str],
) -> List[Dict[str, Any]]:
    """Paginate GitHub releases API and return filtered release blocks."""
    term_clean = term.lstrip("v").strip()
    until_clean = until.lstrip("v").strip() if until else ""
    api_url = "https://" + "api.github.com/repos/openclaw/openclaw/releases"
    blocks: List[Dict[str, Any]] = []
    seen_bullets: Set[str] = set()
    page = 1
    term_found = False
    started = not bool(until_clean)

    while not term_found:
        page_url = f"{api_url}?per_page=100&page={page}"
        print(f"Fetching {page_url}...")
        try:
            response = requests.get(page_url, headers=dict(headers), timeout=30)
            response.raise_for_status()
            releases = response.json()
        except Exception as exc:
            print(f"Error fetching releases: {exc}")
            break
        if not releases:
            print("No additional pages found.")
            break

        for rel in releases:
            tag_name = str(rel.get("tag_name") or "").strip()
            rel_name = str(rel.get("name") or tag_name).strip()
            label = rel_name or tag_name
            if term_clean and (
                term_clean == tag_name.lstrip("v") or term_clean in label
            ):
                print(f"Termination term '{term}' found in '{label}'. Stopping.")
                term_found = True
                break
            if until_clean and not started:
                if until_clean == tag_name.lstrip("v") or until_clean in label:
                    started = True
                else:
                    continue
            if not include_betas and not isOfficialStableRelease(rel):
                continue
            breaking, changes = extractSections(
                str(rel.get("body") or ""), seen_bullets, breaking_only=breaking_only
            )
            if breaking or changes:
                blocks.append(
                    {
                        "version": label,
                        "tag": tag_name,
                        "published_at": str(rel.get("published_at") or ""),
                        "Breaking": breaking,
                        "Changes": changes,
                    }
                )
        if len(releases) < 100:
            break
        page += 1
    return blocks


def renderReleasesMarkdown(blocks: Sequence[Mapping[str, Any]]) -> str:
    """Render collected OpenClaw release blocks into Markdown text."""
    lines: List[str] = []
    for block in blocks:
        pub = str(block.get("published_at") or "")
        pub_str = f" ({pub[:10]})" if pub else ""
        lines.append(f"# Release: {block['version']}{pub_str}")
        lines.append("")
        if block.get("Breaking"):
            lines.append("## Breaking")
            lines.append("")
            for item in block["Breaking"]:
                lines.append(f"- {item}")
            lines.append("")
        if block.get("Changes"):
            lines.append("## Changes")
            lines.append("")
            for item in block["Changes"]:
                lines.append(f"- {item}")
            lines.append("")
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Fetch OpenClaw GitHub releases and write Markdown under state/agent."""
    args = buildParser().parse_args(argv)
    agent_root = (
        Path(args.agent_root).expanduser().resolve()
        if args.agent_root
        else core.HostPaths.inferAgentRoot(__file__)
    )
    output_path = (
        Path(args.output).expanduser().resolve()
        if args.output
        else core.HostPaths.resolveAgentStateDir(agent_root)
        / "openclaw_releases.md"
    )
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "MetaClaw-Release-Analyzer",
    }
    github_token = os.environ.get("GITHUB_TOKEN")
    if github_token:
        headers["Authorization"] = f"Bearer {github_token}"

    blocks = fetchReleases(
        term=args.term,
        until=args.until,
        include_betas=bool(args.include_betas),
        breaking_only=bool(args.breaking),
        headers=headers,
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(renderReleasesMarkdown(blocks), encoding="utf-8")
    print(
        f"Successfully generated {output_path} with {len(blocks)} "
        "official release blocks."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
