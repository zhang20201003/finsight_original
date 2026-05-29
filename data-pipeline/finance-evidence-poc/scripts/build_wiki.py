#!/usr/bin/env python3
from __future__ import annotations

from pathlib import Path

from finance_evidence_poc.wiki_builder import build_wiki
from finance_evidence_poc.wiki_reporting import write_wiki_report


def main() -> int:
    project_root = Path("/home/maoyd/finance_evidence_poc")
    data_dir = project_root / "data"
    wiki_root = project_root / "wiki"
    registry_path = data_dir / "company_entity_registry.duckdb"
    result = build_wiki(data_dir / "evidence.duckdb", wiki_root, registry_path=registry_path)
    write_wiki_report(wiki_root, result.company_pages, result.metric_pages, result.raw_pages, result.query_pages)
    print(
        f"wiki_root={wiki_root} company_pages={result.company_pages} "
        f"metric_pages={result.metric_pages} raw_pages={result.raw_pages} query_pages={result.query_pages}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
