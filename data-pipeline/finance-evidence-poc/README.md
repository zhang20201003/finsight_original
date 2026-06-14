# Finance Evidence POC

This project builds the evidence normalization layer on top of existing PDF-to-Markdown
artifacts produced by `pdf2md_web` style result packages.

## Current FinSight Role

Checked on 2026-05-29. This repository is a supporting/earlier evidence-layer POC for FinSight, not the runtime API gateway used by the current React workbench. The current production-like path is:

```text
/home/maoyd/finsight/pdf2md_web
  -> /home/maoyd/wiki
  -> /home/maoyd/DB
  -> /home/maoyd/finsight/backend
  -> /home/maoyd/finsight/finall_all_front_0516/front
```

This POC remains useful for:

- evidence normalization experiments;
- DuckDB/Parquet exports;
- external data layer experiments with AKShare/Tushare;
- metric canonicalization and research-readiness checks;
- historical design references for the PostgreSQL and Wiki data layers.

### Final-Round Relevance

| Dimension | Contribution |
| --- | --- |
| Innovation | Explores evidence normalization beyond a single Markdown output, including external data and research-ready fact views. |
| Technical Difficulty | Handles page/block/table anchors, canonical metric suggestions, validation, and external data normalization. |
| Completion | Not required for the current UI demo, but contains runnable scripts and reports under `data/`. |
| Business Value | Provides a path for expanding FinSight from single-report analysis to broader financial evidence infrastructure. |

## Scope

- ingest existing `results/` folders without modifying source files
- normalize document metadata into a `documents` table
- normalize page/block evidence into an `evidence_blocks` table
- normalize table anchors into a `table_evidence` table
- write a local DuckDB database and Parquet exports under `data/`

## Input types

Supported inputs:

- structured result package: `results/<task_id>/result.md`
- legacy flat markdown: `results/<task_id>.md`

Preferred inputs are structured result packages because they contain:

- `content_list.json`
- `table_index.json`
- `middle.json`
- optional page markers like `[PDF_PAGE: 12]`

## Quick start

```bash
cd /home/maoyd/finance_evidence_poc
. .venv/bin/activate
PYTHONPATH=src python scripts/run_ingest.py \
  /home/maoyd/pdf2md_web/results \
  /home/maoyd/pdf2md_web_backup_20260425_185405/results
```

Outputs:

- `data/evidence.duckdb`
- `data/documents.parquet`
- `data/evidence_blocks.parquet`
- `data/table_evidence.parquet`
- `data/run_summary.json`
- `data/validation_report.md`

## Current model

The evidence layer currently writes:

- `documents`
  one row per source markdown
- `evidence_blocks`
  normalized block-level evidence, using:
  - page/block anchors for structured result packages
  - heading/line anchors for legacy markdown
- `table_evidence`
  normalized table-level evidence with page, bbox, preview, and line anchors

DuckDB also exposes a convenience view:

- `document_overview`

## Layer 8 — External Data Layer

Layer 8 splits into **8A Collection** and **8B Normalization**:

- **8A** fetches from AKShare (broad coverage) and Tushare (structured research data), with raw response caching.
- **8B** standardizes fields, assigns source grades (A/B/C), timestamps, and research-readiness flags.

Run:

```bash
. .venv/bin/activate
PYTHONPATH=src python scripts/build_external_probe.py
```

Outputs under `data/`:

- `external.duckdb` — normalized external tables
- `external_raw/*.parquet` — raw API response cache
- `external_data_report.md` — human-readable Layer 8 report

See `wiki/layer-8-external-data.md` for architecture details.
