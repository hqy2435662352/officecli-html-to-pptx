"""Authoritative Move through the installed editor, saved source and native PPTX."""
from __future__ import annotations

from pathlib import Path
import re
import shutil
from xml.etree import ElementTree as ET
from zipfile import ZipFile

import pytest
from playwright.sync_api import expect

from workbench_browser import build_from_saved_source

from officecli_html_to_pptx.workbench import WorkbenchError, WorkbenchSession
from officecli_html_to_pptx.workbench_move import apply_move, inspect_move
from officecli_html_to_pptx.workbench_preview import build_preview

FIXTURE = Path(__file__).parent / "fixtures/v06_03_move.html"
SOURCE = FIXTURE.read_text(encoding="utf-8")
TITLE = '<h1 id="title" class="heading">'


def title_selection(text, tmp_path):
    preview = build_preview(text, asset_root=tmp_path, resource_base_url="/", preview_origin="http://localhost")
    return next(s for s in preview.source_map.values() if s["attributes"].get("id") == "title")


@pytest.mark.parametrize("css", [
    "left: 10%", "width: auto", "left: 1px !important", "left:var(--x)", "transform:scale(2)",
    "inset-inline-start:20px", "left:12px;left:10px", "right:0", "position:relative",
])
def test_unsafe_geometry_preserves_source(css, tmp_path):
    text = SOURCE.replace(TITLE, TITLE[:-1] + ' style="' + css + '">')
    selection = title_selection(text, tmp_path)
    assert not inspect_move(text, selection)["editable"]
    with pytest.raises(ValueError):
        apply_move(text, selection, {"dx": 1, "dy": 2})


def test_inline_move_changes_only_its_exact_tokens(tmp_path):
    text = SOURCE.replace(TITLE, TITLE[:-1] + ' style="color:red; left:110px;  top:70px;">')
    result = apply_move(text, title_selection(text, tmp_path), {"dx": -2.5, "dy": 3})
    assert result["text"] == text.replace("left:110px;  top:70px;", "left:107.5px;  top:73px;")
    assert not result["local_override"]


def test_old_gesture_and_external_edit_preserve_draft(tmp_path):
    path = tmp_path / "deck.html"
    path.write_text(SOURCE, encoding="utf-8")
    session = WorkbenchSession.open(path, recovery_root=tmp_path / "recovery")
    session.start()
    try:
        p = session.render_preview(SOURCE)
        marker = title_selection(SOURCE, tmp_path)["marker"]
        identity = (marker, p["revision"], p["draft_revision"], p["draft_sha256"])
        session.preview_selection(*identity)
        session.update_draft(SOURCE + "\n", p["draft_revision"], p["draft_sha256"])
        session.update_draft(SOURCE, session.document.draft_revision, session.document.draft_sha256)
        with pytest.raises(WorkbenchError, match="stale"):
            session.apply_inspector(*identity, {"kind": "move", "dx": 1, "dy": 0})
        p = session.render_preview(SOURCE)
        identity = (marker, p["revision"], p["draft_revision"], p["draft_sha256"])
        session.preview_selection(*identity)
        path.write_text("external edit", encoding="utf-8")
        with pytest.raises(WorkbenchError, match="source changed"):
            session.apply_inspector(*identity, {"kind": "move", "dx": 1, "dy": 0})
        assert session.document.text == SOURCE
        assert session.document.draft_revision == identity[2]
        assert path.read_text(encoding="utf-8") == "external edit"
    finally:
        session.close()


def drag_title(page, dx, dy, *, cancel=None):
    title = page.frame_locator("#preview-frame").locator("#title")
    title.scroll_into_view_if_needed()
    rect = title.bounding_box()
    x, y = round(rect["x"] + 12), round(rect["y"] + 12)
    page.mouse.move(x, y)
    page.mouse.down()
    expect(page.locator("#selection-status")).to_contain_text("可移动")
    page.mouse.move(x + dx, y + dy, steps=4)
    if cancel == "escape":
        page.keyboard.press("Escape")
    if cancel == "blur":
        page.locator("#go-source").focus()
    page.mouse.up()


