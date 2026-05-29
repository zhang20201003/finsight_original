from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import AsyncIterator, Iterable

from report_finder_service.core.config import settings
from report_finder_service.models.schemas import CompanyEntity, ReportTarget


@dataclass
class BrowserFallbackStatus:
    enabled: bool
    available: bool
    provider: str
    model: str
    reason: str


class BrowserFallbackService:
    def is_enabled(self) -> bool:
        return settings.enable_browser_fallback

    def status(self) -> BrowserFallbackStatus:
        installed = self._browser_use_installed()

        if not self.is_enabled():
            return BrowserFallbackStatus(
                enabled=False,
                available=installed,
                provider=settings.browser_use_provider,
                model=settings.browser_use_model,
                reason="browser fallback disabled by config",
            )

        if not installed:
            return BrowserFallbackStatus(
                enabled=True,
                available=False,
                provider=settings.browser_use_provider,
                model=settings.browser_use_model,
                reason="browser-use not installed",
            )

        if not settings.browser_use_api_key:
            return BrowserFallbackStatus(
                enabled=True,
                available=True,
                provider=settings.browser_use_provider,
                model=settings.browser_use_model,
                reason="browser session is ready, but browser model api key is missing for agentic extraction",
            )

        return BrowserFallbackStatus(
            enabled=True,
            available=True,
            provider=settings.browser_use_provider,
            model=settings.browser_use_model,
            reason="browser fallback is ready for adapter integration",
        )

    def create_session(self, allowed_domains: Iterable[str] | None = None):
        self._require_browser_use()
        from browser_use.browser.session import BrowserSession

        session_kwargs = {
            "headless": settings.browser_use_headless,
            "chromium_sandbox": settings.browser_use_chromium_sandbox,
        }
        if allowed_domains:
            session_kwargs["allowed_domains"] = list(allowed_domains)
        return BrowserSession(**session_kwargs)

    @asynccontextmanager
    async def session(self, allowed_domains: Iterable[str] | None = None) -> AsyncIterator[object]:
        session = self.create_session(allowed_domains=allowed_domains)
        await session.start()
        try:
            yield session
        finally:
            await session.stop()

    async def open_url(self, url: str, allowed_domains: Iterable[str] | None = None) -> dict[str, str]:
        async with self.session(allowed_domains=allowed_domains) as session:
            page = await session.get_current_page()
            await page.goto(url)
            return {
                "title": await page.get_title(),
            "url": await page.get_url(),
            }

    def search(self, company: CompanyEntity, target: ReportTarget) -> None:
        status = self.status()
        if not status.available:
            raise RuntimeError(
                f"浏览器兜底当前不可用: {status.reason}. "
                f"company={company.canonical_name}, target={target.value}"
            )

        raise NotImplementedError(
            "browser-use 已可导入，但尚未绑定到具体官方站点工作流。"
        )

    @staticmethod
    def _browser_use_installed() -> bool:
        try:
            import browser_use  # noqa: F401
        except ImportError:
            return False
        return True

    def _require_browser_use(self) -> None:
        if not self._browser_use_installed():
            raise RuntimeError("browser-use is not installed in the current environment")
