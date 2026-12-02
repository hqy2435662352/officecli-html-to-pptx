"""Keep the installed 0.6.3 demo corpus deterministic and complete."""

import base64
import hashlib
import json
from pathlib import Path
import re

from lxml import html
from PIL import Image


FIXTURE_DIR = Path(__file__).parent / "fixtures"
CORPUS = FIXTURE_DIR / "v06_03_public_corpus.html"
REPLACEMENT = FIXTURE_DIR / "v06_03_package-inspected.png"


def test_public_corpus_exercises_the_installed_canvas_surface() -> None:
    source = CORPUS.read_text(encoding="utf-8")
    document = html.fromstring(source)
    slides = document.xpath("//section[contains(concat(' ', normalize-space(@class), ' '), ' slide ')]")

    assert len(slides) == 3
    assert document.xpath("//*[@class='slide-title']")
    assert document.xpath("//*[contains(concat(' ', normalize-space(@class), ' '), ' simple-leaf ')]")
    assert document.xpath("//*[contains(concat(' ', normalize-space(@class), ' '), ' shared-sibling ')]")
    assert document.xpath("//*[@class='mixed-parent']/strong")
    assert document.xpath("//*[@class='mixed-parent']/span")
    assert document.xpath("//*[@class='safe-shape'][@data-pptx-shape-geometry='rect']")
    assert document.xpath("//*[@id='referenced-shape'][@data-pptx-shape-geometry='rect']")
    assert document.xpath("//*[@aria-describedby='referenced-shape']")
    assert document.xpath("//*[@class='package-picture'][starts-with(@src, 'data:image/png;base64,')]")
    assert document.xpath("//*[@id='merged-table']//td[@id='merged-anchor'][@rowspan='2'][@colspan='2']")
    assert document.xpath("//*[@id='localized-fallback'][@data-pptx-rasterize='localized']")
    assert not document.xpath("//*[@data-workbench-marker]")
    assert not document.xpath("//script[not(@type='application/json')]")

    chart_spec = document.xpath("//*[@id='semantic-chart']/script[@data-pptx-chart-spec]")
    assert len(chart_spec) == 1
    spec = json.loads(chart_spec[0].text)
    assert (spec["type"], spec["categories"]) == ("column", ["纸箱", "标签", "托盘"])
    assert [series["values"] for series in spec["series"]] == [[24, 24, 18], [0, 0, 6]]
    chart_reference = document.xpath("//*[@id='semantic-chart']/*[local-name()='svg'][@role='img']")
    assert len(chart_reference) == 1
    assert "纸箱 24/0，标签 24/0，托盘 18/6" in chart_reference[0].get("aria-label")
    assert "物料" in "".join(chart_reference[0].itertext())

    image_data = re.search(r'class="package-picture"[^>]*src="data:image/png;base64,([^"]+)"', source)
    assert image_data
    embedded = base64.b64decode(image_data.group(1), validate=True)
    with Image.open(REPLACEMENT) as replacement:
        assert replacement.format == "PNG"
        assert replacement.size == (120, 80)
        replacement.verify()
    assert hashlib.sha256(embedded).digest() != hashlib.sha256(REPLACEMENT.read_bytes()).digest()