@pytest.mark.parametrize(("width", "height", "density", "zoom"), [
    (1280, 720, 1, "fit"), (1920, 1080, 1.25, "1"), (1280, 720, 1, "0.5"),
])
def test_zoom_drag_cancel_and_keyboard(editor, width, height, density, zoom):
    browser, url, source = editor
    page = browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=density)
    page.goto(url)
    page.locator("#canvas-zoom").select_option(zoom)
    for reason in ("escape", "blur"):
        drag_title(page, 20, 10, cancel=reason)
        expect(page.locator("#state")).to_have_text("CLEAN")
        assert page.locator("#editor").input_value() == SOURCE
    frame = page.frame_locator("#preview-frame")
    scale = frame.locator("body").evaluate("e => new DOMMatrix(getComputedStyle(e).transform).a")
    drag_title(page, 40, 20)
    expect(page.locator("#state")).to_have_text("DIRTY")
    expect(page.locator("#selection-status")).to_contain_text("可移动")
    def coords(e):
        return e.evaluate("n => [parseFloat(n.style.left), parseFloat(n.style.top)]")
    title = frame.locator("#title")
    expect(title).to_have_attribute("style", re.compile("left:"))
    left, top = coords(title)
    assert [left, top] == pytest.approx([120 + 40 / scale, 80 + 20 / scale], abs=0.01)
    expect(title).to_be_focused()
    page.keyboard.press("ArrowRight")
    expect(title).to_have_attribute("style", re.compile(f"left: {left + 1:g}px"))
    assert source.read_text(encoding="utf-8") == SOURCE


def test_fit_and_one_hundred_percent_apply_same_saved_slide_delta(editor):
    browser, url, source = editor
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    page.goto(url)
    title = page.frame_locator("#preview-frame").locator("#title")
    previous = (120.0, 80.0)
    saved = SOURCE

    for zoom, expected_scale in (("fit", None), ("1", 1.0)):
        page.locator("#canvas-zoom").select_option(zoom)
        expect(title).to_be_visible()
        body = page.frame_locator("#preview-frame").locator("body")
        if zoom == "1":
            expect(body).to_have_css("transform", "matrix(1, 0, 0, 1, 0, 0)")
        scale = body.evaluate(
            "e => new DOMMatrix(getComputedStyle(e).transform).a"
        )
        if expected_scale is None:
            assert 0 < scale < 1
        else:
            assert scale == pytest.approx(expected_scale)

        drag_title(page, 40 * scale, 20 * scale)
        expect(page.locator("#state")).to_have_text("DIRTY")
        expect(page.locator("#source-diff")).to_contain_text("left")
        expect(page.locator("#source-diff")).to_contain_text("top")
        current = tuple(title.evaluate(
            "e => [parseFloat(e.style.left), parseFloat(e.style.top)]"
        ))
        assert current == pytest.approx((previous[0] + 40, previous[1] + 20), abs=0.02)

        draft = page.locator("#editor").input_value()
        patched_tag = re.escape(TITLE[:-1]) + r' style="left: ([\d.]+)px; top: ([\d.]+)px">'
        matches = list(re.finditer(patched_tag, draft))
        assert len(matches) == 1
        assert (float(matches[0].group(1)), float(matches[0].group(2))) == pytest.approx(current, abs=0.001)
        restored = re.sub(patched_tag, TITLE, draft)
        assert restored == SOURCE
        assert source.read_text(encoding="utf-8") == saved

        page.locator("#save").click()
        expect(page.locator("#state")).to_have_text("SAVED")
        assert source.read_text(encoding="utf-8") == draft
        previous = current
        saved = draft


def native_positions(path):
    ns = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main",
          "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    with ZipFile(path) as archive:
        slide = ET.fromstring(archive.read("ppt/slides/slide1.xml"))
    positions = {}
    for shape in slide.findall(".//p:sp", ns):
        text = "".join(t.text or "" for t in shape.findall(".//a:t", ns))
        offset = shape.find("p:spPr/a:xfrm/a:off", ns)
        positions[text] = tuple(int(offset.get(axis)) / 12700 for axis in ("x", "y"))
    return positions


