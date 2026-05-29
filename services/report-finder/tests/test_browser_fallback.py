from report_finder_service.services.browser_fallback import BrowserFallbackService


def test_browser_fallback_status_exposes_installation():
    status = BrowserFallbackService().status()
    assert status.provider == "openai"
    assert status.model == "gpt-4.1-mini"
    assert status.available is True
