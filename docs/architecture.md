# FinSight Architecture

## Runtime Services

| Component | Path | Port | Responsibility |
| --- | --- | --- | --- |
| Web | `apps/web` | `5173` | Unified UI for search, parsing, intelligent analysis, fact checking, tracking, settings, help and chat |
| API Gateway | `apps/api-gateway` | `10081` | FastAPI gateway for Hermes agents, Wiki reports, source links, settings and workflow orchestration |
| Report Finder | `services/report-finder` | `8000` | Company resolution, public report discovery and PDF download |
| PDF Parser | `services/pdf-parser` | `5000` | PDF parsing, Markdown/table extraction, quality report and PDF page source tracing |
| Hermes Agents | `agents/hermes` | `8642/8651/8649/8650` | Assistant, intelligent analysis, fact checking and tracking agents |

## Source Tracing Flow

```text
PDF -> pdf-parser task/result -> document_full/table/page metadata
    -> wiki metrics/evidence index -> API Gateway /api/source and /api/pdf_page
    -> Web markdown link rendering -> clickable PDF page/table/page source
```

## Repository Boundary

This repository stores source code and configuration templates. Runtime data remains outside the repository and is linked by environment variables.

