"""Read back the native PowerPoint content and comparison images from a desktop trial export."""
import hashlib
import json
import struct
from xml.etree import ElementTree as ET
from zipfile import ZipFile


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def read_export(path, title):
    with ZipFile(path) as deck:
        assert deck.testzip() is None
        types = ET.fromstring(deck.read("[Content_Types].xml"))
        slides = [part for part in types if part.get("ContentType", "").endswith("presentationml.slide+xml")]
        assert len(slides) == 3
        first = ET.fromstring(deck.read("ppt/slides/slide1.xml"))
        assert "包装线交付复核" in [t.text for t in first.findall(".//{*}t")]
        assert first.find(".//{*}pic") is not None and any("/media/" in n for n in deck.namelist())
        second = ET.fromstring(deck.read("ppt/slides/slide2.xml"))
        assert any(c.get("rowSpan") == c.get("gridSpan") == "2" for c in second.findall(".//{*}tc"))
        chart, = [part.get("PartName").lstrip("/") for part in types
                  if part.get("ContentType", "").endswith("drawingml.chart+xml")]
        chart = ET.fromstring(deck.read(chart))
        assert "".join(t.text or "" for t in chart.findall(".//{*}valAx/{*}title//{*}t")) == title
        series = [[int(v.text) for v in s.findall(".//{*}val//{*}v")] for s in chart.findall(".//{*}ser")]
        assert series == [[24, 24, 18], [0, 0, 6]]
    evidence = path.with_suffix(".evidence")
    pictures = []
    for i in range(1, 4):
        img = evidence / "comparisons" / f"slide-{i:03d}.png"
        with img.open("rb") as f:
            header = f.read(24)
        assert header[:8] == b"\x89PNG\r\n\x1a\n"
        width, height = struct.unpack(">II", header[16:24])
        assert width > 100 and height > 100
        pictures.append({"file": img.name, "size": [width, height], "sha256": sha(img)})
    return {"file": path.name, "sha256": sha(path), "slides": 3, "value_axis": title,
            "native_series": series, "merged_cell": "2x2", "comparisons": pictures,
            "status": json.loads((evidence / "result.json").read_text())["status"]}
