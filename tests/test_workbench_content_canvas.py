"""Author one content revision with the installed Workbench and inspect its native PPTX."""
import base64
import hashlib
from html import escape
from io import BytesIO
import json
import posixpath
import re
import shutil
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from PIL import Image, ImageDraw, ImageOps
from playwright.sync_api import expect
import pytest

from workbench_browser import build_from_saved_source


pytestmark = pytest.mark.parametrize("editor", ["v06_03_history.html"], indirect=True)
NEW_TITLE = '交付复核 <A&B> · "二线"'
PICTURE_INPUT = "Replacement image file, up to 10 MiB"


def open_canvas(editor):
    browser, url, source = editor
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.goto(url)
    frame = page.frame_locator("#preview-frame")
    expect(frame.locator(".title")).to_be_visible()
    return page, frame, source


def type_on_slide(frame, text):
    frame.locator(".title").dblclick()
    field = frame.get_by_role("textbox", name="编辑幻灯片文本")
    expect(field).to_be_focused()
    field.fill(text)
    return field


def apply_action(page, action, endpoint="/api/inspector/apply"):
    with page.expect_response(lambda r: r.url.endswith(endpoint)) as response:
        action()
    data = response.value.json()
    assert data["ok"], data.get("error")
    expect(page.locator("#source-diff")).to_have_text(data["source_patch"]["diff"])
    return data["document"]


def save(page, source):
    page.locator("#save").click()
    expect(page.locator("#state")).to_have_text("SAVED")
    return source.read_text(encoding="utf-8")


def new_picture(source):
    # Mark the original package artwork as inspected, preserving its aspect ratio.
    old = re.search(r'src="data:image/png;base64,([^"]+)"', source).group(1)
    with Image.open(BytesIO(base64.b64decode(old))) as original:
        im = original.convert("RGB")
    draw = ImageDraw.Draw(im)
    draw.ellipse((83, 44, 117, 78), fill="#16785d", outline="white", width=2)
    draw.line([(90, 61), (97, 68), (110, 53)], fill="white", width=3)
    buf = BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def read_artifact(pptx):
    """Resolve the picture relationship in the emitted slide, independently of the Draft."""
    readback = json.loads((pptx.with_suffix(".evidence") / "readback.json").read_text(encoding="utf-8"))["objects"]
    with ZipFile(pptx) as archive:
        slide = ET.fromstring(archive.read("ppt/slides/slide1.xml"))
        blip = slide.find(".//{*}pic/{*}blipFill/{*}blip")
        embed = blip.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
        rels = ET.fromstring(archive.read("ppt/slides/_rels/slide1.xml.rels"))
        target = next(r.get("Target") for r in rels if r.get("Id") == embed)
        media = posixpath.normpath(posixpath.join("ppt/slides", target)).lstrip("/")
        return readback, archive.read(media)


