# Wiki Schema

## Domain
Financial report evidence, normalized metrics, and research-ready fact views for listed companies.

## Conventions
- File names: lowercase slugs or Chinese names without spaces when safe.
- Use `[[wikilinks]]` to connect company pages, metric pages, and query pages.
- Raw sources are immutable references to normalized project outputs.
- Primary facts come from `facts_for_research_v1`; raw facts remain outside the wiki narrative.
- Every entity/concept page should include provenance bullets with document id and page number.

## Tag Taxonomy
- company
- metric
- research
- evidence
- financial-statement
- analytical-table
- narrative

## Page Thresholds
- Create company pages for all companies present in `facts_for_research_v1`
- Create metric pages only for canonical whitelist metrics
- Query pages should summarize reusable cross-company comparisons
