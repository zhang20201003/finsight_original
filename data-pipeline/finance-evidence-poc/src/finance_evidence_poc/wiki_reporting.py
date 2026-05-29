from __future__ import annotations

from pathlib import Path


def write_wiki_report(wiki_root: Path, company_pages: int, metric_pages: int, raw_pages: int, query_pages: int) -> None:
    lines = [
        "# Wiki Report",
        "",
        f"- wiki_root: `{wiki_root}`",
        f"- company_pages: {company_pages}",
        f"- metric_pages: {metric_pages}",
        f"- raw_pages: {raw_pages}",
        f"- query_pages: {query_pages}",
        "",
        "## Key files",
        "",
        f"- [SCHEMA.md]({wiki_root / 'SCHEMA.md'})",
        f"- [index.md]({wiki_root / 'index.md'})",
        f"- [log.md]({wiki_root / 'log.md'})",
        "",
        "## Key folders",
        "",
        f"- `{wiki_root / 'raw/documents'}`",
        f"- `{wiki_root / 'entities/companies'}`",
        f"- `{wiki_root / 'concepts/metrics'}`",
        f"- `{wiki_root / 'queries'}`",
        "",
    ]
    (wiki_root.parent / "wiki_report.md").write_text("\n".join(lines), encoding="utf-8")

