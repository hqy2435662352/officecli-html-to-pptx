"""Exercise resize and rotate through the public workbench and its saved Artifact Pair."""
import json
import math
import re
import shutil
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from playwright.sync_api import expect
import pytest

from workbench_browser import build_from_saved_source


pytestmark = pytest.mark.parametrize("editor", ["v06_03_geometry.html"], indirect=True)
HANDLE = "[data-workbench-handle]"
ANGLES = {"title": 30, "badge": 15, "package": -25}


def handle(frame, direction):
    return frame.locator(f"[data-workbench-handle='{direction}']")


def center(locator):
    box = locator.bounding_box()
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def select_object(frame, object_id):
    obj = frame.locator("#" + object_id)
    obj.click()
    expect(handle(frame, "se")).to_be_visible()
    return obj


def start_drag(page, handle_locator):
    handle_locator.scroll_into_view_if_needed()
    x, y = center(handle_locator)
    page.mouse.move(x, y)
    page.mouse.down()
    return x, y


def release_patch(page):
    with page.expect_response(lambda r: r.url.endswith("/api/inspector/apply")) as response:
        page.mouse.up()
    body = response.value.json()
    assert response.value.ok, body
    patch = body["source_patch"]
    expect(page.locator("#source-diff")).to_have_text(patch["diff"])
    return patch


def resize(page, frame, dx, dy):
    x, y = start_drag(page, handle(frame, "se"))
    page.mouse.move(x + dx, y + dy, steps=4)
    return release_patch(page)


def rotate(page, frame, obj, degrees):
    knob = handle(frame, "rotate")
    expect(knob).to_be_visible()
    knob.scroll_into_view_if_needed()
    cx, cy = center(obj)
    x, y = start_drag(page, knob)
    rad = math.radians(degrees)
    dx, dy = x - cx, y - cy
    page.mouse.move(cx + dx * math.cos(rad) - dy * math.sin(rad),
                    cy + dx * math.sin(rad) + dy * math.cos(rad), steps=8)
    return release_patch(page)


def angle_distance(first, second):
    return abs((first - second + 180) % 360 - 180)


@pytest.mark.parametrize("viewport,density,zoom", [((1280, 720), 1, "fit"), ((1920, 1080), 1.25, "1")])
def test_canvas_handles_zoom_and_cancel(editor, viewport, density, zoom):
    browser, url, source = editor
    original = source.read_bytes()
    page = browser.new_page(viewport=dict(zip(("width", "height"), viewport)), device_scale_factor=density)
    page.goto(url)
    page.locator("#canvas-zoom").select_option(zoom)
    frame = page.frame_locator("#preview-frame")
    expect(frame.locator("#title")).to_be_visible()
    expect(frame.locator(HANDLE + ":visible")).to_have_count(0)
    obj = select_object(frame, "title")
    visible = frame.locator(HANDLE + ":visible")
    expect(visible).to_have_count(9)
    assert all(visible.nth(i).get_attribute("aria-label") for i in range(9))
    for direction, cancel in (("nw", "Escape"), ("rotate", "blur")):
        x, y = start_drag(page, handle(frame, direction))
        page.mouse.move(x + 12, y + 8)
        if cancel == "Escape":
            page.keyboard.press("Escape")
        else:
            page.locator("#go-source").focus()
        page.mouse.up()
        expect(page.locator("#state")).to_have_text("CLEAN")
        assert page.locator("#editor").input_value() == original.decode()
        select_object(frame, "title")

    scale = frame.locator("body").evaluate("e => new DOMMatrix(getComputedStyle(e).transform).a")
    patch = resize(page, frame, 20, 10)
    assert patch["local_override"]
    expect(obj).to_have_attribute("style", re.compile("width:"))
    width, height = obj.evaluate("e => [parseFloat(e.style.width), parseFloat(e.style.height)]")
    assert (width, height) == pytest.approx((520 + 20 / scale, 110 + 10 / scale), abs=.01)
    rotate(page, frame, obj, 30)
    expect(obj).to_have_attribute("style", re.compile("rotate"))
    angle = obj.evaluate("e => parseFloat(e.style.transform.slice(7))")
    assert angle_distance(angle, 30) < 2
    assert source.read_bytes() == original


def native_geometry(pptx):
    ns = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main",
          "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    with ZipFile(pptx) as archive:
        slide = ET.fromstring(archive.read("ppt/slides/slide1.xml"))
    result = {}
    for obj in slide.find("p:cSld/p:spTree", ns):
        transform = obj.find("p:spPr/a:xfrm", ns)
        if transform is None:
            continue
        text = "".join(t.text or "" for t in obj.findall(".//a:t", ns))
        key = "picture" if obj.tag == f"{{{ns['p']}}}pic" else text
        offset, extent = transform.find("a:off", ns), transform.find("a:ext", ns)
        result[key] = (tuple(int(value) / 12700 for value in
                              (offset.get("x"), offset.get("y"), extent.get("cx"), extent.get("cy"))),
                       int(transform.get("rot", 0)) / 60000)
    return result


