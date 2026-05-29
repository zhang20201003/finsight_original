from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone

import httpx

from report_finder_service.adapters.base import SourceAdapter
from report_finder_service.core.config import settings
from report_finder_service.models.schemas import (
    CompanyEntity,
    Market,
    ReportCandidate,
    ReportTarget,
    ReportType,
    SourceDescriptor,
)


class HkexAdapter(SourceAdapter):
    ACTIVE_STOCK_URL = "https://www1.hkexnews.hk/ncms/script/eds/activestock_sehk_e.json"
    INACTIVE_STOCK_URL = "https://www1.hkexnews.hk/ncms/script/eds/inactivestock_sehk_e.json"
    TITLE_SEARCH_URL = "https://www1.hkexnews.hk/search/titleSearchServlet.do"
    ANNUAL_TYPES = {ReportType.annual, ReportType.form_10k, ReportType.form_20f}
    FORMAL_TYPES = {ReportType.annual, ReportType.semiannual, ReportType.q1, ReportType.q3}

    def describe(self) -> SourceDescriptor:
        return SourceDescriptor(
            source_id="hkex",
            source_name="HKEXnews",
            markets=[Market.hk],
            official_domain="www1.hkexnews.hk",
            notes="港股官方披露平台适配器；使用 HKEXnews 标题搜索与官方证券清单。",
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
        if company.market != Market.hk:
            return []

        stock_entry = self._resolve_stock_entry(company)
        payload = self._query_title_search(stock_entry["stock_id"], company.ticker)
        candidates = self._build_candidates(company, stock_entry, payload)
        if target == ReportTarget.annual_report:
            return [candidate for candidate in candidates if candidate.report_type in self.ANNUAL_TYPES]
        if target in {ReportTarget.financial_report, ReportTarget.latest_report}:
            return [candidate for candidate in candidates if candidate.report_type in self.FORMAL_TYPES]
        return candidates

    def _resolve_stock_entry(self, company: CompanyEntity) -> dict[str, str]:
        all_rows = [*self._fetch_stock_rows(self.ACTIVE_STOCK_URL), *self._fetch_stock_rows(self.INACTIVE_STOCK_URL)]
        for row in all_rows:
            if row.get("c") == company.ticker:
                stock_id = row.get("s")
                if stock_id is None:
                    continue
                return {
                    "code": row["c"],
                    "stock_id": str(stock_id),
                    "name": row.get("n") or company.display_name,
                }
        raise ValueError(f"HKEX 未找到 {company.display_name}({company.ticker}) 的 stockId")

    def _fetch_stock_rows(self, url: str) -> list[dict]:
        with self._client() as client:
            response = client.get(url)
            response.raise_for_status()
            data = response.json()
        if not isinstance(data, list):
            return []
        return [row for row in data if isinstance(row, dict)]

    def _query_title_search(self, stock_id: str, stock_code: str) -> dict:
        params = {
            "lang": "EN",
            "stockId": stock_id,
            "stockCode": stock_code,
            "sortDir": "0",
            "sortByOptions": "DateTime",
            "category": "0",
            "market": "SEHK",
            "documentType": "",
            "fromDate": "20200101",
            "toDate": "20301231",
            "title": "",
            "searchType": "1",
            "t1code": "-2",
            "t2Gcode": "-2",
            "t2code": "-2",
            "rowRange": "100",
        }
        with self._client() as client:
            response = client.get(self.TITLE_SEARCH_URL, params=params)
            response.raise_for_status()
            return response.json()

    def _build_candidates(
        self,
        company: CompanyEntity,
        stock_entry: dict[str, str],
        payload: dict,
    ) -> list[ReportCandidate]:
        raw_result = payload.get("result") or "[]"
        try:
            rows = json.loads(raw_result)
        except json.JSONDecodeError:
            rows = []
        candidates: list[ReportCandidate] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            report_type = self._infer_report_type(row)
            if report_type is None:
                continue
            published_at = self._parse_hkex_datetime(row.get("DATE_TIME", ""))
            if published_at is None:
                continue
            title = str(row.get("TITLE") or "").strip()
            file_link = str(row.get("FILE_LINK") or "").strip()
            if not title or not file_link:
                continue
            company_name = row.get("STOCK_NAME") or stock_entry["name"]
            document_url = (
                file_link
                if file_link.startswith("http")
                else f"https://www1.hkexnews.hk{file_link}"
            )
            report_end = self._infer_report_end(title=title, report_type=report_type, published_at=published_at)
            candidates.append(
                ReportCandidate(
                    source_id="hkex",
                    source_name="HKEXnews",
                    source_domain="www1.hkexnews.hk",
                    company_name=company_name,
                    ticker=company.ticker,
                    market=Market.hk,
                    report_type=report_type,
                    title=title,
                    report_end=report_end,
                    published_at=published_at,
                    language="zh-CN" if re.search(r"[\u4e00-\u9fff]", title) else "en",
                    document_url=document_url,
                    landing_url=document_url,
                    file_format=(row.get("FILE_TYPE") or "pdf").lower(),
                )
            )
        return candidates

    @staticmethod
    def _infer_report_type(row: dict) -> ReportType | None:
        short_text = str(row.get("SHORT_TEXT") or "")
        title = str(row.get("TITLE") or "")
        joined = f"{short_text} {title}".lower()
        if "annual report" in joined:
            return ReportType.annual
        if "interim" in joined or "half-year" in joined or "half year" in joined:
            return ReportType.semiannual
        if "quarterly report" in joined or "quarterly results" in joined:
            return ReportType.q1
        if "results announcement" in joined or "final results" in joined:
            return ReportType.earnings
        return None

    @staticmethod
    def _parse_hkex_datetime(raw: str) -> date | None:
        try:
            dt = datetime.strptime(raw.strip(), "%d/%m/%Y %H:%M")
        except ValueError:
            return None
        return dt.replace(tzinfo=timezone.utc).date()

    @staticmethod
    def _infer_report_end(title: str, report_type: ReportType, published_at: date) -> date:
        year_match = re.search(r"(20\d{2})", title)
        year = int(year_match.group(1)) if year_match else published_at.year
        if report_type == ReportType.annual:
            return date(year, 12, 31)
        if report_type == ReportType.semiannual:
            return date(year, 6, 30)
        if report_type == ReportType.q1:
            quarter_match = re.search(r"q([1-4])", title.lower())
            if quarter_match:
                quarter = int(quarter_match.group(1))
                month_day = {1: (3, 31), 2: (6, 30), 3: (9, 30), 4: (12, 31)}[quarter]
                return date(year, month_day[0], month_day[1])
            if "third quarter" in title.lower() or "q3" in title.lower():
                return date(year, 9, 30)
            if "first quarter" in title.lower() or "q1" in title.lower():
                return date(year, 3, 31)
            return published_at
        return published_at

    def _client(self) -> httpx.Client:
        headers = {
            "User-Agent": settings.sec_user_agent,
            "Referer": "https://www1.hkexnews.hk/search/titlesearch.xhtml?lang=EN",
            "X-Requested-With": "XMLHttpRequest",
        }
        return httpx.Client(timeout=settings.http_timeout_seconds, headers=headers, follow_redirects=True)