@pytest.mark.skipif(shutil.which("officecli") is None, reason="requires real OfficeCLI")
def test_saved_edits_and_history_round_trip_in_pptx(editor):
    page, frame, source = open_canvas(editor)
    original = source.read_text(encoding="utf-8")
    field = type_on_slide(frame, NEW_TITLE)
    first = apply_action(page, lambda: field.press("Enter"))
    assert first["text"] == original.replace(">包装线交付复核</h1>", ">" + escape(NEW_TITLE) + "</h1>")
    expect(frame.locator(".title")).to_have_text(NEW_TITLE)
    frame.locator(".package").click()
    replacement = source.parent / "checked-package.png"
    replacement.write_bytes(new_picture(original))
    with page.expect_file_chooser() as picker:
        page.locator("#replace-picture").click()
    picker.value.set_files(str(replacement))
    second = apply_action(page, page.locator("#inspector-apply").click)
    assert second["draft_revision"] == first["draft_revision"] + 1
    expected_src = "data:image/png;base64," + base64.b64encode(replacement.read_bytes()).decode()
    expect(frame.locator(".package")).to_have_attribute("src", expected_src)
    assert source.read_text(encoding="utf-8") == original

    frame.locator(".status").click()
    copied = apply_action(page, page.locator("#duplicate-object").click)
    assert copied["draft_revision"] == second["draft_revision"] + 1
    expect(frame.locator(".status")).to_have_count(2)
    assert save(page, source) == copied["text"]
    copy_pptx = build_from_saved_source(page)
    copy_objects, copy_media = read_artifact(copy_pptx)
    copy_shapes = [o for o in copy_objects if o["kind"] == "shape"]
    assert [(o["text"], o["bounds_pt"]) for o in copy_shapes] == [
        ("抽检完成", [70, 275, 150, 48]), ("抽检完成", [82, 287, 150, 48]),
    ]
    # object-fit: contain embeds a fitted PNG in the 440-by-294 author box.
    with Image.open(replacement) as supplied, Image.open(BytesIO(copy_media)) as embedded:
        assert embedded.size == (440, 294)
        fitted = ImageOps.contain(supplied.convert("RGBA"), embedded.size, Image.Resampling.LANCZOS)
        expected = Image.new("RGBA", embedded.size)
        expected.paste(fitted, ((expected.width - fitted.width) // 2, (expected.height - fitted.height) // 2))
        assert embedded.convert("RGBA").tobytes() == expected.tobytes()

    undone = apply_action(page, page.locator("#undo").click, "/api/history/undo")
    assert undone["draft_revision"] == copied["draft_revision"] + 1
    assert undone["text"] == second["text"]
    expect(page.locator("#state")).to_have_text("DIRTY")
    expect(frame.locator(".status")).to_have_count(1)
    assert source.read_text(encoding="utf-8") == copied["text"]
    assert save(page, source) == undone["text"]

    redone = apply_action(page, page.locator("#redo").click, "/api/history/redo")
    assert redone["draft_revision"] == undone["draft_revision"] + 1
    assert redone["text"] == copied["text"]
    expect(frame.locator(".status")).to_have_count(2)
    assert source.read_text(encoding="utf-8") == undone["text"]
    frame.locator(".status").last.click()
    deleted = apply_action(page, page.locator("#delete-object").click)
    assert deleted["draft_revision"] == redone["draft_revision"] + 1
    expect(frame.locator(".status")).to_have_count(1)
    # Deleting a whole element may leave a whitespace-only line.
    assert [ln for ln in deleted["text"].splitlines() if ln.strip()] == [
        ln for ln in second["text"].splitlines() if ln.strip()
    ]
    assert "data-workbench-" not in deleted["text"]
    if page.locator("#state").inner_text() == "DIRTY":
        assert save(page, source) == deleted["text"]
    assert source.read_text(encoding="utf-8") == deleted["text"]
    final_pptx = build_from_saved_source(page)
    final_objects, media = read_artifact(final_pptx)
    assert sorted(o["kind"] for o in final_objects) == ["picture", "shape", "textbox", "textbox"]
    assert [o["text"] for o in final_objects if o["kind"] == "textbox"] == [NEW_TITLE, "本周已完成包装箱抽检。"]
    assert [o for o in final_objects if o["kind"] == "shape"][0]["bounds_pt"] == copy_shapes[0]["bounds_pt"]
    assert next(o for o in final_objects if o["kind"] == "picture")["metadata"]["picture"]["content_fingerprint"] == hashlib.sha256(media).hexdigest()
    assert media == copy_media


def test_cancel_invalid_picture_and_redo_branch(editor):
    page, frame, source = open_canvas(editor)
    original = source.read_text(encoding="utf-8")
    field = type_on_slide(frame, "取消本次编辑")
    field.dispatch_event("keydown", {"key": "Enter", "isComposing": True})
    expect(field).to_be_focused()
    field.press("Escape")
    expect(field).to_be_hidden()
    expect(page.locator("#undo")).to_be_disabled()
    expect(page.locator("#editor")).to_have_value(original)
    field = type_on_slide(frame, "离开时保留")
    page.locator("#editor").focus()
    expect(field).to_be_hidden()
    expect(frame.locator(".title")).to_have_text("离开时保留")
    apply_action(page, page.locator("#undo").click, "/api/history/undo")
    expect(page.locator("#editor")).to_have_value(original)
    frame.locator(".package").click()
    rejected = {"name": "invalid.png", "mimeType": "image/png", "buffer": b"not an image"}
    page.get_by_label(PICTURE_INPUT).set_input_files(rejected)
    with page.expect_response(lambda r: r.url.endswith("/api/inspector/apply")) as reply:
        page.locator("#inspector-apply").click()
    assert not reply.value.json()["ok"]
    expect(page.locator("#undo")).to_be_disabled()
    expect(page.locator("#editor")).to_have_value(original)

    cancel = page.locator("#inspector-cancel")
    if cancel.is_visible():
        cancel.click()
    field = type_on_slide(frame, "第一行")
    field.press("End")
    field.press("Shift+Enter")
    page.keyboard.insert_text("第二行")
    multiline = apply_action(page, lambda: field.press("Enter"))
    assert multiline["text"] == original.replace(">包装线交付复核</h1>", ">第一行\n第二行</h1>")
    apply_action(page, lambda: frame.locator(".title").press("Control+z"), "/api/history/undo")
    expect(page.locator("#redo")).to_be_enabled()
    field = type_on_slide(frame, "第二种标题")
    apply_action(page, lambda: field.press("Enter"))
    expect(page.locator("#redo")).to_be_disabled()
    expect(frame.locator(".title")).to_have_text("第二种标题")
    assert source.read_text(encoding="utf-8") == original


def test_mixed_parent_and_external_undo_conflict(editor):
    page, frame, source = open_canvas(editor)
    original = source.read_text(encoding="utf-8")
    candidate = original.replace("包装箱抽检。", "包装箱<span>抽检</span>。")
    page.locator("#editor").fill(candidate)
    note = frame.locator(".note")
    expect(note.locator("span")).to_be_visible()
    note.dblclick(position={"x": 4, "y": 8})
    expect(page.locator("#inspector-selection")).to_have_text("文本框")
    expect(page.locator('[aria-label="text value"]')).to_be_disabled()
    field = frame.get_by_role("textbox", name="编辑幻灯片文本")
    expect(field).to_be_focused()
    field.press("Escape")
    note.locator("span").dblclick()
    expect(field).to_be_focused()
    expect(field).to_have_class("note")
    field.locator("span").evaluate("""node => {
        const range = document.createRange();
        range.selectNodeContents(node);
        getSelection().removeAllRanges();
        getSelection().addRange(range);
    }""")
    page.keyboard.insert_text("复核")
    updated = apply_action(page, lambda: field.press("Enter"))
    assert updated["text"] == candidate.replace("<span>抽检</span>", "<span>复核</span>")
    external = original + "<!-- outside edit -->"
    source.write_text(external, encoding="utf-8")
    with page.expect_response(lambda r: r.url.endswith("/api/history/undo")) as result:
        page.locator("#undo").click()
    assert result.value.json()["error"]["code"] == "CONFLICT"
    expect(page.locator("#state")).to_have_text("CONFLICT")
    expect(page.locator("#editor")).to_have_value(updated["text"])
    assert source.read_text(encoding="utf-8") == external


def test_late_picture_read_after_reselection_preserves_the_draft(editor):
    page, frame, source = open_canvas(editor)
    original = source.read_text(encoding="utf-8")
    frame.locator(".package").click()
    pic_input = page.get_by_label(PICTURE_INPUT)
    expect(pic_input).to_be_enabled()
    # Delay the local file read until the author has left and reselected the picture.
    page.evaluate("""() => {
      const read = FileReader.prototype.readAsDataURL;
      FileReader.prototype.readAsDataURL = function(file) {
        window.finishImport = () => new Promise(resolve => {
          this.addEventListener("loadend", resolve, {once: true});
          read.call(this, file);
        });
      };
    }""")
    pic_input.set_input_files({"name": "checked.png", "mimeType": "image/png", "buffer": new_picture(original)})
    frame.locator(".title").click()
    expect(page.locator("#inspector-selection")).to_have_text("文本框")
    frame.locator(".package").click()
    expect(pic_input).to_be_enabled()
    submitted = []
    page.on("request", lambda r: submitted.append(r) if r.url.endswith("/api/inspector/apply") else None)
    page.evaluate("() => window.finishImport()")
    expect(page.locator("#undo")).to_be_disabled()
    assert not submitted
    assert page.locator("#editor").input_value() == original
    assert source.read_text(encoding="utf-8") == original
