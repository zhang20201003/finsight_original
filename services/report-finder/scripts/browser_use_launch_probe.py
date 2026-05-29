import asyncio

from browser_use.browser.session import BrowserSession
from browser_use.browser.profile import BrowserProfile
from browser_use.browser.watchdogs.local_browser_watchdog import LocalBrowserWatchdog


async def main() -> None:
    session = BrowserSession(headless=True)
    profile = session.browser_profile
    if profile.user_data_dir is None:
        profile = BrowserProfile(
            headless=True,
            user_data_dir="/tmp/report-finder-browseruse-profile",
        )
    args = profile.get_args()
    browser_path = LocalBrowserWatchdog._find_installed_browser_path(channel=profile.channel)

    print("browser_path", browser_path)
    print("user_data_dir", profile.user_data_dir)
    print("arg_count", len(args))
    print("first_args", args[:20])

    if not browser_path:
        raise SystemExit("no browser path found")

    proc = await asyncio.create_subprocess_exec(
        browser_path,
        *args,
        "--remote-debugging-port=9223",
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        await asyncio.sleep(5)
        running = proc.returncode is None
        print("running_after_5s", running)
        if proc.returncode is not None:
            stdout, stderr = await proc.communicate()
            print("returncode", proc.returncode)
            print("stdout", stdout.decode("utf-8", errors="replace")[:2000])
            print("stderr", stderr.decode("utf-8", errors="replace")[:4000])
    finally:
        if proc.returncode is None:
            proc.terminate()
            await proc.wait()


if __name__ == "__main__":
    asyncio.run(main())
