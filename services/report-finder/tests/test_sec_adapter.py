from report_finder_service.adapters.sec import SecAdapter
from report_finder_service.services.company_resolver import CompanyResolver


def test_sec_adapter_builds_candidates_from_payload():
    adapter = SecAdapter()
    company = CompanyResolver().resolve("拼多多")
    payload = {
        "name": "PDD Holdings Inc.",
        "filings": {
            "recent": {
                "form": ["20-F", "6-K"],
                "accessionNumber": ["0001104659-26-045000", "0001104659-26-055000"],
                "filingDate": ["2026-04-10", "2026-05-20"],
                "reportDate": ["2025-12-31", "2026-03-31"],
                "primaryDocument": ["tm251234d1_20f.htm", "tm261234d1_6k.htm"],
                "primaryDocDescription": ["Annual report", "Quarterly results"],
            }
        },
    }

    candidates = adapter._build_candidates(company, payload)

    assert len(candidates) == 2
    assert candidates[0].report_type.value == "20-F"
    assert candidates[0].file_format == "htm"
    assert candidates[1].report_type.value == "6-K"
    assert "1737806" in candidates[0].document_url
