"""Installed Product 0.6.3 Workbench usability and native output checks."""

from __future__ import annotations

import hashlib
from io import BytesIO
from importlib.resources import files
import re
import shutil
import json
import subprocess
import sysconfig
import math
import posixpath
from xml.etree import ElementTree as ET
from zipfile import ZipFile
from pathlib import Path

from PIL import Image, ImageOps
from playwright.sync_api import expect, sync_playwright
import pytest

from workbench_browser import build_from_saved_source


CORPUS = "v06_03_public_corpus.html"
FIXTURES = Path(__file__).parent / "fixtures"


def installed_cli_and_package() -> tuple[Path, Path | None]:
    command = shutil.which("officecli-html-to-pptx", path=sysconfig.get_path("scripts"))
    if command is None:
        pytest.skip("install the Workbench in the Python environment running pytest")
    package = Path(str(files("officecli_html_to_pptx"))).resolve()
    source_package = FIXTURES.parents[1] / "src" / "officecli_html_to_pptx"
    return Path(command), None if package == source_package.resolve() else package


@pytest.fixture
def installed_editor(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    command, package = installed_cli_and_package()
    if package is not None:
        corpus = package / "assets" / "v0_6_3" / "public_corpus.html"
        replacement = package / "assets" / "v0_6_3" / "package-inspected.png"
    else:
        corpus = FIXTURES / CORPUS
        replacement = FIXTURES / "v06_03_package-inspected.png"
    source = tmp_path / CORPUS
    shutil.copy2(corpus, source)
    shutil.copy2(replacement, tmp_path / "v06_03_package-inspected.png")
    process = subprocess.Popen(
        [str(command), "workbench", str(source), "--no-browser", "--json"],
        stdout=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    try:
        startup = json.loads(process.stdout.readline())
        assert startup["status"] == "PASS", startup
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            try:
                yield browser, startup["data"]["url"], source
            finally:
                browser.close()
    finally:
        process.terminate()
        process.wait(timeout=10)


def test_v063_wheel_contains_the_documented_acceptance_assets():
    command, package = installed_cli_and_package()
    if package is None:
        pytest.skip("run this check from the installed Product 0.6.3 wheel")
    report = json.loads(subprocess.check_output([str(command), "capabilities", "--json"], text=True))
    assert report["product"]["version"] == "0.6.3"
    assert report["data"]["contract"]["version"] == "1.3"
    workbench = report["data"]["workbench"]
    assert workbench["canvas_content"]["text_input"] == {
        "enter": "apply",
        "shift_enter": "newline",
        "escape_or_blur": "cancel",
    }
    assert workbench["canvas_resize_rotate"]["resize_input"] == ["drag", "arrow_key_nudge"]
    assert workbench["canvas_resize_rotate"]["rotate_input"] == ["drag", "arrow_key_nudge"]
    assert workbench["inspector"]["chart"]["preview"] == "semantic_projection_from_the_unique_inert_chart_spec"
    assert (package / "assets" / "v0_6_3" / "public_corpus.html").read_bytes() == (
        FIXTURES / CORPUS
    ).read_bytes()
    assert (package / "assets" / "v0_6_3" / "package-inspected.png").read_bytes() == (
        FIXTURES / "v06_03_package-inspected.png"
    ).read_bytes()


def contrast_ratio(foreground: str, background: str) -> float:
    def luminance(value: str) -> float:
        channels = [int(part) / 255 for part in re.findall(r"\d+", value)[:3]]
        linear = [part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4 for part in channels]
        return sum(weight * channel for weight, channel in zip((0.2126, 0.7152, 0.0722), linear))

    first, second = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (first + 0.05) / (second + 0.05)


@pytest.mark.parametrize(
    ("viewport", "density", "color_scheme"),
    [
        ({"width": 1280, "height": 720}, 1, "light"),
        ({"width": 1920, "height": 1080}, 1, "light"),
        ({"width": 1920, "height": 1080}, 1.25, "dark"),
    ],
)
def test_installed_workbench_layout_and_chart_projection(installed_editor, tmp_path, viewport, density, color_scheme):
    browser, url, _source = installed_editor
    page = browser.new_page(viewport=viewport, device_scale_factor=density, color_scheme=color_scheme)
    try:
        page.goto(url)
        expect(page.locator("#preview-status")).to_have_attribute("data-status", "CURRENT")
        expect(page.locator("#slide-count")).to_have_text("3")
        expect(page.get_by_role("tablist", name="下方面板")).to_be_visible()
        expect(page.locator("#footer-preview")).to_contain_text("预览已同步")
        expect(page.locator("#save")).to_be_visible()
        expect(page.locator("#save")).to_contain_text("保存 HTML")
        expect(page.locator("#undo")).to_be_visible()
        expect(page.locator("#redo")).to_be_visible()
        expect(page.locator("#check")).to_contain_text("检查")
        expect(page.get_by_role("button", name="导出 PPTX", exact=True)).to_be_visible()

        layout = page.evaluate("""() => {
          const rect = selector => {
            const {x, y, width, height} = document.querySelector(selector).getBoundingClientRect();
            return {x, y, width, height};
          };
          const rail = document.querySelector('#slide-rail');
          const aside = document.querySelector('main > aside');
          const preview = document.querySelector('#canvas-viewport');
          return {
            width: innerWidth,
            headerWidth: document.querySelector('header').getBoundingClientRect().width,
            railFlow: getComputedStyle(rail).flexDirection,
            railWidth: rail.getBoundingClientRect().width,
            thumbRects: Array.from(rail.querySelectorAll('.slide-thumbnail')).map(node => {
              const {x, y, width, height} = node.getBoundingClientRect();
              return {x, y, width, height};
            }),
            asideWidth: aside.getBoundingClientRect().width,
            asideOverflow: getComputedStyle(aside).overflowY,
            preview: rect('#canvas-viewport'),
            zoomOptions: document.querySelectorAll('#canvas-zoom option').length,
            headerOverflow: document.querySelector('header').scrollWidth > document.querySelector('header').clientWidth,
          };
        }""")
        assert layout["railFlow"] == "column"
        assert layout["railWidth"] >= 68
        assert layout["asideWidth"] >= 220
        assert layout["asideOverflow"] == "auto"
        assert layout["preview"]["width"] > 200 and layout["preview"]["height"] > 100
        assert layout["zoomOptions"] == 5
        assert not layout["headerOverflow"]
        assert len(layout["thumbRects"]) == 3
        for current, following in zip(layout["thumbRects"], layout["thumbRects"][1:]):
            assert following["y"] >= current["y"] + current["height"]
        for button in page.locator("button:visible").all():
            style = button.evaluate(r"""element => {
              const parse = color => {
                const values = color.match(/[\d.]+/g).map(Number);
                return [values[0], values[1], values[2], values[3] ?? 1];
              };
              const over = (foreground, background) => {
                const [red, green, blue, alpha] = foreground;
                return [red, green, blue].map((channel, index) =>
                  channel * alpha + background[index] * (1 - alpha));
              };
              let background = [255, 255, 255];
              const ancestors = [];
              for (let node = element.parentElement; node; node = node.parentElement) ancestors.push(node);
              for (const node of ancestors.reverse()) {
                background = over(parse(getComputedStyle(node).backgroundColor), background);
              }
              background = over(parse(getComputedStyle(element).backgroundColor), background);
              const foreground = over(parse(getComputedStyle(element).color), background);
              const css = value => "rgb(" + value.map(Math.round).join(", ") + ")";
              return {foreground: css(foreground), background: css(background)};
            }""")
            assert contrast_ratio(style["foreground"], style["background"]) >= 4.5, {
                "id": button.get_attribute("id"),
                "label": button.get_attribute("aria-label"),
                **style,
            }

        page.keyboard.press("Tab")
        expect(page.locator("#save")).to_be_focused()
        source_tab = page.locator('[data-panel="source"]')
        diagnostics_tab = page.locator('[data-panel="diagnostics"]')
        diagnostics_tab.click()
        expect(page.locator("#editor")).to_be_hidden()
        expect(diagnostics_tab).to_have_attribute("aria-selected", "true")
        expect(page.locator("#diagnostics-panel")).to_be_visible()
        source_tab.click()
        expect(page.locator("#editor")).to_be_visible()

        page.locator("#slide-picker").select_option("2")
        preview = page.frame_locator("#preview-frame")
        expect(preview.locator(".slide[data-workbench-slide-state='current']")).to_have_attribute(
            "data-workbench-slide", "2"
        )
        expect(preview.locator(".slide[data-workbench-slide='1']")).to_be_hidden()
        expect(page.locator("#slide-picker")).to_have_value("2")
        expect(page.locator("#footer-page")).to_contain_text("第 2 / 3 页")
        page.locator("#slide-picker").select_option("1")
        expect(preview.locator(".slide[data-workbench-slide-state='current']")).to_have_attribute(
            "data-workbench-slide", "1"
        )
        expect(page.locator("#footer-page")).to_contain_text("第 1 / 3 页")
        page.locator("#canvas-zoom").select_option("1.25")
        scale = preview.locator("body").evaluate("element => new DOMMatrix(getComputedStyle(element).transform).a")
        assert scale == pytest.approx(1.25)
        page.locator("#fit-canvas").click()
        expect(page.locator("#canvas-zoom")).to_have_value("fit")
        toggle = page.locator("#rail-toggle")
        toggle.click()
        expect(toggle).to_have_attribute("aria-expanded", "false")
        expect(page.locator("body")).to_have_class(re.compile("rail-collapsed"))
        toggle.click()
        expect(toggle).to_have_attribute("aria-expanded", "true")
        page.locator("#slide-picker").select_option("2")
        preview = page.frame_locator("#preview-frame")
        preview.locator("#semantic-chart").click()
        expect(preview.locator("#semantic-chart .workbench-chart-projection")).to_be_visible()
        expect(preview.locator("#semantic-chart .workbench-chart-projection")).to_contain_text("Series")
        expect(page.locator("#selection-status")).to_have_attribute("data-mapping", "mapped")
        expect(page.locator("#footer-selection")).to_contain_text("图表")

        page.screenshot(path=str(tmp_path / f"workbench-{viewport['width']}x{viewport['height']}-dpr{density}-{color_scheme}.png"))
    finally:
        page.close()


def test_workspace_dividers_resize_restore_and_keep_the_document_clean(installed_editor):
    browser, url, source = installed_editor
    original = source.read_bytes()
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    try:
        page.goto(url)
        expect(page.locator("#preview-status")).to_have_attribute("data-status", "CURRENT")
        assert page.locator(".topbar").bounding_box()["height"] <= 40
        expected = {}
        for pane, dx, dy in (("rail", 82, 0), ("inspector", -64, 0), ("dock", 0, -90)):
            divider = page.locator(f"#{pane}-divider")
            size = int(divider.get_attribute("aria-valuenow"))
            box = divider.bounding_box()
            x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            page.mouse.move(x, y)
            page.mouse.down()
            page.mouse.move(x + dx, y + dy, steps=8)
            with page.expect_response("**/api/workspace/layout") as response:
                page.mouse.up()
            assert response.value.ok
            expected[pane] = size + abs(dx or dy)
            expect(divider).to_have_attribute("aria-valuenow", str(expected[pane]))
        page.locator("#tab-diagnostics").click()
        expect(page.locator("#dock-divider")).to_have_attribute("aria-valuenow", str(expected["dock"]))
        page.locator("#dock-toggle").click()
        expect(page.locator("#dock-divider")).to_be_hidden()
        page.locator("#tab-source").click()
        page.locator("#rail-toggle").click()
        expect(page.locator("#rail-divider")).to_be_hidden()
        page.locator("#rail-toggle").click()
        page.reload()
        for pane, size in expected.items():
            expect(page.locator(f"#{pane}-divider")).to_have_attribute("aria-valuenow", str(size))
        page.set_viewport_size({"width": 820, "height": 620})
        assert page.locator("#preview-panel").bounding_box()["width"] >= 259
        assert page.locator("#canvas-viewport").bounding_box()["height"] >= 149
        page.set_viewport_size({"width": 1440, "height": 900})
        dock = page.locator("#dock-divider")
        with page.expect_response("**/api/workspace/layout"):
            dock.press("ArrowUp")
        expect(dock).to_have_attribute("aria-valuenow", str(expected["dock"] + 16))
        with page.expect_response("**/api/workspace/layout"):
            dock.dblclick()
        expect(dock).to_have_attribute("aria-valuenow", "208")
        expect(page.locator("#file-state")).to_have_text("已保存")
        assert source.read_bytes() == original
        page.set_viewport_size({"width": 390, "height": 740})
        expect(page.locator("#rail-divider")).to_be_hidden()
        expect(page.locator("#inspector-divider")).to_be_hidden()
        expect(dock).to_be_visible()
    finally:
        page.close()


def test_built_artifact_actions_and_shortcuts(installed_editor, tmp_path):
    browser, url, _source = installed_editor
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    actions = []
    target = str(tmp_path / "deck-r01.pptx")
    record = {
        "status": "VISUAL_REVIEW_REQUIRED",
        "target_pptx": target,
        "target_evidence": str(tmp_path / "deck-r01.evidence"),
        "artifact_pair_complete": True,
        "initiating_sha256": "test",
    }
    fail_first_open = True

    def add_build_record(route):
        response = route.fetch()
        body = response.json()
        body["document"]["build_records"] = [record]
        body["document"]["build"] = record
        body["recovery"] = {"available": True}
        route.fulfill(response=response, json=body)

    def record_action(route):
        nonlocal fail_first_open
        payload = route.request.post_data_json
        actions.append(payload)
        if payload["action"] == "open" and fail_first_open:
            fail_first_open = False
            route.fulfill(status=503, json={"ok": False, "error": {"code": "open_failed", "message": "系统未能打开 PPTX。"}})
            return
        route.fulfill(json={"ok": True, "mode": "directory" if payload["action"] == "reveal" else "file", **payload})

    page.route("**/api/session", add_build_record)
    page.route("**/api/preview", add_build_record)
    page.route("**/api/build-artifact-action", record_action)
    try:
        page.goto(url)
        expect(page.locator("#open-build")).to_be_visible()
        expect(page.locator("#reveal-build")).to_be_visible()
        expect(page.locator("#open-build")).to_have_attribute("aria-keyshortcuts", "Alt+Shift+O")
        expect(page.locator("#reveal-build")).to_have_attribute("aria-keyshortcuts", "Alt+Shift+F")

        page.locator("#open-build").click()
        expect(page.locator("#message")).to_contain_text("系统未能打开 PPTX")
        page.locator("#open-build").click()
        expect(page.locator("#message")).to_contain_text("已请求系统打开 PPTX")
        page.locator("#reveal-build").click()
        expect(page.locator("#message")).to_contain_text("已请求打开 PPTX 所在目录")
        page.locator('[data-panel="build"]').click()
        page.get_by_role("button", name="打开 PPTX").click()
        expect(page.locator("#message")).to_contain_text("已请求系统打开 PPTX")
        page.locator("body").click(position={"x": 8, "y": 8})
        page.keyboard.press("Alt+Shift+O")
        expect(page.locator("#message")).to_contain_text("已请求系统打开 PPTX")
        page.keyboard.press("Alt+Shift+F")
        expect(page.locator("#message")).to_contain_text("已请求打开 PPTX 所在目录")
        preview = page.frame_locator("#preview-frame")
        preview.get_by_role("heading", name="包装线交付复核").click()
        page.keyboard.press("Alt+Shift+O")
        expect(page.locator("#message")).to_contain_text("已请求系统打开 PPTX")
        heading = preview.get_by_role("heading", name="包装线交付复核")
        heading.dblclick()
        edit_field = preview.locator('[data-workbench-text-editing="true"]')
        expect(edit_field).to_be_focused()
        page.keyboard.press("Alt+Shift+O")
        expect(edit_field).to_be_focused()

        page.locator('[data-panel="source"]').click()
        page.locator("#editor").focus()
        page.keyboard.press("Alt+Shift+O")
        assert len(actions) == 7
        assert [item["action"] for item in actions] == ["open", "open", "reveal", "open", "open", "reveal", "open"]
        assert all(item["target_pptx"] == target for item in actions)
        expect(page.locator("#recover")).to_be_visible()
        for width in (360, 1024):
            page.set_viewport_size({"width": width, "height": 768})
            expect(page.get_by_role("button", name="导出 PPTX", exact=True)).to_be_in_viewport(ratio=1)
    finally:
        page.close()


def apply_canvas_edit(page, action, endpoint="/api/inspector/apply"):
    with page.expect_response(lambda response: response.url.endswith(endpoint)) as response:
        action()
    result = response.value.json()
    assert result["ok"], result.get("error")
    expect(page.locator("#source-diff")).to_have_text(result["source_patch"]["diff"])
    return result


def select_canvas_object(page, frame, locator):
    locator.click()
    expect(page.locator("#selection-status")).to_have_attribute("data-mapping", "mapped")
    expect(page.locator("#inspector-type")).to_be_visible()


def drag_canvas_target(page, frame, target, dx, dy):
    box = target.bounding_box()
    assert box is not None
    start = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(start[0] + dx, start[1] + dy, steps=5)
    return apply_canvas_edit(page, page.mouse.up)


def rotate_canvas_object(page, frame, target, degrees):
    knob = frame.locator("[data-workbench-handle='rotate']")
    expect(knob).to_be_visible()
    target_box = target.bounding_box()
    knob_box = knob.bounding_box()
    assert target_box and knob_box
    center = (target_box["x"] + target_box["width"] / 2, target_box["y"] + target_box["height"] / 2)
    start = (knob_box["x"] + knob_box["width"] / 2, knob_box["y"] + knob_box["height"] / 2)
    page.mouse.move(*start)
    page.mouse.down()
    radians = math.radians(degrees)
    offset = (start[0] - center[0], start[1] - center[1])
    destination = (
        center[0] + offset[0] * math.cos(radians) - offset[1] * math.sin(radians),
        center[1] + offset[0] * math.sin(radians) + offset[1] * math.cos(radians),
    )
    page.mouse.move(*destination, steps=8)
    return apply_canvas_edit(page, page.mouse.up)


def native_slide_objects(pptx):
    ns = {
        "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
        "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
        "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    }
    with ZipFile(pptx) as archive:
        slide = ET.fromstring(archive.read("ppt/slides/slide1.xml"))
        relationships = ET.fromstring(archive.read("ppt/slides/_rels/slide1.xml.rels"))
        targets = {item.get("Id"): item.get("Target") for item in relationships}
        objects = []
        for shape in slide.findall("p:cSld/p:spTree/p:sp", ns):
            transform = shape.find("p:spPr/a:xfrm", ns)
            if transform is None:
                continue
            offset, extent = transform.find("a:off", ns), transform.find("a:ext", ns)
            text = "".join(node.text or "" for node in shape.findall(".//a:t", ns))
            objects.append({
                "kind": "textbox" if shape.find("p:nvSpPr/p:cNvSpPr", ns).get("txBox") == "1" else "shape",
                "text": text,
                "bounds_pt": [int(offset.get(axis)) / 12700 for axis in ("x", "y")]
                    + [int(extent.get(axis)) / 12700 for axis in ("cx", "cy")],
                "rotation": int(transform.get("rot", 0)) / 60000,
            })
        for picture in slide.findall("p:cSld/p:spTree/p:pic", ns):
            transform = picture.find("p:spPr/a:xfrm", ns)
            offset, extent = transform.find("a:off", ns), transform.find("a:ext", ns)
            blip = picture.find("p:blipFill/a:blip", ns)
            target = posixpath.normpath(posixpath.join("ppt/slides", targets[blip.get(f"{{{ns['r']}}}embed")])).lstrip("/")
            objects.append({
                "kind": "picture",
                "bounds_pt": [int(offset.get(axis)) / 12700 for axis in ("x", "y")]
                    + [int(extent.get(axis)) / 12700 for axis in ("cx", "cy")],
                "rotation": int(transform.get("rot", 0)) / 60000,
                "bytes": archive.read(target),
            })
        return objects


def preview_source_geometry(frame, selector):
    return frame.locator(selector).evaluate(r"""element => {
      const css = getComputedStyle(element);
      const angle = element.style.transform.match(/rotate\(\s*(-?[\d.]+)deg\s*\)/);
      return {
        left: parseFloat(css.left), top: parseFloat(css.top),
        width: parseFloat(css.width), height: parseFloat(css.height),
        rotation: angle ? parseFloat(angle[1]) : 0
      };
    }""")


@pytest.mark.skipif(shutil.which("officecli") is None, reason="requires real OfficeCLI to build the native deck")
def test_axis_title_edits_reach_the_native_chart(installed_editor):
    browser, url, source = installed_editor
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    page.goto(url)
    original = source.read_bytes()
    frame = page.frame_locator("#preview-frame")
    page.locator("#slide-rail button[data-slide-index='2']").click()
    chart = frame.locator("#semantic-chart")
    for field, before, after in (
        ("category_axis_title", "物料", ""),
        ("value_axis_title", "数量", "检查数量（件）"),
    ):
        chart.click()
        control = page.get_by_label(f"{field} value", exact=True)
        expect(control).to_have_value(before)
        control.fill(after)
        apply_canvas_edit(page, page.locator("#inspector-apply").click)
    expect(chart.locator(".workbench-chart-projection")).to_contain_text("Axes: — / 检查数量（件）")
    assert source.read_bytes() == original
    page.locator("#save").click()
    expect(page.locator("#state")).to_have_text("SAVED")
    pptx = build_from_saved_source(page)

    with ZipFile(pptx) as archive:
        part, = [p for p in archive.namelist() if "/charts/" in p and p.endswith(".xml")]
        plot = ET.fromstring(archive.read(part)).find(".//{*}plotArea")
    assert plot.find("{*}catAx") is not None
    assert plot.find("{*}catAx/{*}title") is None
    assert plot.findtext("{*}valAx/{*}title//{*}t") == "检查数量（件）"
    assert plot.find("{*}valAx/{*}numFmt").get("formatCode") == "0"


@pytest.mark.skipif(shutil.which("officecli") is None, reason="requires real OfficeCLI to build the native deck")
def test_installed_author_workflow_builds_and_reads_back_the_native_deck(installed_editor, tmp_path):
    browser, url, source = installed_editor
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    page.goto(url)
    original = source.read_text(encoding="utf-8")
    frame = page.frame_locator("#preview-frame")
    expect(page.locator("#preview-status")).to_have_attribute("data-status", "CURRENT")

    title_text = '包装线复核 <A&B> · "二线"'
    title = frame.locator(".slide[data-workbench-slide='1'] .slide-title")
    select_canvas_object(page, frame, title)
    title.dblclick()
    text_input = frame.get_by_role("textbox", name="编辑幻灯片文本")
    expect(text_input).to_be_focused()
    text_input.fill(title_text)
    apply_canvas_edit(page, lambda: text_input.press("Enter"))
    escaped = title_text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    assert escaped in page.locator("#editor").input_value()
    select_canvas_object(page, frame, title)
    drag_canvas_target(page, frame, title, 10, 6)

    simple = frame.locator(".simple-leaf")
    select_canvas_object(page, frame, simple)
    color = page.locator('input[aria-label="color value"]')
    color.fill("#0f766e")
    apply_canvas_edit(page, page.locator("#inspector-apply").click)
    expect(frame.locator(".shared-sibling")).to_have_css("color", "rgb(21, 94, 117)")
    expect(simple).to_have_css("color", "rgb(15, 118, 110)")

    parent = frame.locator(".mixed-parent")
    select_canvas_object(page, frame, parent)
    expect(page.locator('[aria-label="text value"]')).to_be_disabled()
    parent.dblclick()
    expect(parent).to_be_focused()
    parent.press("Escape")
    run = frame.locator(".mixed-parent span")
    run.dblclick()
    text_input = frame.get_by_role("textbox", name="编辑幻灯片文本")
    expect(text_input).to_be_focused()
    text_input.fill("临时修改")
    text_input.press("Escape")
    expect(text_input).to_be_hidden()
    expect(frame.locator(".mixed-parent span")).to_have_text("独立文字片段")

    shape = frame.locator(".safe-shape")
    select_canvas_object(page, frame, shape)
    drag_canvas_target(page, frame, shape, -18, -3)
    select_canvas_object(page, frame, shape)
    resize = frame.locator("[data-workbench-handle='se']")
    box = resize.bounding_box()
    assert box
    start = (box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(start[0] + 12, start[1] + 8, steps=5)
    apply_canvas_edit(page, page.mouse.up)
    select_canvas_object(page, frame, shape)
    rotate_canvas_object(page, frame, shape, 15)
    expect(shape).to_have_attribute("style", re.compile(r"rotate\("))

    shape_count = frame.locator(".safe-shape")
    expect(shape_count).to_have_count(1)
    apply_canvas_edit(page, page.locator("#duplicate-object").click)
    expect(shape_count).to_have_count(2)
    apply_canvas_edit(page, page.locator("#undo").click, "/api/history/undo")
    expect(shape_count).to_have_count(1)
    apply_canvas_edit(page, page.locator("#redo").click, "/api/history/redo")
    expect(shape_count).to_have_count(2)
    shape_count.last.click()
    apply_canvas_edit(page, page.locator("#delete-object").click)
    expect(shape_count).to_have_count(1)
    assert source.read_text(encoding="utf-8") == original

    referenced = frame.locator("#referenced-shape")
    select_canvas_object(page, frame, referenced)
    expect(page.locator("#duplicate-object")).to_be_disabled()
    expect(page.locator("#delete-object")).to_be_disabled()
    expect(page.locator("#delete-object")).to_have_attribute("title", re.compile("referenced by another element"))

    package = frame.locator(".package-picture")
    select_canvas_object(page, frame, package)
    drag_canvas_target(page, frame, package, 12, -4)
    select_canvas_object(page, frame, package)
    with page.expect_file_chooser() as chooser:
        page.locator("#replace-picture").click()
    replacement = tmp_path / "v06_03_package-inspected.png"
    chooser.value.set_files(str(replacement))
    image_edit = apply_canvas_edit(page, page.locator("#inspector-apply").click)
    assert "data:image/png;base64," in image_edit["document"]["text"]
    assert "data:image/png;base64," in page.locator("#source-diff").inner_text()

    page.locator("#slide-rail button[data-slide-index='2']").click()
    expect(frame.locator("#merged-anchor")).to_be_visible()
    frame.locator("#merged-anchor").click()
    expect(page.locator("#inspector-type")).to_contain_text("表格单元格")
    frame.locator("#semantic-chart").click()
    chart = frame.locator("#semantic-chart .workbench-chart-projection")
    expect(chart).to_be_visible()
    expect(chart).to_have_attribute("aria-label", "column chart semantic projection: 3 categories, 2 series")
    assert "已检查" in chart.text_content()
    assert "纸箱" in chart.text_content()
    page.locator("#slide-rail button[data-slide-index='3']").click()
    localized = frame.locator("#localized-fallback")
    localized.click()
    expect(page.locator("#inspector-type")).to_contain_text("局部视觉回退")
    expect(page.locator('[aria-label="text value"]')).to_be_disabled()
    expect(page.locator("#replace-picture")).to_be_hidden()
    page.locator("#slide-rail button[data-slide-index='1']").click()
    expect(frame.locator(".package-picture")).to_be_visible()
    title_geometry = preview_source_geometry(frame, ".slide[data-workbench-slide='1'] .slide-title")
    shape_geometry = preview_source_geometry(frame, ".slide[data-workbench-slide='1'] .safe-shape")
    picture_geometry = preview_source_geometry(frame, ".slide[data-workbench-slide='1'] .package-picture")
    assert title_geometry["left"] > 100 and title_geometry["top"] > 64
    assert title_geometry["width"] == 1720 and title_geometry["height"] == 76 and title_geometry["rotation"] == 0
    assert shape_geometry["left"] < 1030 and shape_geometry["top"] < 232
    assert shape_geometry["width"] > 360 and shape_geometry["height"] > 220
    assert shape_geometry["rotation"] == pytest.approx(15, abs=0.2)
    assert picture_geometry["left"] > 1160 and picture_geometry["top"] < 560
    assert picture_geometry["width"] == 440 and picture_geometry["height"] == 294 and picture_geometry["rotation"] == 0

    page.locator('[data-panel="source"]').click()
    page.locator("#save").click()
    expect(page.locator("#state")).to_have_text("SAVED")
    saved = source.read_text(encoding="utf-8")
    assert "data-workbench" not in saved
    assert escaped in saved
    saved_sha = hashlib.sha256(source.read_bytes()).hexdigest()
    expect(page.locator("#source-sha")).to_have_text(saved_sha)
    expect(page.locator("#draft-sha")).to_have_text(saved_sha)
    assert page.locator("#editor").input_value() == saved
    page.locator("#check").click()
    expect(page.locator("#contract-status")).to_have_text("PASS")
    expect(page.locator("#build")).to_be_enabled()

    pptx = build_from_saved_source(page)
    evidence = pptx.with_suffix(".evidence")
    assert (evidence / "validate.json").is_file()
    assert (evidence / "issues.json").is_file()
    assert json.loads((evidence / "validate.json").read_text())["status"] == "PASS"
    assert json.loads((evidence / "issues.json").read_text())["status"] == "PASS"
    result = json.loads((evidence / "readback.json").read_text())
    readback = result["objects"]
    assert {"shape", "picture", "textbox", "table", "chart"} <= {item["kind"] for item in readback}
    assert title_text in [item.get("text") for item in readback]
    native_objects = native_slide_objects(pptx)
    shapes = [item for item in native_objects if item["kind"] == "shape" and item["text"] == "抽检完成"]
    assert len(shapes) == 1
    actual_shape, = shapes
    expected_shape_bounds = [
        shape_geometry["left"] / 2, shape_geometry["top"] / 2,
        shape_geometry["width"] / 2, shape_geometry["height"] / 2,
    ]
    assert actual_shape["bounds_pt"] == pytest.approx(expected_shape_bounds, abs=0.05)
    assert actual_shape["rotation"] == pytest.approx(shape_geometry["rotation"], abs=0.02)
    title_object, = [item for item in native_objects if item["kind"] == "textbox" and item["text"] == title_text]
    assert title_object["bounds_pt"] == pytest.approx(
        [title_geometry[key] / 2 for key in ("left", "top", "width", "height")], abs=0.05
    )
    assert title_object["rotation"] == pytest.approx(0, abs=0.02)
    title_readback = next(item for item in readback if item["kind"] == "textbox" and item["text"] == title_text)
    assert title_readback["bounds_pt"] == pytest.approx(title_object["bounds_pt"], abs=0.05)
    assert float(title_readback["properties"].get("rotation", 0)) == pytest.approx(0, abs=0.02)
    shape_readback = next(item for item in readback if item["kind"] == "shape" and item["text"] == "抽检完成")
    assert shape_readback["bounds_pt"] == pytest.approx(actual_shape["bounds_pt"], abs=0.05)
    assert float(shape_readback["properties"]["rotation"]) == pytest.approx(actual_shape["rotation"], abs=0.02)
    picture, = [item for item in native_objects if item["kind"] == "picture"]
    assert picture["bounds_pt"] == pytest.approx(
        [picture_geometry[key] / 2 for key in ("left", "top", "width", "height")], abs=0.05
    )
    assert picture["rotation"] == pytest.approx(picture_geometry["rotation"], abs=0.02)
    picture_readback = next(item for item in readback if item["kind"] == "picture")
    assert picture_readback["bounds_pt"] == pytest.approx(picture["bounds_pt"], abs=0.05)
    assert float(picture_readback["properties"].get("rotation", 0)) == pytest.approx(0, abs=0.02)
    fingerprint = hashlib.sha256(picture["bytes"]).hexdigest()
    assert next(item for item in readback if item["kind"] == "picture")["metadata"]["picture"]["content_fingerprint"] == fingerprint
    with Image.open(replacement) as supplied, Image.open(BytesIO(picture["bytes"])) as embedded:
        expected = ImageOps.contain(supplied.convert("RGBA"), embedded.size, Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", embedded.size)
        canvas.paste(expected, ((canvas.width - expected.width) // 2, (canvas.height - expected.height) // 2))
        assert embedded.convert("RGBA").tobytes() == canvas.tobytes()

    first_hash = hashlib.sha256(pptx.read_bytes()).hexdigest()
    first_evidence = json.loads((evidence / "visual-review.json").read_text(encoding="utf-8"))
    assert first_evidence["author_html"]["sha256"] == saved_sha
    second_pptx = build_from_saved_source(page)
    assert second_pptx != pptx
    assert hashlib.sha256(pptx.read_bytes()).hexdigest() == first_hash
    second_evidence = json.loads((second_pptx.with_suffix(".evidence") / "visual-review.json").read_text(encoding="utf-8"))
    assert second_evidence["author_html"]["sha256"] == saved_sha