@pytest.mark.skipif(shutil.which("officecli") is None, reason="requires real OfficeCLI")
def test_dragged_title_round_trips_through_pptx(editor):
    browser, url, source = editor
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    page.goto(url)
    before = native_positions(build_from_saved_source(page))
    page.locator("#canvas-zoom").select_option("0.5")
    drag_title(page, 40, 20)
    expected = SOURCE.replace(TITLE, TITLE[:-1] + ' style="left: 200px; top: 120px">')
    expect(page.locator("#editor")).to_have_value(expected)
    assert source.read_text(encoding="utf-8") == SOURCE
    page.locator("#save").click()
    expect(page.locator("#state")).to_have_text("SAVED")
    assert source.read_text(encoding="utf-8") == expected
    after = native_positions(build_from_saved_source(page))
    assert before == {"包装线运行周报": (60, 40), "本周产线运行情况": (60, 180)}
    assert after == {**before, "包装线运行周报": (100, 60)}


def test_native_kinds_and_read_only_objects(tmp_path):
    source = (FIXTURE.parent / "v06_02_inspector_corpus.html").read_text(encoding="utf-8")
    preview = build_preview(source, asset_root=tmp_path, resource_base_url="/", preview_origin="http://localhost")
    for kind in ("shape", "picture", "chart", "table-cell", "localized-fallback"):
        selection = next(s for s in preview.source_map.values() if s["kind"] == kind)
        movable = inspect_move(source, selection)
        if kind in {"shape", "picture"}:
            assert movable["editable"], movable
            patch = apply_move(source, selection, {"dx": 20, "dy": 0})
            assert patch["local_override"]
            assert patch["text"].replace(patch["after"], patch["before"], 1) == source
        else:
            assert not movable["editable"] and movable["reason"]


def test_external_change_during_drag_cancels_pointerup(editor):
    browser, url, source = editor
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    page.goto(url)
    title = page.frame_locator("#preview-frame").locator("#title")
    title.click()
    expect(page.locator("#selection-status")).to_contain_text("可移动")
    rect = title.bounding_box()
    page.mouse.move(rect["x"] + 10, rect["y"] + 10)
    page.mouse.down()
    page.mouse.move(rect["x"] + 50, rect["y"] + 30)
    source.write_text(SOURCE + "<!-- external -->", encoding="utf-8")
    page.mouse.up()
    expect(page.locator("#state")).to_have_text("CONFLICT")
    expect(page.locator("#message")).to_contain_text("source changed")
    expect(title).to_have_css("left", "120px")
    assert title.bounding_box() == pytest.approx(rect, abs=.1)
    assert page.locator("#editor").input_value() == SOURCE
    assert source.read_text(encoding="utf-8").endswith("<!-- external -->")


def test_drag_auto_layout_text_keeps_siblings_and_saves_only_on_request(editor):
    browser, url, source = editor
    original_disk = source.read_bytes()
    demo = (Path(__file__).parents[1] / "examples/demo.html").read_text(encoding="utf-8")
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    try:
        page.goto(url)
        expect(page.locator("#preview-status")).to_have_attribute("data-status", "CURRENT")
        page.locator("#editor").fill(demo)
        expect(page.locator("#slide-count")).to_have_text("5")
        page.locator("#slide-picker").select_option("2")
        frame = page.frame_locator("#preview-frame")
        text = frame.locator(".slide-content .column p").first
        neighbor = frame.locator(".slide-content .column p").nth(1)
        heading = frame.locator(".slide-content .column h3").first
        expect(text).to_be_visible()
        before, other, above = (node.bounding_box() for node in (text, neighbor, heading))
        x, y = round(before["x"] + 8), round(before["y"] + 6)
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + 36, y + 18, steps=6)
        page.mouse.up()
        expect(page.locator("#source-diff")).to_contain_text("left:")
        expect(text).to_have_css("position", "relative")
        after = text.bounding_box()
        assert after == pytest.approx({**before, "x": before["x"] + 36, "y": before["y"] + 18}, abs=0.7)
        assert neighbor.bounding_box() == pytest.approx(other, abs=0.1)
        assert heading.bounding_box() == pytest.approx(above, abs=0.1)
        edited = page.locator("#editor").input_value()
        assert source.read_bytes() == original_disk
        page.locator("#undo").click()
        expect(page.locator("#editor")).to_have_value(demo)
        page.locator("#redo").click()
        expect(page.locator("#editor")).to_have_value(edited)
        page.locator("#save").click()
        expect(page.locator("#state")).to_have_text("SAVED")
        assert source.read_text(encoding="utf-8") == edited
    finally:
        page.close()


