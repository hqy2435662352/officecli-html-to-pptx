"""Drive the Qt window twice, then independently check the generated OOXML."""

import argparse
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
from xml.etree import ElementTree as ET
from zipfile import ZipFile

P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
TITLES = {"包装线交付复核": (280, 248), "本周完成包装箱抽检": (160, 440)}


def readback(pptx):
    with ZipFile(pptx) as deck:
        size = ET.fromstring(deck.read("ppt/presentation.xml")).find(f"{P}sldSz")
        slide = ET.fromstring(deck.read("ppt/slides/slide1.xml"))
    assert slide.find(f".//{P}pic") is None, "Expected two editable titles"
    positions = {}
    for shape in slide.findall(f".//{P}sp"):
        title = "".join(part.text or "" for part in shape.iter(f"{A}t"))
        offset = shape.find(f"{P}spPr/{A}xfrm/{A}off")
        assert title not in positions
        positions[title] = tuple(int(offset.get(axis)) for axis in ("x", "y"))
    assert set(positions) == set(TITLES), positions
    for title, (x, y) in TITLES.items():
        expected = (round(x * int(size.get("cx")) / 1920), round(y * int(size.get("cy")) / 1080))
        assert positions[title] == expected, (title, positions[title], expected)
    return positions


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("qt_test", type=Path)
    args.add_argument("--output-parent", type=Path)
    options = args.parse_args()
    root = Path(tempfile.mkdtemp(prefix="native-export-", dir=options.output_parent))
    env = dict(os.environ, OFFICECLI_DESKTOP_E2E_DIR=str(root))
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    subprocess.run([options.qt_test.resolve()], env=env, check=True)
    report = {}
    for percent in (50, 100):
        base = root / str(percent) / ".officecli-workbench"
        positions = readback(base / "titles-r01.pptx")
        png = (base / "titles-r01.evidence/comparisons/slide-001.png").read_bytes()
        assert png[:8] == b"\x89PNG\r\n\x1a\n" and min(struct.unpack(">II", png[16:24])) > 0
        report[str(percent)] = positions
    assert report["50"] == report["100"]
    (root / "readback-emu.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(root)


if __name__ == "__main__":
    main()
