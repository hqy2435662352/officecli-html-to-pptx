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
    assert page.locator("#editor").input_value() == SOURCE
    assert source.read_text(encoding="utf-8").endswith("<!-- external -->")
