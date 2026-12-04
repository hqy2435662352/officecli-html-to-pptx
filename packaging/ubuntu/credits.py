"""Extract the complete text, including the licenses collapsed in the browser UI."""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=sys.argv[1])
    page = browser.new_page()
    page.goto("chrome://credits/")
    credits = page.locator("body").text_content()
    if len(credits) < 100_000 or "Redistribution" not in credits:
        raise ValueError("Chromium component notices are incomplete")
    Path(sys.argv[2]).write_text(credits, encoding="utf-8")
    browser.close()
