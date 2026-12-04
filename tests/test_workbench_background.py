from pathlib import Path
import shutil
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from playwright.sync_api import expect
import pytest

from officecli_html_to_pptx.contract import check_contract_text
from workbench_browser import build_from_saved_source


DEMO = (Path(__file__).parents[1] / "examples/demo.html").read_text(encoding="utf-8")


def test_demo_cover_accepts_native_linear_background(tmp_path):
    assert check_contract_text(DEMO, tmp_path / "demo.html").status == "PASS"


@pytest.mark.skipif(shutil.which("officecli") is None, reason="requires real OfficeCLI")
def test_demo_exports_with_editable_background_and_text(editor):
    browser, url, _ = editor
    page = browser.new_page()
    page.goto(url)
    expect(page.locator("#preview-status")).to_have_attribute("data-status", "CURRENT")
    page.locator("#editor").fill(DEMO)
    expect(page.locator("#slide-count")).to_have_text("5")
    page.locator("#save").click()
    path = build_from_saved_source(page)
    with ZipFile(path) as package:
        cover = ET.fromstring(package.read("ppt/slides/slide1.xml"))
        fill = cover.find(".//{*}bgPr/{*}gradFill")
        assert fill is not None
        assert [(stop.get("pos"), stop[0].get("val")) for stop in fill.find("{*}gsLst")] == [
            ("0", "0F172A"), ("100000", "1E293B")]
        assert fill.find("{*}lin").attrib == {"ang": str(45 * 60000), "scaled": "0"}
        assert cover.find(".//{*}sp/{*}txBody//{*}t").text == "html-to-pptx"
        assert ET.fromstring(package.read("ppt/slides/slide2.xml")).find(".//{*}bgPr/{*}solidFill") is not None
    page.close()


def test_gradient_check_respects_target_cascade_and_active_page(tmp_path):
    from officecli_html_to_pptx.workbench_diagnostics import diagnostic_locations

    page = tmp_path / "gradient.html"
    def diagnostics(selector, value, override=""):
        text = f"""<!doctype html><html><head><style>.slide {{ width:1920px; height:1080px; }}
        {selector} {{ background-image: {value}; }}</style></head><body>
        <section class="slide" style="{override}"><p>First</p></section>
        <section class="slide active"><p>Second</p></section></body></html>"""
        findings = check_contract_text(text, page).diagnostics
        return [item for item in diagnostic_locations(text, findings) if item.get("gradient")]

    assert diagnostics(".slide.active", "linear-gradient(to right, navy, white)") == []
    assert diagnostics(".slide:nth-child(2)", "linear-gradient(37.5deg, #abc, white)") == []
    for value in ("radial-gradient(red,blue)", "linear-gradient(red,green,blue)",
                  "linear-gradient(transparent,white)", "linear-gradient(red 10%,blue 80%)"):
        issue, = diagnostics(".slide.active", value + " !important", "background: #ddd !important")
        assert issue["slides"] == issue["background_pages"] == [2]
    issue, = diagnostics(".slide.active", "radial-gradient(red, blue) !important", "background: #fff")
    assert issue["background_pages"] == [1, 2]
    issue, = diagnostics(".slide p", "linear-gradient(red, blue)")
    assert issue["slides"] == [1, 2] and not issue["background_pages"]


def test_background_editor_and_diagnostic_fix_are_page_local(editor):
    browser, url, source = editor
    original = source.read_bytes()
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(url)
    expect(page.locator("#preview-status")).to_have_attribute("data-status", "CURRENT")
    draft = DEMO.replace(".slide-title {", ".slide-title, .slide-closing {").replace(
        "linear-gradient(135deg, #0f172a 0%, #1e293b 100%)", "radial-gradient(#0f172a, #1e293b)")
    page.locator("#editor").fill(draft)
    expect(page.locator("#slide-count")).to_have_text("5")
    page.locator("#check").click()
    problems = page.locator("#diagnostics")
    problems.get_by_role("button", name="修改第 1 页背景", exact=True).click(timeout=3000)
    mode = page.get_by_label("背景类型", exact=True)
    expect(mode).to_have_value("other")
    mode.select_option("solid")
    expect(page.get_by_label("背景颜色", exact=True)).to_have_value("#0f172a")
    page.get_by_role("button", name="应用背景", exact=True).click()
    cover = page.frame_locator("#preview-frame").locator(".slide-title")
    expect(cover).to_have_css("background-image", "none")
    expect(problems.get_by_role("button", name="修改第 1 页背景", exact=True)).to_have_count(0)
    problems.get_by_role("button", name="修改第 5 页背景", exact=True).click()
    expect(mode).to_have_value("other")
    mode.select_option("linear")
    page.get_by_label("渐变起始色", exact=True).fill("#123456")
    page.get_by_label("渐变结束色", exact=True).fill("#abcdef")
    page.get_by_label("渐变角度", exact=True).fill("90")
    page.get_by_role("button", name="应用背景", exact=True).click()
    expect(page.locator("#workflow-check")).to_have_text("检查通过")
    expect(page.locator("#slide-picker")).to_have_value("5")
    assert source.read_bytes() == original
    page.locator("#undo").click()
    expect(page.locator("#workflow-check")).to_contain_text("渐变背景")
    page.locator("#redo").click()
    expect(page.locator("#workflow-check")).to_have_text("检查通过")
    page.locator("#save").click()
    expect(page.locator("#build")).to_be_enabled()
    saved = source.read_text(encoding="utf-8")
    assert "radial-gradient(#0f172a, #1e293b)" in saved
    assert "#123456" in saved and "#abcdef" in saved
    page.get_by_role("button", name="页面背景", exact=True).click()
    expect(mode).to_have_value("linear")
    expect(page.get_by_label("渐变结束色", exact=True)).to_have_value("#abcdef")
    page.close()
