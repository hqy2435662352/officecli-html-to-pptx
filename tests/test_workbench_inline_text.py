"""The permissive HTML preview can paint text outside its authored CSS height."""
from io import BytesIO
from math import ceil, floor

from PIL import Image, ImageChops
from playwright.sync_api import expect
import pytest


def ink_in_first_character(frame_image, rect):
    left, top, right, bottom = rect
    crop = frame_image.crop((floor(left), floor(top), ceil(right), ceil(bottom)))
    # Teal ink, excluding the purple selection outline and white canvas.
    red, green, blue = crop.convert("RGB").split()
    teal = ImageChops.subtract(green, red).point(lambda v: 255 if v > 40 else 0)
    blue_green = ImageChops.subtract(blue, green).point(lambda v: 255 if v > 8 else 0)
    mask = ImageChops.darker(teal, blue_green)
    return mask.getbbox()


def line_starts(target):
    return target.evaluate("""node => {
      const range = document.createRange();
      const text = node.firstChild, starts = [];
      for (let i = 0; i < text.length; i++) {
        range.setStart(text, i); range.setEnd(text, i + 1);
        const {left, top, right, bottom} = range.getBoundingClientRect();
        if (!starts.length || Math.abs(top - starts.at(-1)[1]) > 1)
          starts.push([left, top, right, bottom]);
      }
      return starts;
    }""")


@pytest.mark.parametrize("editor", ["v06_03_public_corpus.html"], indirect=True)
def test_selected_object_uses_the_canvas_outline_for_mouse_and_keyboard_focus(editor):
    browser, url, source = editor
    page = browser.new_page()
    page.goto(url)
    original = source.read_text(encoding="utf-8")
    # A slide can supply its own decorative outline, independently of keyboard focus.
    styling = "@layer deck { .shared-sibling { outline: 3px dashed teal; } }"
    page.locator("#editor").fill(original.replace("</style>", styling + "</style>"))
    frame = page.frame_locator("#preview-frame")
    target = frame.locator(".simple-leaf")
    sibling = frame.locator(".shared-sibling")
    expect(sibling).to_have_css("outline-style", "dashed")
    target.click()
    expect(target).to_be_focused()
    expect(frame.locator("#workbench-selection-overlay polygon")).to_be_visible()
    expect(target).to_have_css("outline-style", "none", timeout=1500)

    target.press("Tab")
    expect(sibling).to_be_focused()
    expect(sibling).to_have_css("outline-style", "dashed")
    sibling.press("Shift+Tab")
    expect(target).to_be_focused()
    expect(target).to_have_css("outline-style", "none")
    expect(frame.locator("#workbench-selection-overlay polygon")).to_be_visible()


@pytest.mark.parametrize("editor", ["v06_03_public_corpus.html"], indirect=True)
def test_wrapped_text_stays_in_place_while_editing_and_backspacing(editor):
    browser, url, source = editor
    page = browser.new_page(viewport={"width": 1680, "height": 950})
    page.goto(url)
    original = source.read_text(encoding="utf-8")
    sample = original.replace("</style>", ".simple-leaf {width:600px;height:100px;font-size:47px;line-height:1.45}</style>")
    page.locator("#editor").fill(sample)
    preview = page.locator("#preview-frame")
    target = preview.content_frame.locator(".simple-leaf")
    expect(target).to_have_css("font-size", "47px")
    target.click()
    expect(page.locator('[aria-label="text value"]')).to_be_enabled()

    rects = line_starts(target)
    assert len(rects) == 2
    outline = preview.content_frame.locator("#workbench-selection-overlay polygon")
    assert outline.evaluate("p => p.getBoundingClientRect().bottom") >= rects[-1][3] - 1

    def first_characters(line_starts):
        with Image.open(BytesIO(preview.screenshot())) as image:
            return [ink_in_first_character(image, box) for box in line_starts]

    initial = first_characters(rects)
    assert all(initial)
    def assert_anchors(expected_rects, expected_ink):
        current = line_starts(target)
        assert len(current) == len(expected_rects)
        for actual, expected in zip(current, expected_rects):
            assert actual == pytest.approx(expected, abs=0.1)
        # Focus can change antialiasing at the glyph's edge by one device pixel.
        for actual, expected in zip(first_characters(expected_rects), expected_ink):
            assert actual == pytest.approx(expected, abs=1)

    target.dblclick()
    field = preview.content_frame.get_by_role("textbox", name="编辑幻灯片文本")
    expect(field).to_be_focused()
    if field.evaluate("() => CSS.supports('caret-animation', 'manual')"):
        phases = field.evaluate("""node => {
          const blink = node.getAnimations().find(a => a.animationName === 'workbench-caret-blink');
          blink.pause();
          blink.currentTime = 100;
          const on = getComputedStyle(node).caretColor;
          blink.currentTime = 550;
          const off = getComputedStyle(node).caretColor;
          return [blink.effect.getTiming().duration, on, off];
        }""")
        assert phases == [750, "rgb(21, 94, 117)", "rgba(0, 0, 0, 0)"]
        page.emulate_media(reduced_motion="reduce")
        expect(field).to_have_css("animation-name", "none")
        expect(field).to_have_css("caret-color", "rgb(21, 94, 117)")
    assert_anchors(rects, initial)
    field.press("Control+End")
    field.press("Backspace")
    assert_anchors(rects, initial)
    field.fill("简单")
    assert_anchors(rects[:1], initial[:1])
    field.fill("")
    page.keyboard.insert_text("简单")
    assert_anchors(rects[:1], initial[:1])
    field.press("Escape")
    expect(field).to_be_hidden()
    assert_anchors(rects, initial)
    assert page.locator("#editor").input_value() == sample
    assert source.read_text(encoding="utf-8") == original


