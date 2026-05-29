from __future__ import annotations

from pathlib import Path
from statistics import mean

import duckdb

from .audit_sampling import run_audit_sampling


def run_audit_benchmark(duckdb_path: Path, output_dir: Path) -> None:
    seeds = [11, 22, 33, 44, 55]
    views = ["financial_facts", "financial_facts_primary", "facts_for_research_v1"]

    lines: list[str] = []
    lines.append("# Audit Benchmark Report")
    lines.append("")
    lines.append(f"- seeds: {seeds}")
    lines.append(f"- views: {views}")
    lines.append("")

    lines.append("## Repeated random trace audit")
    lines.append("")
    lines.append("| view | avg_pass_rate | min_pass_rate | max_pass_rate | total_failed_checks |")
    lines.append("|---|---:|---:|---:|---:|")

    for view in views:
        results = []
        aggregate_failures: dict[str, int] = {}
        for seed in seeds:
            output_name = f"audit_sampling_{view}_{seed}.md"
            result = run_audit_sampling(
                duckdb_path,
                output_dir,
                seed=seed,
                sample_size=12,
                source_view=view,
                output_name=output_name,
            )
            pass_rate = result.passed / result.samples_total if result.samples_total else 0.0
            results.append(pass_rate)
            for key, value in result.failure_counts.items():
                aggregate_failures[key] = aggregate_failures.get(key, 0) + value
        lines.append(
            f"| {view} | {mean(results):.3f} | {min(results):.3f} | {max(results):.3f} | {sum(aggregate_failures.values())} |"
        )
        if aggregate_failures:
            lines.append("")
            lines.append(f"### {view} failure breakdown")
            lines.append("")
            lines.append("| check | count |")
            lines.append("|---|---:|")
            for key, value in sorted(aggregate_failures.items(), key=lambda item: (-item[1], item[0])):
                lines.append(f"| {key} | {value} |")
            lines.append("")

    con = duckdb.connect(str(duckdb_path), read_only=True)
    lines.append("## Canonical coverage")
    lines.append("")
    lines.append("| view | company_canonical_rate | metric_canonical_rate | period_canonical_rate | unit_canonical_rate |")
    lines.append("|---|---:|---:|---:|---:|")
    for view in views:
        row = con.execute(
            f"""
            select
              avg(case when company_name_canonical is not null then 1.0 else 0.0 end),
              avg(case when metric_name_canonical is not null then 1.0 else 0.0 end),
              avg(case when period_label_canonical is not null then 1.0 else 0.0 end),
              avg(case when unit_canonical is not null then 1.0 else 0.0 end)
            from {view}
            """
        ).fetchone()
        lines.append(f"| {view} | {row[0]:.3f} | {row[1]:.3f} | {row[2]:.3f} | {row[3]:.3f} |")
    con.close()
    lines.append("")

    (output_dir / "audit_benchmark_report.md").write_text("\n".join(lines), encoding="utf-8")

