---
name: metric-canonical-suggester
description: Use when financial facts contain uncanonicalized metric names and you need to propose canonical metric mappings from existing evidence, current reports, and prior aliases without directly writing back into the source-of-truth tables. Best for long-tail metric alias accumulation in Chinese annual reports and financial reports.
---

# Metric Canonical Suggester

This skill is a suggestion-only layer for growing the metric alias library behind the finance evidence pipeline.

Use it when:
- `financial_facts` still has many `(uncanonicalized)` metrics
- new company reports introduce unfamiliar metric expressions
- you need candidate mappings for human review before updating rules

Do not use it to:
- directly mutate `financial_facts`
- override audited source values
- merge industry-specific metrics into general metrics without evidence

## Workflow

1. Read the current scope from `references/current-canonical-scope.md`.
2. Read the latest suggestion outputs:
   - `/home/maoyd/finance_evidence_poc/data/normalization_suggestions_report.md`
   - `/home/maoyd/finance_evidence_poc/data/metric_suggestions.parquet`
3. Prioritize only high-frequency items that affect report readiness:
   - core metrics first
   - then extended metrics
   - then industry-specific metrics
4. For each candidate, output:
   - `metric_name_raw`
   - `candidate_metric_canonical`
   - `confidence`
   - `reason`
   - `needs_review`
5. Keep “do not merge” discipline:
   - do not merge broad subtotal rows like `合计`
   - do not force industry metrics into generic metrics without explicit evidence

## Preferred evidence order

1. Existing canonical rules in the pipeline
2. Current top suggestions from `metric_suggestions`
3. Same-table sibling metrics and headings
4. Company/industry context from report section names

## Output contract

Return a compact review table or JSON with:

- `metric_name_raw`
- `candidate_metric_canonical`
- `confidence`
- `method`
- `reason`
- `needs_review`

Only produce suggestions. Final write-back stays in the hard pipeline after review.
