import asyncio

from browser_use.browser.session import BrowserSession


async def main() -> None:
    session = BrowserSession(headless=True, chromium_sandbox=False)
    try:
        await session.start()
        page = await session.get_current_page()
        await page.goto("https://example.com")
        print("browser_use_session_ok", await page.get_title(), await page.get_url())
    finally:
        await session.stop()


if __name__ == "__main__":
    asyncio.run(main())
