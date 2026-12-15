"""Optional browser check with an offline API server and local Chromium."""

import os

from playwright.sync_api import sync_playwright


def run() -> None:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.environ.get("QF_CHROMIUM"))
        page = browser.new_page(viewport={"width": 1366, "height": 880})
        errors = []
        page.on("pageerror", lambda exc: errors.append(str(exc)))
        page.goto("http://localhost:" + os.environ.get("QF_PORT", "3000") + "/#profitability")
        button = page.get_by_role("button", name="Simulate evaluation")
        button.wait_for()
        with page.expect_response(lambda res: "/api/prop/" in res.url, timeout=60000) as pending:
            button.click()
        response = pending.value
        assert response.status == 200, response.status
        report = response.json()
        section = page.locator(".prop-sim")
        section.get_by_text(report["decision"], exact=True).wait_for()
        assert f"${report['initial_loss_budget_usd']:,.2f}" in section.inner_text()
        assert f"HKD {report['expected_net_payout_hkd']:,.2f}" in section.inner_text()
        page.set_viewport_size({"width": 380, "height": 820})
        section.get_by_text("Uncertainty in monthly target frequencies").click()
        for table in section.locator("table").all():
            assert table.is_visible()
            assert table.locator("tbody tr").count() == 6
        assert page.evaluate("document.documentElement.scrollWidth") == 380
        section.get_by_text("Hide results").click()
        assert button.is_visible()
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    run()
