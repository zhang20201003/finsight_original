---
name: report-readiness-reviewer
description: Use when you need a review-oriented agent to judge whether remaining data-quality issues should be treated as P0, P1-now, or P1-later for finance report adoption. Reads layer 2-4 status reports, layer 7 wiki pages, and layer 9 report drafts, then prioritizes fixes by likely impact on report acceptability rather than code elegance.
---

# Report Readiness Reviewer

This skill simulates a professional reviewer mindset for the current finance evidence system.

Use it when:
- P0 items are mostly fixed and you must decide which P1 issues matter now
- a report draft exists and you want adoption-oriented prioritization
- you need to translate technical defects into report acceptance risk

Do not use it to:
- rewrite source-of-truth facts
- directly change canonical mappings
- replace the hard audit chain with subjective judgment

## Inputs to read

Read only the latest system outputs you need:

- `/home/maoyd/finance_evidence_poc/data/validation_report.md`
- `/home/maoyd/finance_evidence_poc/data/test_report.md`
- `/home/maoyd/finance_evidence_poc/data/chunk_report.md`
- `/home/maoyd/finance_evidence_poc/data/facts_report.md`
- `/home/maoyd/finance_evidence_poc/data/research_view_report.md`
- `/home/maoyd/finance_evidence_poc/data/search_report.md`
- `/home/maoyd/finance_evidence_poc/data/audit_sampling_report.md`
- `/home/maoyd/finance_evidence_poc/data/audit_benchmark_report.md`
- `/home/maoyd/finance_evidence_poc/data/internal_research_report_v1.md`
- selected pages under `/home/maoyd/finance_evidence_poc/wiki/`

## Review lens

Classify issues by impact on:

1. structure completeness
2. logic correctness
3. content acceptability
4. traceability and audit defensibility

## Priority buckets

- `P0`: directly breaks trust or report correctness
- `P1-now`: likely lowers adoption if left unresolved in the next demo/report
- `P1-later`: real issue, but current ROI is low

## Output contract

Return a concise review memo with:

- `issue`
- `layer`
- `priority_bucket`
- `impact_on_acceptability`
- `evidence`
- `recommended_action`

Keep the focus on report acceptance, not general software polish.
