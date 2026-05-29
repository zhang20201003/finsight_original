from report_finder_service.adapters.sec import SecAdapter
from report_finder_service.models.schemas import ReportTarget
from report_finder_service.services.company_resolver import CompanyResolver
from report_finder_service.services.latest_selector import LatestReportSelector


def main() -> None:
    resolver = CompanyResolver()
    selector = LatestReportSelector()
    adapter = SecAdapter()

    company = resolver.resolve("拼多多")
    candidates = adapter.search(company)
    selected = selector.select(candidates, ReportTarget.annual_report)
    print("resolved", company.display_name, company.ticker, company.cik)
    print("candidates", len(candidates))
    print("selected_type", selected.report_type.value)
    print("selected_title", selected.title)
    print("selected_url", selected.document_url)


if __name__ == "__main__":
    main()
