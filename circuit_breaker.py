"""Gate crawl responses before they reach an LLM context window."""

from __future__ import annotations

from dataclasses import dataclass


DEFAULT_MAX_BODY_CHARS = 12_000


@dataclass(frozen=True)
class CrawlResult:
    url: str
    http_status: int
    pc_status: str | None
    body: str
    content_type: str
    rid: str | None = None


@dataclass(frozen=True)
class CircuitDecision:
    allowed: bool
    reason: str


def evaluate(
    result: CrawlResult,
    *,
    max_body_chars: int = DEFAULT_MAX_BODY_CHARS,
    expect_markdown: bool = True,
    stored_only: bool = False,
) -> CircuitDecision:
    """Fail closed on bad crawls so agents never ingest poison context."""
    if result.http_status != 200:
        return CircuitDecision(False, f"HTTP status {result.http_status}")

    if result.pc_status and result.pc_status != "200":
        return CircuitDecision(
            False,
            f"Crawlbase pc_status={result.pc_status} (blocked or upstream error)",
        )

    if stored_only:
        if not result.rid:
            return CircuitDecision(False, "store=true crawl missing rid header")
        return CircuitDecision(True, "stored snapshot accepted")

    if not result.body.strip():
        return CircuitDecision(False, "empty body")

    if expect_markdown and not result.content_type.startswith("text/markdown"):
        return CircuitDecision(
            False,
            f"expected markdown, got Content-Type={result.content_type}",
        )

    if len(result.body) > max_body_chars:
        return CircuitDecision(
            False,
            f"body exceeds max_body_chars ({len(result.body)} > {max_body_chars})",
        )

    return CircuitDecision(True, "ok")
