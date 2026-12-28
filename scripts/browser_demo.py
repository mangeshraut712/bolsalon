"""Run the local browser flow and capture evidence for the walkthrough."""
from pathlib import Path
import os
from playwright.sync_api import sync_playwright, expect

root = Path(__file__).resolve().parents[1]
base = os.getenv("BOLSALON_URL", "http://127.0.0.1:3000")
art = root / "artifacts"
art.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True, executable_path=os.getenv("BOLSALON_CHROMIUM"))
    page = browser.new_page(viewport={"width":1280,"height":900}, device_scale_factor=1)
    faults = []
    page.on("pageerror", lambda err: faults.append(str(err)))
    page.goto(base, wait_until="networkidle")
    expect(page.get_by_role("heading", name="बोलिए")).to_be_visible()
    page.screenshot(path=art/"01-open.png")
    page.get_by_role("button", name="Try a synthetic voice sample").click()
    expect(page.locator("#transcript")).to_have_value("शुक्रवार शाम", timeout=20000)
    page.get_by_role("button", name="Extract preferred slot").click()
    expect(page.locator("#day")).to_have_value("शुक्रवार")
    expect(page.locator("#time")).to_have_value("शाम")
    expect(page.locator("#service")).to_have_value("")
    page.screenshot(path=art/"02-audio.png")
    page.locator("#transcript").fill("बाल कटवाना है, गुरुवार नहीं, शुक्रवार शाम।")
    page.get_by_role("button", name="Extract preferred slot").click()
    expect(page.locator("#day")).to_have_value("शुक्रवार")
    expect(page.locator("#service")).not_to_have_value("")
    page.screenshot(path=art/"03-review.png")
    page.get_by_role("button", name="Save reviewed draft").click()
    expect(page.locator("#saved")).to_contain_text("Not booked or sent.")
    page.screenshot(path=art/"04-saved.png")
    page.get_by_role("button", name="Clear", exact=True).click()
    expect(page.locator("#day")).to_have_value("")
    expect(page.locator("#saved")).to_have_text("")
    mobile = browser.new_page(viewport={"width":390,"height":844}, is_mobile=True, has_touch=True)
    mobile.goto(base, wait_until="networkidle")
    assert mobile.locator("body").evaluate("(el) => el.scrollWidth <= window.innerWidth"), "mobile layout overflow"
    mobile.get_by_role("button", name="Use sample text").click()
    mobile.get_by_role("button", name="Extract preferred slot").click()
    expect(mobile.locator("#day")).to_have_value("शुक्रवार")
    service = "KeratinTreatmentWithHaircutAndBlowDryForLongHair"
    mobile.locator("#service").fill(service)
    mobile.get_by_role("button", name="Save reviewed draft").click()
    saved = mobile.locator("#saved")
    expect(saved).to_contain_text(service)
    assert saved.evaluate("(el) => el.scrollWidth <= el.clientWidth"), "saved draft overflow"
    assert not faults, faults
    print("Chromium desktop audio → review → draft/clear and mobile keyboard fallback passed.")
    browser.close()
