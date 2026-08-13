"""Ingest URLs as stored Markdown snapshots (storage-first agent memory)."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Final

import requests

from circuit_breaker import CircuitDecision, CrawlResult, evaluate

CRAWLBASE_API_URL: Final = "https://api.crawlbase.com/"
DEFAULT_TIMEOUT_SECONDS: Final = 90
DEFAULT_MANIFEST: Final = Path("output/manifest.json")


class IngestError(RuntimeError):
    pass


def load_urls(path: Path) -> list[str]:
    urls: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            urls.append(line)
    if not urls:
        raise IngestError(f"No URLs found in {path}")
    return urls


def crawl_and_store(
    url: str,
    token: str,
    timeout: int,
) -> tuple[requests.Response, CircuitDecision]:
    try:
        response = requests.get(
            CRAWLBASE_API_URL,
            params={
                "token": token,
                "url": url,
                "format": "md",
                "md_readability": "true",
                "store": "true",
            },
            timeout=timeout,
            headers={
                "Accept": "text/markdown",
                "Accept-Encoding": "gzip",
                "User-Agent": "crawlbase-agent-ingest/1.0",
            },
        )
    except requests.RequestException as exc:
        raise IngestError(f"Request failed for {url}: {exc}") from exc

    result = CrawlResult(
        url=url,
        http_status=response.status_code,
        cb_status=response.headers.get("cb_status"),
        body=response.text,
        content_type=response.headers.get("Content-Type", ""),
        rid=response.headers.get("rid"),
    )
    decision = evaluate(result, stored_only=True)
    return response, decision


def build_manifest_entry(
    url: str,
    response: requests.Response,
    decision: CircuitDecision,
) -> dict[str, object]:
    body = response.text or ""
    return {
        "url": url,
        "rid": response.headers.get("rid"),
        "allowed": decision.allowed,
        "reason": decision.reason,
        "resolved_url": response.headers.get("url"),
        "original_status": response.headers.get("original_status"),
        "cb_status": response.headers.get("cb_status"),
        "stored_at": datetime.now(timezone.utc).isoformat(),
        "body_chars": len(body),
        "approx_tokens": max(1, len(body) // 4),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Store Markdown snapshots via Crawlbase (store=true).",
    )
    parser.add_argument(
        "--urls",
        type=Path,
        default=Path("urls.sample.txt"),
        help="Text file with one URL per line.",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST,
        help="Where to write the ingest manifest JSON.",
    )
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT_SECONDS)
    args = parser.parse_args()

    token = os.getenv("CRAWLBASE_TOKEN")
    if not token:
        raise IngestError("Missing CRAWLBASE_TOKEN environment variable.")

    entries: list[dict[str, object]] = []
    for url in load_urls(args.urls):
        response, decision = crawl_and_store(url, token, args.timeout)
        entry = build_manifest_entry(url, response, decision)
        entries.append(entry)
        status = "stored" if decision.allowed else "rejected"
        print(f"[{status}] {url} -> rid={entry.get('rid')} ({decision.reason})")

    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(entries, indent=2), encoding="utf-8")
    print(f"\nManifest written to {args.manifest}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except IngestError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
