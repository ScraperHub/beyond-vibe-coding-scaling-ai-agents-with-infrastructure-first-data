# Agent Data Plane Demo (Crawlbase)

Reference implementation for an **infrastructure-first** AI agent workflow:

1. **Ingest** pages as Markdown and persist them with `store=true` (no huge payloads in agent context).
2. **Gate** bad crawls with a circuit breaker before any LLM sees them.
3. **Detect changes** by comparing live Markdown against the latest stored snapshot.

The same operations are available in **Claude Desktop** / **Claude Code** via [Crawlbase MCP](https://github.com/crawlbase/crawlbase-mcp).

## Architecture

```text
URL batch
   │
   ▼
circuit_breaker ──reject──► log (403, empty, oversize)
   │
   ▼
Crawlbase (format=md, store=true)
   │
   ▼
Cloud Storage (RID) ◄──── agent reads later via storage_get
```

| Python script | Crawlbase MCP equivalent |
|---------------|--------------------------|
| `ingest.py` | `crawl_markdown` with `store=true` |
| `change_detection.py` | `storage_get` + `crawl_markdown` |
| `circuit_breaker.py` | Agent policy before tool output enters context |

## Prerequisites

- Python 3.10+
- [Crawlbase](https://crawlbase.com/signup) token (`CRAWLBASE_TOKEN`)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:CRAWLBASE_TOKEN = "YOUR_CRAWLBASE_TOKEN"
```

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export CRAWLBASE_TOKEN="YOUR_CRAWLBASE_TOKEN"
```

## Run ingest (storage-first)

```powershell
python ingest.py --urls urls.sample.txt
```

Writes `output/manifest.json` with RIDs and metadata only (not full page bodies).

Example line:

```text
[stored] https://example.com/ -> rid=abc123 (stored snapshot accepted)
```

## Run change detection

Requires a prior stored snapshot for the same URL:

```powershell
python change_detection.py --url "https://example.com/"
```

Output is either `UNCHANGED` or a short `CHANGED` bullet list.

## Claude MCP prompts

Copy-ready agent instructions live in `prompts/`:

- `prompts/change_detection.txt` — monitoring workflow (adapted from [Crawlbase prompt patterns](https://crawlbase.com/docs/ai-prompts))
- `prompts/extraction_schema.txt` — structured JSON extraction

Configure MCP in Claude per [Use with Claude](https://crawlbase.com/docs/ai-claude).

## Files

| File | Purpose |
|------|---------|
| `circuit_breaker.py` | Fail-closed validation before LLM ingest |
| `ingest.py` | Batch store Markdown snapshots |
| `change_detection.py` | Diff stored vs live Markdown |
| `urls.sample.txt` | Demo URL list |
| `prompts/` | Claude MCP prompt templates |

## Learn more

- [Crawlbase Cloud Storage](https://crawlbase.com/docs/cloud-storage/)
- [Crawlbase AI & MCP](https://crawlbase.com/docs/ai)
- [Crawlbase MCP on GitHub](https://github.com/crawlbase/crawlbase-mcp)
