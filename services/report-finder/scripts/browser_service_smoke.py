import asyncio

from report_finder_service.services.browser_fallback import BrowserFallbackService


async def main() -> None:
    result = await BrowserFallbackService().open_url(
        "https://example.com",
        allowed_domains=["example.com"],
    )
    print("browser_service_ok", result["title"], result["url"])


if __name__ == "__main__":
    asyncio.run(main())
