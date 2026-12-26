"""Run with Playwright against an isolated local web instance."""
import shutil
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

out = Path(sys.argv[2])
out.mkdir(exist_ok=True, parents=True)
errors = []
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page(reduced_motion="reduce", service_workers="block")
    page.on("pageerror", lambda exc: errors.append(str(exc)))
    for w, h in [(1920,1080),(1440,900),(1024,768),(768,1024),(390,844)]:
        page.set_viewport_size(dict(width=w, height=h))
        for route in ["","players","clan-top","rust-tools","docs","status","demo","panel","updates","about"]:
            response = page.goto(sys.argv[1].rstrip("/")+"/"+route)
            page.wait_for_timeout(300)
            width = page.evaluate("document.documentElement.scrollWidth")
            if width > w or not response.ok or not page.locator("body").inner_text().strip():
                errors.append((w, route, width, response.status))
            if not route or w in (1440,390):
                page.screenshot(path=out/f"{route or 'home'}-{w}.jpg", quality=89)
        print(w, errors, flush=True)
    browser.close()
assert not errors, errors
