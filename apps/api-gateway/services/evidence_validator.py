from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


NUMBER_RE = re.compile(r"\d+(?:\.\d+)?(?:[亿万千百十]?(?:元|人|%|％)?)")


class EvidenceChainValidator:
    """Validate that report claims carry machine-readable evidence references."""

    def __init__(self) -> None:
        self.errors: list[dict[str, Any]] = []
        self.warnings: list[dict[str, Any]] = []
        self.stats = {
            "total_claims": 0,
            "with_evidence": 0,
            "missing_pdf_page": 0,
            "missing_task_id": 0,
            "external_source": 0,
        }

    def validate_analysis_report(self, report_json_path: str | Path) -> dict[str, Any]:
        path = Path(report_json_path)
        with path.open("r", encoding="utf-8") as handle:
            report = json.load(handle)

        if not isinstance(report, dict):
            self.errors.append({"path": str(path), "issue": "report_json_must_be_object"})
            return self.result()

        for section in report.get("sections") or []:
            if isinstance(section, dict):
                self._validate_section_evidence(section)

        self._validate_financial_metrics(report.get("financial_summary") or report.get("metrics") or {})
        self._validate_risk_claims(report.get("risks") or [])
        return self.result()

    def result(self) -> dict[str, Any]:
        return {
            "valid": not self.errors,
            "errors": self.errors,
            "warnings": self.warnings,
            "stats": self.stats,
        }

    def _validate_section_evidence(self, section: dict[str, Any]) -> None:
        content = str(section.get("content") or "")
        claims = NUMBER_RE.findall(content)
        refs = section.get("evidence_refs") or section.get("evidence") or []
        self.stats["total_claims"] += len(claims)

        if claims and not refs:
            self.warnings.append({
                "section": section.get("title") or section.get("id") or "unknown",
                "issue": "numeric_claims_without_evidence_refs",
                "claim_count": len(claims),
            })
            return

        for ref in refs if isinstance(refs, list) else []:
            if isinstance(ref, dict):
                self._validate_ref(ref)

    def _validate_financial_metrics(self, metrics: Any) -> None:
        if isinstance(metrics, dict):
            refs = metrics.get("evidence_refs") or metrics.get("evidence") or []
            for ref in refs if isinstance(refs, list) else []:
                if isinstance(ref, dict):
                    self._validate_ref(ref)

    def _validate_risk_claims(self, risks: Any) -> None:
        for risk in risks if isinstance(risks, list) else []:
            if isinstance(risk, dict) and not (risk.get("evidence_refs") or risk.get("evidence")):
                self.warnings.append({
                    "risk": risk.get("title") or risk.get("id") or "unknown",
                    "issue": "risk_claim_without_evidence",
                })

    def _validate_ref(self, ref: dict[str, Any]) -> None:
        self.stats["with_evidence"] += 1
        source_type = str(ref.get("source_type") or ref.get("source") or "")
        if source_type.startswith(("external", "tavily", "exa")):
            self.stats["external_source"] += 1
        if not (ref.get("task_id") or ref.get("document_id")):
            self.stats["missing_task_id"] += 1
            self.errors.append({"ref": ref, "issue": "missing_task_id"})
        if ref.get("pdf_page") in (None, "", "未返回") and ref.get("pdf_page_number") in (None, "", "未返回"):
            self.stats["missing_pdf_page"] += 1
            self.warnings.append({"ref": ref, "issue": "missing_pdf_page"})


def validate_before_publish(report_path: str | Path) -> bool:
    validator = EvidenceChainValidator()
    result = validator.validate_analysis_report(report_path)
    if not result["valid"]:
        print("Evidence validation failed:")
        print(json.dumps(result["errors"], indent=2, ensure_ascii=False, default=str))
        return False
    if result["warnings"]:
        print("Evidence validation warnings:")
        print(json.dumps(result["warnings"], indent=2, ensure_ascii=False, default=str))
    return True
