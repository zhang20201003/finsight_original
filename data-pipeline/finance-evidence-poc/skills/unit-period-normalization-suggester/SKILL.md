---
name: unit-period-normalization-suggester
description: Use when units, currencies, or period labels from financial tables need review-grade normalization suggestions based on current pipeline outputs, especially for CNY_UNKNOWN_SCALE, year-end labels, adjustment variants, and quarter labels. Suggest only; do not directly rewrite canonical fields.
---

# Unit / Period Normalization Suggester

This skill helps accumulate long-tail normalization knowledge without weakening auditability.

Use it when:
- `CNY_UNKNOWN_SCALE` still appears in research facts
- year-end and annual labels coexist
- adjustment labels such as `2024_adj_before` need policy decisions
- report comparison tables need a cleaner normalized layer

Do not use it to:
- silently convert uncertain units into final values
- overwrite source periods without preserving raw labels
- flatten industry-specific period meanings into generic buckets

## Workflow

1. Read `references/normalization-targets.md`.
2. Read latest outputs:
   - `/home/maoyd/finance_evidence_poc/data/facts_report.md`
   - `/home/maoyd/finance_evidence_poc/data/research_view_report.md`
   - `/home/maoyd/finance_evidence_poc/data/normalization_suggestions_report.md`
3. Focus on high-ROI buckets:
   - `CNY_UNKNOWN_SCALE`
   - year-end labels like `2024-12-31`
   - adjustment variants
   - amount buckets such as `CURRENT_PERIOD_AMOUNT`
4. Emit suggestions with reasons and confidence.
5. Mark low-confidence cases as `needs_review=true`.

## Preferred interpretation order

1. Explicit table unit/currency text
2. Metric family:
   - money metrics
   - percent metrics
   - per-share metrics
3. Period structure from table headers
4. Same-table consistency

## Output contract

Return a compact table or JSON with:

- `raw_label`
- `candidate_canonical`
- `confidence`
- `method`
- `reason`
- `needs_review`

Never remove raw fields from the pipeline. Suggestions are additive.
