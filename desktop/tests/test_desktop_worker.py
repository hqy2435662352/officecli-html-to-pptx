from pathlib import Path

import pytest

from officecli_html_to_pptx.desktop_worker import DesktopWorker
from officecli_html_to_pptx.workbench import WorkbenchError


TITLES = Path(__file__).parents[2] / "examples" / "desktop-titles.html"


def open_worker(path, recovery):
    worker = DesktopWorker()
    worker.execute({"action": "open", "path": path, "recovery_root": recovery})
    return worker


def send(worker, action, **args):
    return worker.execute({**worker.state(), "action": action, **args})


def test_targeted_text_patch_and_stale_selection(tmp_path):
    path = tmp_path / "双标题.html"
    source = TITLES.read_text(encoding="utf-8").replace("包装线交付复核", "复核🚚").replace("本周完成包装箱抽检", "复核🚚")
    source = "\ufeff" + source.replace("\n", "\r\n")
    path.write_bytes(source.encode())
    worker = open_worker(path, tmp_path)
    scene = worker.state()
    first, second = scene["slides"][0]["objects"]
    assert first["text"] == second["text"] == "复核🚚"
    send(worker, "text", marker=second["marker"], value="验收 <A> & 完成")
    with pytest.raises(ValueError, match="版本已过期"):
        worker.execute({**scene, "action": "move", "marker": first["marker"], "dx": 1, "dy": 0})
    assert path.read_bytes() == source.encode()
    send(worker, "save")
    assert path.read_bytes() == source.replace("复核🚚</h2>", "验收 &lt;A&gt; &amp; 完成</h2>").encode()


def test_conflict_preserves_external_file_and_recoverable_draft(tmp_path):
    path = tmp_path / "deck.html"
    path.write_bytes(TITLES.read_bytes())
    worker = open_worker(path, tmp_path)
    marker = worker.state()["slides"][0]["objects"][0]["marker"]
    send(worker, "move", marker=marker, dx=120, dy=68)
    modified = send(worker, "copy")["text"]
    send(worker, "keep")
    reopened = open_worker(path, tmp_path)
    assert reopened.state()["recovery"]["available"]
    send(reopened, "restore")
    assert reopened.document.text == modified
    external = path.read_bytes() + b"<!-- external -->"
    path.write_bytes(external)
    with pytest.raises(ValueError, match="磁盘上的 HTML"):
        send(reopened, "keep")
    with pytest.raises(WorkbenchError, match="changed on disk"):
        send(reopened, "move", marker=marker, dx=1, dy=1)
    with pytest.raises(ValueError, match="磁盘上的 HTML"):
        send(reopened, "save")
    assert send(reopened, "copy")["text"] == modified
    assert path.read_bytes() == external
    assert reopened.state()["state"] == "CONFLICT"


def test_partial_and_ambiguous_slides_stay_source_safe(tmp_path):
    path = tmp_path / "deck.html"
    source = TITLES.read_text(encoding="utf-8").replace(
        "</section>", '<div data-pptx-shape-geometry="rect">保持原样</div></section>')
    path.write_text(source, encoding="utf-8")
    worker = open_worker(path, tmp_path)
    page = worker.state()["slides"][0]
    assert len(page["objects"]) == 2 and page["omitted"] == 1
    with pytest.raises(ValueError, match="无法定位"):
        send(worker, "move", marker="1/3", dx=1, dy=2)
    with pytest.raises(WorkbenchError):
        worker.execute({"action": "open", "path": tmp_path / "missing", "recovery_root": tmp_path})
    assert worker.document.source_path == path and path.read_text(encoding="utf-8") == source
    path.write_text(source.replace("</h2>", "</h1>"), encoding="utf-8")
    page = open_worker(path, tmp_path).state()["slides"][0]
    assert page["objects"] == [] and page["reason"]
