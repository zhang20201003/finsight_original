from report_finder_service.adapters.hkex import HkexAdapter
from report_finder_service.models.schemas import CompanyEntity, Market, ReportTarget, ReportType


def _hk_company() -> CompanyEntity:
    return CompanyEntity(
        canonical_name="哔哩哔哩",
        display_name="哔哩哔哩",
        aliases=["B站"],
        market=Market.hk,
        exchange="HKEX",
        ticker="09626",
        confidence=0.99,
        match_reason="test",
    )


def test_hkex_build_candidates_from_payload():
    adapter = HkexAdapter()
    company = _hk_company()
    payload = {
        "result": """[
          {
            "FILE_INFO":"2MB",
            "NEWS_ID":"12108651",
            "SHORT_TEXT":"Financial Statements&#x2f;ESG Information - [Annual Report]<br/>",
            "TOTAL_COUNT":"72",
            "DOD_WEB_PATH":"",
            "STOCK_NAME":"BILIBILI-W",
            "TITLE":"2025 Annual Report",
            "FILE_TYPE":"PDF",
            "DATE_TIME":"16/04/2026 18:42",
            "LONG_TEXT":"Financial Statements&#x2f;ESG Information - [Annual Report]",
            "STOCK_CODE":"09626",
            "FILE_LINK":"/listedco/listconews/sehk/2026/0416/2026041601346.pdf"
          },
          {
            "FILE_INFO":"577KB",
            "NEWS_ID":"12042781",
            "SHORT_TEXT":"Announcements and Notices - [Inside Information &#x2f; Other - Business Update &#x2f; Quarterly Results]<br/>",
            "TOTAL_COUNT":"72",
            "DOD_WEB_PATH":"",
            "STOCK_NAME":"BILIBILI-W",
            "TITLE":"INSIDE INFORMATION ANNOUNCEMENT OF THE FOURTH QUARTER AND FISCAL YEAR 2025 UNAUDITED FINANCIAL RESULTS",
            "FILE_TYPE":"PDF",
            "DATE_TIME":"05/03/2026 18:00",
            "LONG_TEXT":"Announcements and Notices - [Inside Information &#x2f; Other - Business Update &#x2f; Quarterly Results]",
            "STOCK_CODE":"09626",
            "FILE_LINK":"/listedco/listconews/sehk/2026/0305/2026030501412.pdf"
          }
        ]"""
    }
    stock_entry = {"code": "09626", "stock_id": "988", "name": "BILIBILI-W"}

    candidates = adapter._build_candidates(company, stock_entry, payload)

    assert len(candidates) == 2
    assert candidates[0].report_type == ReportType.annual
    assert candidates[0].report_end.isoformat() == "2025-12-31"
    assert candidates[0].document_url.endswith("2026041601346.pdf")
    assert candidates[1].report_type == ReportType.q1


def test_hkex_financial_scope_keeps_formal_reports():
    adapter = HkexAdapter()
    company = _hk_company()

    adapter._resolve_stock_entry = lambda company: {"code": "09626", "stock_id": "988", "name": "BILIBILI-W"}  # type: ignore[method-assign]
    adapter._query_title_search = lambda stock_id, stock_code: {  # type: ignore[method-assign]
        "result": """[
          {
            "SHORT_TEXT":"Financial Statements&#x2f;ESG Information - [Annual Report]<br/>",
            "STOCK_NAME":"BILIBILI-W",
            "TITLE":"2025 Annual Report",
            "FILE_TYPE":"PDF",
            "DATE_TIME":"16/04/2026 18:42",
            "STOCK_CODE":"09626",
            "FILE_LINK":"/listedco/listconews/sehk/2026/0416/2026041601346.pdf"
          },
          {
            "SHORT_TEXT":"Announcements and Notices - [Inside Information &#x2f; Other - Business Update &#x2f; Quarterly Results]<br/>",
            "STOCK_NAME":"BILIBILI-W",
            "TITLE":"INSIDE INFORMATION ANNOUNCEMENT OF THE FOURTH QUARTER AND FISCAL YEAR 2025 UNAUDITED FINANCIAL RESULTS",
            "FILE_TYPE":"PDF",
            "DATE_TIME":"05/03/2026 18:00",
            "STOCK_CODE":"09626",
            "FILE_LINK":"/listedco/listconews/sehk/2026/0305/2026030501412.pdf"
          },
          {
            "SHORT_TEXT":"Monthly Returns<br/>",
            "STOCK_NAME":"BILIBILI-W",
            "TITLE":"Monthly Return of Equity Issuer on Movements in Securities for the month ended 31 March 2026",
            "FILE_TYPE":"PDF",
            "DATE_TIME":"10/04/2026 06:43",
            "STOCK_CODE":"09626",
            "FILE_LINK":"/listedco/listconews/sehk/2026/0410/2026041000037.pdf"
          }
        ]"""
    }

    candidates = adapter.search(company, target=ReportTarget.financial_report)
    assert len(candidates) == 2
    assert {candidate.report_type for candidate in candidates} == {ReportType.annual, ReportType.q1}
