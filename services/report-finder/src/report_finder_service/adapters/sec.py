from datetime import date

import httpx

from report_finder_service.core.config import settings
from report_finder_service.adapters.base import SourceAdapter
from report_finder_service.models.schemas import (
    CompanyEntity,
    Market,
    ReportCandidate,
    ReportTarget,
    ReportType,
    SourceDescriptor,
)


class SecAdapter(SourceAdapter):
    SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
    FILING_BASE_URL = "https://www.sec.gov/Archives/edgar/data/{cik_no_zero}/{accession_no_dashes}"
    ANNUAL_TYPES = {ReportType.form_10k, ReportType.form_20f}

    def describe(self) -> SourceDescriptor:
        return SourceDescriptor(
            source_id="sec",
            source_name="SEC EDGAR",
            markets=[Market.us],
            official_domain="www.sec.gov",
            notes="美股官方披露平台适配器；使用 SEC EDGAR submissions API。",
            supports_targets=[
                ReportTarget.annual_report,
                ReportTarget.financial_report,
                ReportTarget.latest_report,
            ],
            data_scope=["public_financial_reports", "public_annual_reports"],
            implementation_status="live",
        )

    def search(
        self,
        company: CompanyEntity,
        target: ReportTarget = ReportTarget.latest_report,
    ) -> list[ReportCandidate]:
        if company.market != Market.us:
            return []
        if not company.cik:
            raise ValueError(f"{company.display_name} 缺少 CIK，无法查询 SEC EDGAR")

        payload = self._fetch_submissions(company.cik)
        candidates = self._build_candidates(company, payload)
        if target == ReportTarget.annual_report:
            return [candidate for candidate in candidates if candidate.report_type in self.ANNUAL_TYPES]
        return candidates

    def _fetch_submissions(self, cik: str) -> dict:
        cik_padded = cik.zfill(10)
        headers = {
            "User-Agent": settings.sec_user_agent,
            "Accept-Encoding": "gzip, deflate",
        }
        with httpx.Client(timeout=settings.http_timeout_seconds, headers=headers, follow_redirects=True) as client:
            response = client.get(self.SUBMISSIONS_URL.format(cik=cik_padded))
            response.raise_for_status()
            return response.json()

    def _build_candidates(self, company: CompanyEntity, payload: dict) -> list[ReportCandidate]:
        recent = payload.get("filings", {}).get("recent", {})
        forms = recent.get("form", [])
        accession_numbers = recent.get("accessionNumber", [])
        filing_dates = recent.get("filingDate", [])
        report_dates = recent.get("reportDate", [])
        primary_documents = recent.get("primaryDocument", [])
        primary_descriptions = recent.get("primaryDocDescription", [])

        candidates: list[ReportCandidate] = []
        company_name = payload.get("name") or company.display_name
        for index, form in enumerate(forms):
            report_type = self._map_form_to_type(form)
            if report_type is None:
                continue

            filing_date_raw = filing_dates[index] if index < len(filing_dates) else None
            accession_number = accession_numbers[index] if index < len(accession_numbers) else None
            primary_document = primary_documents[index] if index < len(primary_documents) else None
            if not filing_date_raw or not accession_number or not primary_document:
                continue

            report_date_raw = report_dates[index] if index < len(report_dates) else None
            description = primary_descriptions[index] if index < len(primary_descriptions) else ""
            filing_date = date.fromisoformat(filing_date_raw)
            report_end = date.fromisoformat(report_date_raw) if report_date_raw else filing_date
            accession_no_dashes = accession_number.replace("-", "")
            cik_no_zero = str(int(company.cik))
            base_url = self.FILING_BASE_URL.format(cik_no_zero=cik_no_zero, accession_no_dashes=accession_no_dashes)
            document_url = f"{base_url}/{primary_document}"
            landing_url = f"{base_url}/{accession_number}-index.html"
            title = description or f"{company_name} {form} filed on {filing_date.isoformat()}"

            candidates.append(
                ReportCandidate(
                    source_id="sec",
                    source_name="SEC EDGAR",
                    source_domain="www.sec.gov",
                    company_name=company_name,
                    ticker=company.ticker,
                    market=Market.us,
                    report_type=report_type,
                    title=title,
                    report_end=report_end,
                    published_at=filing_date,
                    language="en",
                    document_url=document_url,
                    landing_url=landing_url,
                    file_format=self._detect_file_format(primary_document),
                )
            )
        return candidates

    @staticmethod
    def _map_form_to_type(form: str) -> ReportType | None:
        mapping = {
            "10-K": ReportType.form_10k,
            "20-F": ReportType.form_20f,
            "10-Q": ReportType.form_10q,
            "6-K": ReportType.form_6k,
        }
        return mapping.get(form)

    @staticmethod
    def _detect_file_format(primary_document: str) -> str:
        if "." not in primary_document:
            return "html"
        return primary_document.rsplit(".", 1)[-1].lower()