def select_characters(field, substring):
    field.evaluate("""(element, text) => {
      const start = element.textContent.indexOf(text);
      if (start < 0) throw Error("Missing selection text: " + text);
      const end = start + text.length;
      const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
      const range = document.createRange();
      let offset = 0;
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const limit = offset + node.length;
        if (offset <= start && start < limit) range.setStart(node, start - offset);
        if (offset < end && end <= limit) { range.setEnd(node, end - offset); break; }
        offset = limit;
      }
      getSelection().removeAllRanges();
      getSelection().addRange(range);
    }""", substring)


@pytest.mark.parametrize("editor", ["v06_03_public_corpus.html"], indirect=True)
def test_format_parts_of_one_paragraph(editor):
    browser, url, source = editor
    page = browser.new_page(viewport={"width": 1680, "height": 950})
    page.goto(url)
    frame = page.frame_locator("#preview-frame")
    paragraph = frame.locator(".mixed-parent")
    original_text = paragraph.text_content()
    original = source.read_text(encoding="utf-8")
    paragraph.locator("span").dblclick()
    field = frame.get_by_role("textbox", name="编辑幻灯片文本")
    expect(field).to_be_focused()
    expect(field).to_have_class("mixed-parent")
    select_characters(field, "独立")
    page.keyboard.press("Control+b")
    expect(page.get_by_role("button", name="加粗")).to_have_attribute("aria-pressed", "true")
    page.get_by_role("button", name="斜体").click()
    expect(page.get_by_role("button", name="斜体")).to_have_attribute("aria-pressed", "true")
    assert field.evaluate("() => getSelection().toString()") == "独立"
    # Format across the original strong run and an adjacent unstyled text node.
    select_characters(field, "包含 粗体")
    page.keyboard.press("Control+i")
    with page.expect_response(lambda r: r.url.endswith("/api/inspector/apply")) as result:
        page.get_by_role("button", name="完成").click()
    response = result.value.json()
    assert response["ok"], response
    expect(paragraph).to_have_text(original_text)
    assert "data-workbench-" not in response["document"]["text"]
    chars = paragraph.evaluate("""p => {
        const walker = document.createTreeWalker(p, NodeFilter.SHOW_TEXT);
        const chars = [];
        for (let n = walker.nextNode(); n; n = walker.nextNode()) {
            const style = getComputedStyle(n.parentElement);
            chars.push(...Array.from(n.data, c => [c, Number(style.fontWeight) >= 600, style.fontStyle === "italic"]));
        }
        return chars;
    }""")
    for index, (char, bold, italic) in enumerate(chars):
        pos = lambda sub: range(original_text.index(sub), original_text.index(sub) + len(sub))
        assert bold == (index in pos("粗体片段") or index in pos("独立")), (index, char)
        assert italic == (index in pos("包含 粗体") or index in pos("独立")), (index, char)
    expect(page.locator("#undo")).to_be_enabled()
    page.locator("#undo").click()
    expect(page.locator("#editor")).to_have_value(original)
    assert source.read_text(encoding="utf-8") == original


@pytest.mark.parametrize("editor", ["v06_03_public_corpus.html"], indirect=True)
def test_remove_bold_from_part_of_styled_run(editor):
    browser, url, source = editor
    page = browser.new_page(viewport={"width": 1680, "height": 950})
    page.goto(url)
    original = source.read_text(encoding="utf-8")
    original = original.replace("<strong>粗体片段", '<strong class="emphasis" style="color:#ab1234">粗体片段')
    page.locator("#editor").fill(original)
    paragraph = page.frame_locator("#preview-frame").locator(".mixed-parent")
    run = paragraph.locator(".emphasis")
    run.dblclick()
    expect(paragraph).to_be_focused()
    select_characters(paragraph, "体片")
    page.keyboard.press("Control+b")
    with page.expect_response(lambda r: r.url.endswith("/api/inspector/apply")) as result:
        page.keyboard.press("Enter")
    assert result.value.json()["ok"], result.value.json().get("error")
    expect(paragraph.locator("strong").first).to_be_visible()
    styles = paragraph.evaluate("""p => {
      const walker = document.createTreeWalker(p, NodeFilter.SHOW_TEXT);
      const out = [];
      for (let n = walker.nextNode(); n; n = walker.nextNode()) {
        if (!n.parentElement.closest(".emphasis")) continue;
        const css = getComputedStyle(n.parentElement);
        out.push(...Array.from(n.data, c => [c, Number(css.fontWeight) >= 600, css.color]));
      }
      return out;
    }""")
    assert styles == [[c, c in "粗段", "rgb(171, 18, 52)"] for c in "粗体片段"]
