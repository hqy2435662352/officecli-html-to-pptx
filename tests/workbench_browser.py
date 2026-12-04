"""Build a presentation through the public Workbench controls."""
from pathlib import Path

from playwright.sync_api import expect


def build_from_saved_source(page):
    page.locator("#check").click()
    expect(page.locator("#build")).to_be_enabled()
    with page.expect_response("**/api/session", timeout=120000) as response:
        page.locator("#build").click()
    build = response.value.json()["document"]["build"]
    assert build["artifact_pair_complete"], build["diagnostics"]
    return Path(build["target_pptx"])