def test_rich_grid_text_drags_by_text_or_border_and_can_cancel(editor):
    browser, url, source = editor
    html = """<!doctype html><html><head><style>
    .slide { display:grid; grid-template-columns:1fr 1fr; align-items:center; width:1920px; height:1080px; }
    p { position:relative; left:6px; top:10px; margin:40px; font:44px sans-serif; }
    </style></head><body><section class="slide">
    <div><p>Grid <strong>formatted</strong> title</p></div><p>Other column</p>
    </section></body></html>"""
    page = browser.new_page(viewport={"width": 1680, "height": 1000})
    try:
        page.goto(url)
        expect(page.locator("#preview-status")).to_have_attribute("data-status", "CURRENT")
        code = page.locator("#editor")
        code.fill(html)
        frame = page.frame_locator("#preview-frame")
        box = frame.locator("div > p")
        word = box.locator("strong")
        expect(word).to_be_visible()
        page.locator("#save").click()
        expect(page.locator("#state")).to_have_text("SAVED")
        page.locator("#canvas-zoom").select_option("0.5")
        page.locator("#dock-toggle").click()
        word.dblclick()
        expect(box).to_have_attribute("contenteditable", "true")
        expect(page.locator("#footer-selection")).to_contain_text("点「完成」后可拖动")
        page.locator('[data-format="apply"]').click()
        expect(box).not_to_have_attribute("contenteditable", "true")
        before = box.bounding_box()
        neighbor = frame.locator("section > p")
        other = neighbor.bounding_box()
        run = word.bounding_box()
        x, y = round(run["x"] + run["width"]/2), round(run["y"] + run["height"]/2)
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + 24, y - 12, steps=4)
        assert box.bounding_box() == pytest.approx({**before, "x": before["x"] + 24, "y": before["y"] - 12}, abs=0.6)
        assert neighbor.bounding_box() == pytest.approx(other, abs=0.1)
        assert code.input_value() == html
        page.keyboard.press("Escape")
        page.mouse.up()
        assert box.bounding_box() == pytest.approx(before, abs=0.15)
        assert code.input_value() == html

        # Grab the outside of the selection outline, where there is no text to hit.
        x, y = round(before["x"]) - 2, round(before["y"] + before["height"]/2)
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + 24, y - 12, steps=4)
        page.mouse.up()
        expected = html.replace("<p>Grid", '<p style="left: 54px; top: -14px">Grid')
        expect(code).to_have_value(expected)
        expect(page.locator("#dock-toggle")).to_have_attribute("aria-expanded", "false")
        expect(box).to_be_focused()
        page.keyboard.press("ArrowLeft")
        expect(code).to_have_value(expected.replace("left: 54px", "left: 53px"))
        assert source.read_text(encoding="utf-8") == html
    finally:
        page.close()


