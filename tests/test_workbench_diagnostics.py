from pathlib import Path

from playwright.sync_api import expect


def test_diagnostics_explain_demo_and_follow_current_draft(editor):
    browser, url, source = editor
    original = source.read_bytes()
    demo = (Path(__file__).parents[1] / "examples/demo.html").read_text()
    demo = demo.replace("linear-gradient(135deg,", "radial-gradient(circle,")
    gradient = next(line for line in demo.splitlines() if "radial-gradient(" in line)
    line_no = demo.splitlines().index(gradient) + 1
    page = browser.new_page()
    try:
        page.goto(url)
        expect(page.locator("#preview-status")).to_have_attribute("data-status", "CURRENT")
        code = page.locator("#editor")
        code.fill(demo)
        expect(page.locator("#slide-count")).to_have_text("5")
        page.locator("#slide-picker").select_option("2")
        page.locator("#dock-toggle").click()
        page.locator("#check").click()
        panel = page.locator("#diagnostics-panel")
        expect(panel).to_be_visible()
        expect(panel).to_contain_text("渐变背景无法导出")
        expect(panel).to_contain_text("#0f172a")
        expect(panel.locator("details")).not_to_have_attribute("open", "")
        assert "OfficeCLI contract" not in panel.inner_text()
        expect(page.locator("#build")).to_be_disabled()
        expect(page.locator("#slide-picker")).to_have_value("2")
        panel.get_by_role("button", name="查看第 1 页", exact=True).click()
        expect(page.locator("#slide-picker")).to_have_value("1")
        panel.get_by_text("技术详情", exact=True).click()
        expect(panel).to_contain_text("unsupported_visible_css")
        panel.get_by_role("button", name=f"定位源码 · 第 {line_no} 行").click()
        expect(code).to_be_focused()
        expect(page.locator("#source-lines .code-active")).to_have_text(str(line_no))
        assert code.evaluate("e => e.value.slice(0, e.selectionStart).split('\\n').length") == line_no
        expect(page.locator("#workflow-check")).to_contain_text("第 1 页")
        page.locator("#workflow-check").click()
        expect(panel).to_be_visible()
        page.locator("#tab-source").click()
        code.fill(demo.replace(gradient, ""))
        page.locator("#tab-diagnostics").click()
        expect(panel).to_contain_text("重新检查")
        expect(panel.get_by_role("button", name="查看第 1 页")).to_have_count(0)
        page.locator("#check").click()
        expect(page.locator("#workflow-check")).to_have_text("检查通过")
        expect(page.locator("#diagnostics-count")).to_have_text("0")
        expect(page.locator("#build")).to_be_disabled()
        assert source.read_bytes() == original
        page.locator("#save").click()
        expect(page.locator("#build")).to_be_enabled()
    finally:
        page.close()


def test_check_locations_track_shared_rules_and_ambiguous_sources(tmp_path):
    from officecli_html_to_pptx.contract import check_contract_text
    from officecli_html_to_pptx.workbench_diagnostics import diagnostic_locations

    text = """<!doctype html><html><head><style>
    .slide { width:1920px; height:1080px }
    /* Employed outside of page 1 too */ .slide .accent { background-image:radial-gradient(red, blue); }
    :unsupported-pseudo .accent { filter:blur(2px); }
    .accent { box-shadow:1px 1px red; }
    .accent { box-shadow:1px 1px red; }
    </style></head><body>
    <section class="slide active"><p class="accent">first</p></section>
    <section class="slide"><p style="writing-mode:vertical-rl">middle</p></section>
    <section class="slide"><p class="accent">last</p></section><style>.slide.active .accent { transform:scale(2); }</style></body></html>""".replace("\n", "\r\n")
    checked = check_contract_text(text, tmp_path / "shared.html")
    locations = diagnostic_locations(text, checked.diagnostics)
    by_property = {item.get("property"): item for item in locations}
    gradient = by_property["background-image"]
    assert (gradient["slides"], gradient["line"], gradient["gradient"]) == ([1, 3], 3, True)
    assert "solid_color" not in gradient
    assert not gradient.get("background_pages")
    assert (by_property["writing-mode"]["slides"], by_property["writing-mode"]["line"]) == ([2], 9)
    assert (by_property["filter"]["slides"], by_property["filter"]["line"]) == ([], 4)
    assert by_property["box-shadow"]["slides"] == [1, 3]
    assert by_property["box-shadow"]["line"] is None
    assert "gradient" not in by_property["box-shadow"]
    assert (by_property["transform"]["slides"], by_property["transform"]["line"]) == ([], 10)
