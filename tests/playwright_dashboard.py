"""Run with python -m pytest tests/playwright_dashboard.py -q after installing playwright."""

import os
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect, sync_playwright

from src.web.pages import DASHBOARD_STATIC_DIR, build_dashboard_page

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "http://127.0.0.1:8080"
API = "http://127.0.0.1:8000"


def serve_dashboard(route):
    path = urlsplit(route.request.url).path
    if route.request.url.startswith(API + "/"):
        headers = {
            "Access-Control-Allow-Origin": ORIGIN,
            "Access-Control-Allow-Headers": "Authorization, Content-Type",
        }
        if route.request.method == "OPTIONS":
            return route.fulfill(status=204, headers=headers)
        if path in ("/api/auth/session", "/api/auth/login"):
            headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
            return route.fulfill(
                status=401, headers=headers, json={"detail": "Invalid test token"}
            )
        return route.fulfill(
            status=404, headers=headers, json={"detail": "Offline test"}
        )
    if not route.request.url.startswith(ORIGIN + "/"):
        return route.abort()
    if path == "/":
        return route.fulfill(
            content_type="text/html; charset=utf-8",
            body=build_dashboard_page(API, "http://127.0.0.1:8081"),
        )
    if path.startswith("/static/"):
        asset = DASHBOARD_STATIC_DIR / Path(path).name
        if asset.is_file():
            return route.fulfill(path=asset)
    if path == "/pilot/source/metrics":
        return route.fulfill(path=ROOT / "reports/idd-pilot/comparison.json")
    return route.fulfill(status=404, json={"detail": "Offline test"})


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(
            channel=os.getenv("PW_CHANNEL", "msedge"),
            headless=os.getenv("PW_HEADED") != "1",
        )
        yield instance
        instance.close()


@pytest.fixture
def page(browser):
    tab = browser.new_page()
    tab.route("**/*", serve_dashboard)
    tab.goto(ORIGIN)
    yield tab
    tab.close()


def test_live_view(page):
    expect(page.get_by_role("heading", name="Live traffic view")).to_be_visible()
    expect(page.locator("#streamBtn")).to_have_text("Start stream", ignore_case=True)
    expect(page.locator("#streamPlaceholder")).to_have_text("Stream is off")


def test_invalid_token(page):
    page.get_by_label("API token", exact=True).fill("invalid-test-token")
    page.get_by_role("button", name="Connect", exact=True).click()
    expect(page.locator("#dashboardAccessStatus")).to_contain_text("Invalid test token")


def test_languages(page):
    language = page.get_by_role("combobox", name="Language")
    for code, label in [
        ("hi", "मामले जाँचें"),
        ("te", "కేసుల సమీక్ష"),
        ("en", "Review cases"),
    ]:
        language.select_option(code)
        expect(page.locator("#openReview")).to_have_text(label)


def test_pilot_results(page):
    page.get_by_text("Historical vehicle detection pilot results", exact=True).click()
    expect(page.locator("#pilotSummary")).to_contain_text("test frames")
    expect(page.locator("#pilotAsk")).to_be_enabled()
    page.locator("#pilotQuestion").fill("Why was this vehicle missed?")
    page.locator("#pilotAsk").click()
    expect(page.locator("#pilotAnswer")).to_contain_text("operator token")


def test_mobile_theme_and_notifications(page):
    page.set_viewport_size({"width": 390, "height": 844})
    page.locator("#theme").click()
    expect(page.locator("html")).to_have_class("light")
    page.locator("#alerts").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#toolsDialog")).not_to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_sign_in_error(page):
    page.locator("#account").click()
    page.get_by_placeholder("Username").fill("demo")
    page.get_by_placeholder("Password", exact=True).fill("wrong-test-password")
    page.locator("#toolContent button").click()
    expect(page.locator("#toolContent [role=alert]")).to_be_visible()