@pytest.mark.skipif(shutil.which("officecli") is None, reason="requires real OfficeCLI")
def test_three_native_objects_keep_canvas_edits_in_pptx(editor):
    browser, url, source = editor
    original = source.read_bytes()
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    page.goto(url)
    page.locator("#canvas-zoom").select_option("0.5")
    frame = page.frame_locator("#preview-frame")
    before = native_geometry(build_from_saved_source(page))
    names = {"title": "包装线交付验收", "badge": "验收通过", "package": "picture"}
    first_revision = None
    for index, (object_id, degrees) in enumerate(ANGLES.items()):
        obj = select_object(frame, object_id)
        changed = resize(page, frame, 20, 10)
        if first_revision is None:
            first_revision = changed["draft_revision"]
        assert changed["draft_revision"] == first_revision + 2 * index
        expect(obj).to_have_attribute("style", re.compile("width:"))
        turned = rotate(page, frame, obj, degrees)
        assert turned["draft_revision"] == changed["draft_revision"] + 1
        expect(obj).to_have_attribute("style", re.compile("rotate"))
    expect(page.locator("#build")).to_be_disabled()
    assert source.read_bytes() == original
    page.locator("#save").click()
    expect(page.locator("#state")).to_have_text("SAVED")
    saved = source.read_text(encoding="utf-8")
    assert "data-workbench" not in saved
    assert saved.split("</style>")[0] == original.decode().split("</style>")[0]
    pptx = build_from_saved_source(page)
    after = native_geometry(pptx)
    objects = json.loads((pptx.with_suffix(".evidence") / "readback.json").read_text(encoding="utf-8"))["objects"]
    assert {obj["kind"] for obj in objects} == {"textbox", "shape", "picture"}
    assert set(after) == set(before) == {*names.values(), "本周完成包装箱交付检查。"}
    for object_id, name in names.items():
        (x, y, width, height), start_angle = before[name]
        assert start_angle == 0
        bounds, angle = after[name]
        assert bounds == pytest.approx((x, y, width + 20, height + 10), abs=.02)
        assert angle_distance(angle, ANGLES[object_id]) < 2
        record = next(o for o in objects if (o["kind"] == "picture" if name == "picture" else o.get("text") == name))
        assert record["bounds_pt"] == pytest.approx(bounds, abs=.02)
        assert angle_distance(float(record["properties"]["rotation"]), angle) < .02
    assert before["本周完成包装箱交付检查。"] == after["本周完成包装箱交付检查。"]


def test_resize_rotated_object_keeps_opposite_corner_fixed(editor):
    browser, url, source = editor
    original = source.read_bytes()
    page = browser.new_page(viewport={"width": 1920, "height": 1080})
    page.goto(url)
    page.locator("#canvas-zoom").select_option("0.5")
    frame = page.frame_locator("#preview-frame")
    authored = source.read_text(encoding="utf-8")
    expect(page.locator("#editor")).to_have_value(authored)
    page.locator("#editor").fill(authored.replace("#badge {", "#badge { box-sizing: content-box; padding: 4px 8px;"))
    expect(frame.locator("#badge")).to_have_css("padding-left", "8px")
    obj = select_object(frame, "badge")
    rotate(page, frame, obj, 30)
    expect(obj).to_have_attribute("style", re.compile("rotate"))
    nw, ne, se = (handle(frame, name) for name in ("nw", "ne", "se"))
    expect(nw).to_be_visible()
    start, right = center(nw), center(ne)
    assert 28 < math.degrees(math.atan2(right[1] - start[1], right[0] - start[0])) < 32
    opposite = center(se)
    old_draft = page.locator("#editor").input_value()
    x, y = start_drag(page, nw)
    page.mouse.move(x - 24, y - 18, steps=4)
    assert center(se) == pytest.approx(opposite, abs=1)
    assert page.locator("#editor").input_value() == old_draft
    release_patch(page)
    expect(nw).to_be_visible()
    assert center(se) == pytest.approx(opposite, abs=1)
    assert center(nw) == pytest.approx((x - 24, y - 18), abs=1)
    knob = handle(frame, "rotate")
    initial_angle = obj.evaluate("e => parseFloat(e.style.transform.slice(7))")
    knob.focus()
    for step in (1, 2):
        expected_angle = f"{initial_angle + step:.3f}".rstrip("0").rstrip(".")
        with page.expect_response(lambda r: r.url.endswith("/api/inspector/apply")) as response:
            page.keyboard.press("ArrowRight")
        assert response.value.ok
        expect(obj).to_have_attribute("style", re.compile(re.escape(f"rotate({expected_angle}deg)")))
        expect(knob).to_be_focused()
    assert source.read_bytes() == original


