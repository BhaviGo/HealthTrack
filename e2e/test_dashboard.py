"""Browser tests. Run with: python -m pytest e2e -v (needs: playwright install chromium)."""

import httpx
from playwright.sync_api import Page, expect

ROWS = "#history-body tr"


def open_app(page: Page, server: str) -> None:
    page.goto(server)
    expect(page.locator("#history-loading")).to_be_hidden()


def submit(page: Page, text: str) -> None:
    page.fill("#description", text)
    page.click("#submit-btn")


def test_successful_submission_updates_table_and_clears_form(page: Page, server: str):
    open_app(page, server)
    expect(page.locator("#history-empty")).to_be_visible()
    submit(page, "Dull headache")
    expect(page.locator("#form-status")).to_contain_text("Symptom saved")
    expect(page.locator(ROWS)).to_have_count(1)
    expect(page.locator("#history-body td.desc")).to_have_text("Dull headache")
    expect(page.locator("#description")).to_have_value("")
    expect(page.locator("#stat-total")).to_have_text("1")


def test_empty_description_shows_inline_error(page: Page, server: str):
    open_app(page, server)
    page.click("#submit-btn")
    expect(page.locator("#description-error")).to_contain_text("Describe")
    expect(page.locator(ROWS)).to_have_count(0)


def test_html_like_text_is_rendered_as_text(page: Page, server: str):
    dialogs: list[str] = []
    page.on("dialog", lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))
    open_app(page, server)
    payload = "<img src=x onerror=alert(1)>"
    submit(page, payload)
    expect(page.locator("#history-body td.desc")).to_have_text(payload)
    expect(page.locator("#history-body img")).to_have_count(0)
    assert dialogs == []


def test_network_failure_preserves_form(page: Page, server: str):
    open_app(page, server)

    def block_post(route):
        route.abort() if route.request.method == "POST" else route.continue_()

    page.route("**/api/patients/*/symptoms", block_post)
    submit(page, "Will not save")
    expect(page.locator("#form-status")).to_contain_text("Cannot reach the server")
    expect(page.locator("#description")).to_have_value("Will not save")
    expect(page.locator("#submit-btn")).to_be_enabled()


def test_server_failure_shows_generic_error_and_preserves_form(page: Page, server: str):
    open_app(page, server)

    def fail_post(route):
        if route.request.method == "POST":
            route.fulfill(status=500, json={"message": "Internal server error.", "errors": []})
        else:
            route.continue_()

    page.route("**/api/patients/*/symptoms", fail_post)
    submit(page, "Server will fail")
    expect(page.locator("#form-status")).to_contain_text("server had a problem")
    expect(page.locator("#description")).to_have_value("Server will fail")


def test_double_click_creates_one_entry(page: Page, server: str):
    posts: list[str] = []
    page.on("request", lambda r: posts.append(r.url) if r.method == "POST" else None)
    open_app(page, server)
    page.fill("#description", "Only once")
    page.dblclick("#submit-btn")
    expect(page.locator(ROWS)).to_have_count(1)
    assert len(posts) == 1


def test_pagination_shows_newest_page_first_and_navigates(page: Page, server: str):
    for i in range(12):
        httpx.post(
            f"{server}/api/patients/PAT001/symptoms",
            json={"description": f"entry {i}", "severity": 3},
        ).raise_for_status()
    open_app(page, server)
    expect(page.locator("#page-label")).to_contain_text("Page 2 of 2")
    expect(page.locator(ROWS)).to_have_count(2)
    expect(page.locator("#next-page")).to_be_disabled()
    page.click("#prev-page")
    expect(page.locator("#page-label")).to_contain_text("Page 1 of 2")
    expect(page.locator(ROWS)).to_have_count(10)


def test_timezone_toggle_changes_table_labels(page: Page, server: str):
    httpx.post(
        f"{server}/api/patients/PAT001/symptoms", json={"description": "x", "severity": 3}
    ).raise_for_status()
    open_app(page, server)
    expect(page.locator("#th-date")).to_contain_text("UTC")
    page.select_option("#tz-select", "local")
    expect(page.locator("#th-date")).to_contain_text("local")
    expect(page.locator("#tz-note")).to_contain_text("local time")
