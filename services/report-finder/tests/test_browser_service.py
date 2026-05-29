from report_finder_service.services.browser_fallback import BrowserFallbackService


def test_browser_service_creates_session_with_expected_defaults():
    service = BrowserFallbackService()
    session = service.create_session(allowed_domains=["example.com"])

    assert session.browser_profile.headless is True
    assert session.browser_profile.chromium_sandbox is False
    assert session.browser_profile.allowed_domains == ["example.com"]
