"""Optional headless end-to-end test against a running local demo server."""

import os
from playwright.sync_api import sync_playwright


def check():
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("QF_CHROMIUM"), headless=True)
        errors = []
        for width, height in [(1440, 960), (390, 844)]:
            page = browser.new_page(viewport=dict(width=width, height=height))
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on("console", lambda msg: errors.append(msg.text) if msg.type == "error" else None)
            page.goto("http://127.0.0.1:3000/")
            page.wait_for_selector("h1")
            assert "synthetic" in page.locator(".source").inner_text().lower()
            for tab in ("overview", "analytics", "profitability", "risk", "monitor", "research"):
                page.evaluate("t=>location.hash=t", tab)
                page.wait_for_timeout(900)
                page.wait_for_selector(".panel")
                assert page.evaluate("document.documentElement.scrollWidth<=window.innerWidth"), tab
                if tab == "overview":
                    page.screenshot(path=f"var/screen-{width}.png", full_page=True)
                if tab == "analytics":
                    page.wait_for_selector(".js-plotly-plot")
            page.locator("select").first.select_option("cash")
            page.get_by_role("button", name="Run backtest").click()
            page.wait_for_url("**/#overview")
            page.wait_for_selector("h1")
            assert "Cash" in page.locator(".context").inner_text()
            page.close()
        browser.close()
        assert not errors, errors
        print("Desktop and mobile passed")


if __name__ == "__main__":
    check()