def test_matrix_transform_explains_missing_handles(editor):
    browser, url, source = editor
    original = source.read_text(encoding="utf-8")
    page = browser.new_page()
    page.goto(url)
    frame = page.frame_locator("#preview-frame")
    select_object(frame, "title")
    candidate = original.replace("#title { left:", "#title { transform: matrix(1,0,0,1,0,0); left:")
    with page.expect_response(lambda r: r.url.endswith("/api/preview")):
        page.locator("#editor").fill(candidate)
    expect(frame.locator("#title")).to_have_css("transform", "matrix(1, 0, 0, 1, 0, 0)")
    frame.locator("#title").click()
    expect(frame.locator(HANDLE + ":visible")).to_have_count(0)
    advanced = page.locator("#inspector-advanced")
    if not advanced.evaluate("element => element.open"):
        advanced.locator("summary").click()
    geometry_reason = advanced.locator('[data-source-label="几何编辑限制"]')
    expect(geometry_reason).to_be_visible()
    expect(geometry_reason).to_contain_text("只读原因：")
    assert page.locator("#editor").input_value() == candidate
    assert source.read_text(encoding="utf-8") == original


def test_selection_handle_stays_aligned_after_narrow_viewport_resize(editor):
    browser, url, _source = editor
    page = browser.new_page(
        viewport={"width": 1680, "height": 960}, device_scale_factor=1.25, color_scheme="dark"
    )
    page.goto(url)
    frame = page.frame_locator("#preview-frame")
    shape = select_object(frame, "badge")
    expect(shape).to_have_attribute("data-pptx-shape-geometry", "rect")
    se = handle(frame, "se")
    expect(se).to_be_visible()

    preview_frame = page.locator("#preview-frame").element_handle().content_frame()

    def assert_se_alignment() -> None:
        preview_frame.wait_for_function("""() => {
          const shape = document.querySelector('#badge');
          const handle = document.querySelector('[data-workbench-handle="se"]');
          if (!shape || !handle || getComputedStyle(shape).display === 'none') return false;
          const objectRect = shape.getBoundingClientRect();
          const handleRect = handle.getBoundingClientRect();
          return Math.hypot(
            objectRect.right - (handleRect.left + handleRect.width / 2),
            objectRect.bottom - (handleRect.top + handleRect.height / 2)
          ) < 2;
        }""", timeout=5000)
        gap = preview_frame.evaluate("""() => {
          const shape = document.querySelector('#badge').getBoundingClientRect();
          const handle = document.querySelector('[data-workbench-handle="se"]').getBoundingClientRect();
          return Math.hypot(shape.right - (handle.left + handle.width / 2),
                            shape.bottom - (handle.top + handle.height / 2));
        }""")
        assert gap < 2, gap

    page.locator("#canvas-zoom").select_option("1.25")
    assert_se_alignment()
    page.locator("#fit-canvas").click()
    page.set_viewport_size({"width": 880, "height": 800})
    assert_se_alignment()
    page.close()


def test_fixed_zoom_uses_authored_legacy_canvas_size(editor):
    browser, url, source = editor
    page = browser.new_page(viewport={"width": 1280, "height": 720})
    page.goto(url)
    original = source.read_text(encoding="utf-8")
    expect(page.locator("#editor")).to_have_value(original)
    legacy = original.replace("width: 1920px; height: 1080px", "width: 960px; height: 540px")
    page.locator("#editor").fill(legacy)
    frame = page.frame_locator("#preview-frame")
    expect(frame.locator(".slide")).to_have_css("width", "960px")
    for zoom, scale in (("0.5", "0.5"), ("1", "1")):
        page.locator("#canvas-zoom").select_option(zoom)
        expect(frame.locator("body")).to_have_css("transform", f"matrix({scale}, 0, 0, {scale}, 0, 0)")
    obj = select_object(frame, "title")
    # At 100% the handle is clipped by the outer workspace until the user scrolls it into view.
    page.locator("#canvas-viewport").evaluate("pane => pane.scrollTo(pane.scrollWidth, pane.scrollHeight)")
    resize(page, frame, 20, 10)
    expect(obj).to_have_css("width", "540px")
    expect(obj).to_have_css("height", "120px")
    assert source.read_text(encoding="utf-8") == original
