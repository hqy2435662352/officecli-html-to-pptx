import json
from pathlib import Path
import subprocess

import pytest
import pytest_asyncio
from playwright.sync_api import sync_playwright

from officecli_html_to_pptx.measurement import extract_measurements

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def minimal_html() -> Path:
    return FIXTURES_DIR / "minimal.html"


@pytest.fixture
def tmp_pptx(tmp_path: Path) -> Path:
    return tmp_path / "output.pptx"


@pytest_asyncio.fixture(scope="session")
async def minimal_measurements() -> list[dict]:
    """Extract measurements once per test session — avoids repeated browser launches."""
    return await extract_measurements(str(FIXTURES_DIR / "minimal.html"))


@pytest.fixture
def editor(tmp_path, request, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    fixture_name = getattr(request, "param", "v06_03_move.html")
    source = tmp_path / fixture_name
    source.write_bytes((FIXTURES_DIR / fixture_name).read_bytes())
    p = subprocess.Popen(
        ["officecli-html-to-pptx", "workbench", str(source), "--no-browser", "--json"],
        stdout=subprocess.PIPE, text=True, encoding="utf-8",
    )
    try:
        startup = json.loads(p.stdout.readline())
        assert startup["status"] == "PASS", startup["status"]
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            yield browser, startup["data"]["url"], source
            browser.close()
    finally:
        p.terminate()
        p.wait(timeout=10)