def test_drop_keeps_text_canvas_thumbnails_and_inspector_visible(editor):
    browser, url, source = editor
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(url)
    demo = (Path(__file__).parents[1] / "examples/demo.html").read_text(encoding="utf-8")
    expect(page.locator("#preview-status")).to_have_attribute("data-status", "CURRENT")
    page.locator("#editor").fill(demo)
    frame = page.frame_locator("#preview-frame")
    title = frame.locator(".slide-title h1")
    thumbs = page.locator("#slide-rail iframe")
    expect(thumbs).to_have_count(5)
    title.click()
    expect(page.locator("#selection-status")).to_contain_text("可移动")
    page.locator("#inspector-appearance > summary").click()
    expect(page.locator("#inspector-appearance")).not_to_have_attribute("open", "")
    for iframe in [page.locator("#preview-frame"), *thumbs.all()]:
        iframe.content_frame.locator("body").evaluate("() => { window.originalDocument = document }")
    page.evaluate("""() => {
      const chip = document.querySelector('#selected-chip');
      window.emptySelections = 0;
      new MutationObserver(() => { if (chip.textContent === '未选择') window.emptySelections++; })
        .observe(chip, {childList:true, subtree:true});
    }""")
    # Hold the real draft request so both sides of the acknowledgement are observable.
    pending = []
    page.route("**/api/inspector/apply", lambda route: pending.append(route))
    rect = title.bounding_box()
    x, y = round(rect["x"] + rect["width"] / 2), round(rect["y"] + rect["height"] / 2)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x - 48, y - 30, steps=5)
    dropped = title.bounding_box()
    assert (dropped["x"], dropped["y"]) == pytest.approx((rect["x"] - 48, rect["y"] - 30), abs=.55)
    with page.expect_request("**/api/inspector/apply"):
        page.mouse.up()
    title.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
    during = title.bounding_box()
    pending.pop().continue_()
    assert during == pytest.approx(dropped, abs=.1)
    expect(title).to_have_attribute("style", re.compile("left:"))
    previous_left = title.evaluate("e => e.style.left")
    cover_thumbnail = thumbs.first.content_frame.locator(".slide-title h1")
    expect(cover_thumbnail).to_have_css("left", previous_left)
    assert title.bounding_box() == pytest.approx(dropped, abs=.1)
    for iframe in [page.locator("#preview-frame"), *thumbs.all()]:
        assert iframe.content_frame.locator("body").evaluate("() => window.originalDocument === document")
    assert page.evaluate("window.emptySelections") == 0
    expect(page.locator("#inspector-appearance")).not_to_have_attribute("open", "")

    # A reply that arrives after switching pages must update the old slide without taking focus.
    with page.expect_request("**/api/inspector/apply"):
        page.mouse.move(x - 48, y - 30)
        page.mouse.down()
        page.mouse.move(x - 28, y - 20, steps=3)
        page.mouse.up()
    page.locator("#slide-picker").select_option("2")
    other = frame.locator(".slide-content h2")
    other.click()
    expect(page.locator("#selection-status")).to_contain_text("第 2 页")
    pending.pop().continue_()
    expect(cover_thumbnail).not_to_have_css("left", previous_left)
    expect(title).not_to_have_css("left", previous_left)
    expect(page.locator("#slide-picker")).to_have_value("2")
    expect(other).to_be_focused()
    assert source.read_bytes() == FIXTURE.read_bytes()
    page.close()


def test_measured_text_move_verifies_offsets_without_fixed_size(tmp_path):
    text = """<section class="slide"><div><p id="title"
        style="position:absolute; left:13px; top:7px; max-width:65%">Box</p></div></section>"""
    styles = {"display":"block", "position":"absolute", "left":"13px", "top":"7px", "transform":"none"}
    selected = title_selection(text, tmp_path)
    result = inspect_move(text, selected, {"styles": styles})
    assert result["editable"] and not result["resize"]
    moved = apply_move(text, selected, {"dx": -3, "dy": 0}, {"styles": styles})
    assert moved["text"] == text.replace("left:13px", "left:10px")
    for candidate, rendered in [
        (text, {**styles, "left":"20px"}),
        (text.replace("<div>", '<div style="transform:scale(2)">'), styles),
        (text.replace("left:13px", "left:13px !important"), styles),
        (text.replace("left:13px", "left:10%"), styles),
    ]:
        selected = title_selection(candidate, tmp_path)
        assert not inspect_move(candidate, selected, {"styles": rendered})["editable"]
        with pytest.raises(ValueError):
            apply_move(candidate, selected, {"dx": 4, "dy": 4}, {"styles": rendered})
