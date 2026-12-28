#!/usr/bin/env python3
"""Zero-CWD headless Playwright scraper for LMArena leaderboard Gradio state."""

import argparse
import asyncio
import json
import re
import sys
from typing import Optional, Sequence

DEFAULT_ARENA_URL = "https://arena.ai/leaderboard"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def buildParser() -> argparse.ArgumentParser:
    """Build zero-CWD argument parser for LMArena leaderboard state extraction."""
    parser = argparse.ArgumentParser(
        description="Fetch and dump embedded Gradio leaderboard JSON from LMArena."
    )
    parser.add_argument(
        "--url",
        default=DEFAULT_ARENA_URL,
        help="Target leaderboard URL to render in headless Chromium.",
    )
    return parser


async def fetchLeaderboard(url: str, async_playwright_fn) -> int:
    """Launch headless Chromium, extract Gradio push payloads, and emit JSON."""
    print(f"Launching headless Chromium to fetch {url}...", file=sys.stderr)
    tag_pat = re.compile(
        "<" + r"script[^>]*>(.*?)</" + "script>", re.DOTALL | re.IGNORECASE
    )
    push_pat = re.compile(r"^\s*self\.__f\.push\((?P<json>.*)\)\s*$", re.DOTALL)

    async with async_playwright_fn() as playwright_ctx:
        browser = await playwright_ctx.chromium.launch(headless=True)
        context = await browser.new_context(user_agent=USER_AGENT)
        page = await context.new_page()
        try:
            await page.goto(url, wait_until="networkidle", timeout=60000)
            print("Page successfully loaded and settled.", file=sys.stderr)
            scripts = tag_pat.findall(await page.content())
            found_data = False
            for block in scripts:
                match = push_pat.match(block)
                if not match:
                    continue
                try:
                    parsed = json.loads(match.group("json"))
                    json.dump(parsed, sys.stdout, indent=2, sort_keys=True)
                    print("\n", file=sys.stdout)
                    found_data = True
                except json.JSONDecodeError as exc:
                    print(
                        f"Warning: Regex matched but JSON parsing failed: {exc}",
                        file=sys.stderr,
                    )
            if not found_data:
                print(
                    "WARNING: No script payloads matched self.__f.push(...).",
                    file=sys.stderr,
                )
        except Exception as exc:
            print(f"ERROR: Failed to load or extract DOM: {exc}", file=sys.stderr)
            return 1
        finally:
            await browser.close()
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Parse CLI arguments, verify Playwright availability, and run extraction."""
    args = buildParser().parse_args(argv)
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        sys.stderr.write(
            "FATAL: Playwright is not installed in the active Python environment.\n"
            "Run: pip install playwright && playwright install chromium\n"
        )
        return 1
    return asyncio.run(fetchLeaderboard(args.url, async_playwright))


if __name__ == "__main__":
    raise SystemExit(main())
