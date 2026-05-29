from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import duckdb

from .utils import json_dumps


@dataclass
class CrossValidationResult:
    facts_checked: int
    anomalies_found: int
    anomaly_details: list[dict] = field(default_factory=list)


class FinancialCrossValidator:
    """确定性勾稽关系校验：基于业务规则对同文档同期间的财务事实做交叉验证。"""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)

    def _facts_as_dict(self, con: duckdb.DuckDBPyConnection) -> list[dict]:
        rows = con.execute(
            """
            SELECT
              fact_id, doc_id, company_name_canonical, report_year,
              metric_name_canonical, period_label_canonical,
              value_numeric, value_normalized, unit_canonical
            FROM financial_facts
            WHERE metric_name_canonical IS NOT NULL
              AND value_numeric IS NOT NULL
            """
        ).fetchall()
        cols = [
            "fact_id", "doc_id", "company_name_canonical", "report_year",
            "metric_name_canonical", "period_label_canonical",
            "value_numeric", "value_normalized", "unit_canonical",
        ]
        return [dict(zip(cols, row)) for row in rows]

    def validate(self) -> CrossValidationResult:
        con = duckdb.connect(str(self.db_path))
        facts = self._facts_as_dict(con)

        # 按 (doc_id, period_label_canonical) 分组
        groups: dict[tuple[str, str], list[dict]] = {}
        for f in facts:
            key = (f["doc_id"], str(f["period_label_canonical"] or ""))
            groups.setdefault(key, []).append(f)

        anomalies: list[dict] = []
        checked = 0

        for (doc_id, period), group_facts in groups.items():
            # 建立指标名 -> 事实的映射（取第一个）
            metric_map: dict[str, dict] = {}
            for f in group_facts:
                mn = f["metric_name_canonical"]
                if mn and mn not in metric_map:
                    metric_map[mn] = f

            checked += len(group_facts)

            # 规则 1: 净利润 <= 营业收入
            if "净利润" in metric_map and "营业收入" in metric_map:
                net_profit = metric_map["净利润"]["value_normalized"] or metric_map["净利润"]["value_numeric"]
                revenue = metric_map["营业收入"]["value_normalized"] or metric_map["营业收入"]["value_numeric"]
                if net_profit is not None and revenue is not None and net_profit > revenue * 1.05:
                    anomalies.append(self._anomaly(
                        metric_map["净利润"], "净利润大于营业收入",
                        {"营业收入": revenue, "净利润": net_profit}
                    ))

            # 规则 2: 归母净利润 <= 净利润
            if "归母净利润" in metric_map and "净利润" in metric_map:
                parent_profit = metric_map["归母净利润"]["value_normalized"] or metric_map["归母净利润"]["value_numeric"]
                net_profit = metric_map["净利润"]["value_normalized"] or metric_map["净利润"]["value_numeric"]
                if parent_profit is not None and net_profit is not None and abs(parent_profit) > abs(net_profit) * 1.05:
                    anomalies.append(self._anomaly(
                        metric_map["归母净利润"], "归母净利润绝对值大于净利润绝对值",
                        {"净利润": net_profit, "归母净利润": parent_profit}
                    ))

            # 规则 3: 资产负债率 ∈ [0, 100]
            if "资产负债率" in metric_map:
                rate = metric_map["资产负债率"]["value_normalized"] or metric_map["资产负债率"]["value_numeric"]
                if rate is not None and (rate < 0 or rate > 100):
                    anomalies.append(self._anomaly(
                        metric_map["资产负债率"], "资产负债率超出合理范围[0,100]",
                        {"资产负债率": rate}
                    ))

            # 规则 4: 总资产 >= 归母净资产
            if "总资产" in metric_map and "归母净资产" in metric_map:
                total_assets = metric_map["总资产"]["value_normalized"] or metric_map["总资产"]["value_numeric"]
                equity = metric_map["归母净资产"]["value_normalized"] or metric_map["归母净资产"]["value_numeric"]
                if total_assets is not None and equity is not None and total_assets < equity * 0.95:
                    anomalies.append(self._anomaly(
                        metric_map["总资产"], "总资产小于归母净资产",
                        {"总资产": total_assets, "归母净资产": equity}
                    ))

            # 规则 5: 总资产 >= 负债总额
            if "总资产" in metric_map and "负债总额" in metric_map:
                total_assets = metric_map["总资产"]["value_normalized"] or metric_map["总资产"]["value_numeric"]
                liabilities = metric_map["负债总额"]["value_normalized"] or metric_map["负债总额"]["value_numeric"]
                if total_assets is not None and liabilities is not None and total_assets < liabilities * 0.95:
                    anomalies.append(self._anomaly(
                        metric_map["总资产"], "总资产小于负债总额",
                        {"总资产": total_assets, "负债总额": liabilities}
                    ))

            # 规则 6: ROE 与 净利润/净资产 的勾稽（允许 10% 误差）
            if "加权平均净资产收益率" in metric_map and "归母净利润" in metric_map and "归母净资产" in metric_map:
                roe = metric_map["加权平均净资产收益率"]["value_normalized"] or metric_map["加权平均净资产收益率"]["value_numeric"]
                profit = metric_map["归母净利润"]["value_normalized"] or metric_map["归母净利润"]["value_numeric"]
                equity = metric_map["归母净资产"]["value_normalized"] or metric_map["归母净资产"]["value_numeric"]
                if roe is not None and profit is not None and equity is not None and equity != 0:
                    expected_roe = (profit / equity) * 100
                    if abs(roe - expected_roe) / max(abs(expected_roe), 1e-9) > 0.10:
                        anomalies.append(self._anomaly(
                            metric_map["加权平均净资产收益率"], "ROE与净利润/净资产勾稽偏差超过10%",
                            {"ROE": roe, "净利润": profit, "净资产": equity, "推算ROE": round(expected_roe, 2)}
                        ))

            # 规则 7: 流动比率 > 0
            if "流动比率" in metric_map:
                ratio = metric_map["流动比率"]["value_normalized"] or metric_map["流动比率"]["value_numeric"]
                if ratio is not None and ratio <= 0:
                    anomalies.append(self._anomaly(
                        metric_map["流动比率"], "流动比率应大于0",
                        {"流动比率": ratio}
                    ))

            # 规则 8: 速动比率 > 0
            if "速动比率" in metric_map:
                ratio = metric_map["速动比率"]["value_normalized"] or metric_map["速动比率"]["value_numeric"]
                if ratio is not None and ratio <= 0:
                    anomalies.append(self._anomaly(
                        metric_map["速动比率"], "速动比率应大于0",
                        {"速动比率": ratio}
                    ))

        # 将异常写回数据库
        self._write_anomalies(con, anomalies)
        con.close()
        return CrossValidationResult(
            facts_checked=checked,
            anomalies_found=len(anomalies),
            anomaly_details=anomalies,
        )

    def _anomaly(self, fact: dict, reason: str, context: dict) -> dict:
        return {
            "fact_id": fact["fact_id"],
            "doc_id": fact["doc_id"],
            "company_name_canonical": fact["company_name_canonical"],
            "report_year": fact["report_year"],
            "metric_name_canonical": fact["metric_name_canonical"],
            "period_label_canonical": fact["period_label_canonical"],
            "value_numeric": fact["value_numeric"],
            "reason": reason,
            "context": context,
        }

    def _write_anomalies(self, con: duckdb.DuckDBPyConnection, anomalies: list[dict]) -> None:
        con.execute(
            """
            CREATE TABLE IF NOT EXISTS cross_validation_anomalies (
                anomaly_id VARCHAR PRIMARY KEY,
                fact_id VARCHAR NOT NULL,
                doc_id VARCHAR NOT NULL,
                company_name_canonical VARCHAR,
                report_year INTEGER,
                metric_name_canonical VARCHAR,
                period_label_canonical VARCHAR,
                value_numeric DOUBLE,
                reason VARCHAR NOT NULL,
                context_json VARCHAR NOT NULL,
                validated_at VARCHAR NOT NULL
            )
            """
        )
        from datetime import datetime, timezone
        ts = datetime.now(timezone.utc).isoformat()
        for a in anomalies:
            anomaly_id = f"anom_{a['fact_id']}"
            con.execute(
                """
                INSERT OR REPLACE INTO cross_validation_anomalies
                (anomaly_id, fact_id, doc_id, company_name_canonical, report_year,
                 metric_name_canonical, period_label_canonical, value_numeric,
                 reason, context_json, validated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    anomaly_id, a["fact_id"], a["doc_id"], a["company_name_canonical"],
                    a["report_year"], a["metric_name_canonical"], a["period_label_canonical"],
                    a["value_numeric"], a["reason"], json_dumps(a["context"]), ts,
                ],
            )