def test_dashboard_screenshot(page):
    expect(page.locator("#showInsights")).to_be_visible()
    if os.getenv("SAVE_DASHBOARD_PREVIEW"):
        page.screenshot(path=str(ROOT / "docs/dashboard.png"))


@pytest.fixture
def operator(page):
    responses = {
        "/api/auth/login": {"token": "fixture-session", "role": "operator"},
        "/api/auth/session": {"role": "operator"},
        "/api/operations": {
            "health": "Online",
            "device": "cpu",
            "all_objects": True,
            "fast": False,
            "cases": [
                {
                    "created": "2026-01-01",
                    "camera": "South",
                    "plate": "TEST42",
                    "status": "Pending",
                }
            ],
        },
        "/api/operations/trends": {
            "date": "2026-01-01",
            "summary": "Camera summary",
            "heat": [["South", "09", 3, 8]],
            "forecast": {},
            "categories": [],
            "accuracy": [],
            "history": [],
            "locations": {},
        },
        "/api/operations/daily": {
            "mode": "Recorded totals",
            "highlights": ["Three observations"],
        },
        "/api/detections": {"parking": {"A": True}},
        "/api/switch_source": {"video_source": "simulator"},
        "/api/upload_video": {"video_source": "uploaded_video"},
        "/api/operations/performance": {"fast": True},
        "/api/auth/logout": {"signed_out": True},
    }

    def api(route):
        path = urlsplit(route.request.url).path
        headers = {
            "Access-Control-Allow-Origin": ORIGIN,
            "Access-Control-Allow-Headers": "Authorization, Content-Type",
        }
        if route.request.method == "OPTIONS":
            return route.fulfill(status=204, headers=headers)
        if path not in responses:
            return route.fallback()
        if (
            path != "/api/auth/login"
            and route.request.headers.get("authorization") != "Bearer fixture-session"
        ):
            return route.fulfill(
                status=401, headers=headers, json={"detail": "Missing credentials"}
            )
        return route.fulfill(headers=headers, json=responses[path])

    page.route(API + "/**", api)
    page.route_web_socket("**/ws/telemetry", lambda ws: None)
    page.locator("#account").click()
    page.get_by_placeholder("Username").fill("demo")
    page.get_by_placeholder("Password", exact=True).fill("test-only")
    page.locator("#toolContent button").click()
    expect(page.locator("#dashboardAccessStatus")).to_contain_text(
        "Connected as operator"
    )
    return page


def test_insights(operator):
    operator.locator("#showInsights").click()
    operator.get_by_role("button", name="South 09:00").click()
    expect(operator.locator("#toolContent")).to_contain_text("8 samples")
    operator.get_by_placeholder("Plate, camera or status").fill("unknown")
    expect(operator.locator("#toolContent")).to_contain_text("No matching cases")
    operator.get_by_placeholder("Plate, camera or status").fill("TEST42")
    expect(operator.locator("#toolContent li")).to_contain_text("South")
    operator.get_by_role("button", name="Daily highlights").click()
    expect(operator.locator("#toolContent")).to_contain_text("Three observations")


def test_switch_and_upload(operator):
    operator.get_by_role("button", name="Use Simulator").click()
    expect(operator.locator("#videoSourceStatus")).to_contain_text("simulator")
    operator.locator("#videoFileInput").set_input_files(
        {"name": "demo.mp4", "mimeType": "video/mp4", "buffer": b"mock"}
    )
    expect(operator.locator("#uploadStatusText")).to_contain_text("demo.mp4")
    expect(operator.locator("#videoSourceStatus")).to_contain_text("uploaded video")


def test_review_and_logout(operator):
    operator.locator("#openReview").click()
    expect(operator.locator("#workbench")).to_contain_text("Pending")
    operator.locator("#closeWork").click()
    operator.locator("#logout").click()
    expect(operator.locator("#account")).to_be_visible()
    expect(operator.locator("#logout")).to_be_hidden()
