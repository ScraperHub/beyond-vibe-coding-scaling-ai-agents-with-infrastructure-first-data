"""Compare a live Markdown crawl against the latest stored snapshot."""

from __future__ import annotations

import argparse
import difflib
import hashlib
import os
import sys
from typing import Final
import requests

from circuit_breaker import CrawlResult, evaluate

CRAWLBASE_API_URL: Final = "https://api.crawlbase.com/"
STORAGE_API_URL: Final = "https://api.crawlbase.com/storage"
DEFAULT_TIMEOUT_SECONDS: Final = 90


class ChangeDetectionError(RuntimeError):
    pass


def fetch_markdown(url: str, token: str, timeout: int) -> str:
    try:
        response = requests.get(
            CRAWLBASE_API_URL,
            params={
                "token": token,
                "url": url,
                "format": "md",
                "md_readability": "true",
            },
            timeout=timeout,
            headers={
                "Accept": "text/markdown",
                "Accept-Encoding": "gzip",
                "User-Agent": "crawlbase-change-detection/1.0",
            },
        )
    except requests.RequestException as exc:
        raise ChangeDetectionError(f"Live crawl failed: {exc}") from exc

    decision = evaluate(
        CrawlResult(
            url=url,
            http_status=response.status_code,
            cb_status=response.headers.get("cb_status"),
            body=response.text,
            content_type=response.headers.get("Content-Type", ""),
        )
    )
    if not decision.allowed:
        raise ChangeDetectionError(decision.reason)
    return response.text


def fetch_stored_markdown(url: str, token: str, timeout: int) -> str | None:
    try:
        response = requests.get(
            STORAGE_API_URL,
            params={"token": token, "url": url},
            timeout=timeout,
            headers={"User-Agent": "crawlbase-change-detection/1.0"},
        )
    except requests.RequestException as exc:
        raise ChangeDetectionError(f"Storage lookup failed: {exc}") from exc

    if response.status_code == 404:
        return None
    if response.status_code != 200:
        raise ChangeDetectionError(
            f"Storage returned HTTP {response.status_code}: {response.text[:200]}"
        )

    payload = response.json()
    body = payload.get("body", "")
    if not isinstance(body, str) or not body.strip():
        raise ChangeDetectionError("Stored record has no body field.")
    return body


def summarize_diff(previous: str, current: str, max_lines: int = 5) -> list[str]:
    previous_lines = previous.splitlines()
    current_lines = current.splitlines()
    diff = list(
        difflib.unified_diff(
            previous_lines,
            current_lines,
            fromfile="stored",
            tofile="live",
            lineterm="",
        )
    )
    if not diff:
        return []
    added = [line[1:] for line in diff if line.startswith("+") and not line.startswith("+++")]
    removed = [line[1:] for line in diff if line.startswith("-") and not line.startswith("---")]
    bullets: list[str] = []
    if removed:
        bullets.append(f"Removed or changed: {removed[0][:120]}")
    if added:
        bullets.append(f"Added or updated: {added[0][:120]}")
    if len(bullets) < max_lines and len(diff) > 2:
        bullets.append(f"Diff hunks: {len([l for l in diff if l.startswith('@@')])}")
    return bullets[:max_lines]


def compare_snapshots(previous: str, current: str) -> None:
    prev_hash = hashlib.sha256(previous.encode("utf-8")).hexdigest()
    curr_hash = hashlib.sha256(current.encode("utf-8")).hexdigest()
    if prev_hash == curr_hash:
        print("UNCHANGED")
        return

    bullets = summarize_diff(previous, current)
    if not bullets:
        print("UNCHANGED")
        return

    print("CHANGED")
    for bullet in bullets:
        print(f"- {bullet}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Detect meaningful page changes vs Crawlbase Storage.",
    )
    parser.add_argument("--url", required=True, help="Page URL to monitor.")
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    args = parser.parse_args()

    token = os.getenv("CRAWLBASE_TOKEN")
    if not token:
        raise ChangeDetectionError("Missing CRAWLBASE_TOKEN environment variable.")

    stored = fetch_stored_markdown(args.url, token, args.timeout)
    current = fetch_markdown(args.url, token, args.timeout)

    if stored is None:
        print("No stored snapshot found. Run ingest.py with store=true first.")
        print(f"Live markdown chars: {len(current)}")
        return 0

    compare_snapshots(stored, current)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ChangeDetectionError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
