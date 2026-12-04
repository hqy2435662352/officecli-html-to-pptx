"""Current-session Draft Undo/redo and conflict behavior."""

from __future__ import annotations

import base64
import binascii
import json
from pathlib import Path
import struct
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import zlib

import pytest

from officecli_html_to_pptx.workbench import SourcePatch, WorkbenchError, WorkbenchSession


HTML = """<!doctype html><html><head><style>
.slide { position: relative; width: 1920px; height: 1080px; display: block; }
.title { position: absolute; left: 140px; top: 140px; width: 1550px; height: 120px; font-size: 66px; }
.note { position: absolute; left: 140px; top: 320px; width: 960px; height: 110px; }
.status { position: absolute; left: 140px; top: 550px; width: 300px; height: 96px; }
.package { position: absolute; left: 1240px; top: 350px; width: 440px; height: 294px; object-fit: contain; }
</style></head><body><section class="slide active">
<h1 class="title" id="title">包装线交付复核</h1>
<p class="note" id="note">本周已完成包装箱抽检。</p>
<div class="status" data-pptx-shape-geometry="rect">抽检完成</div>
<img class="package" id="package" alt="本批次包装箱" src="data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/S9sAAAAASUVORK5CYII=">
</section></body></html>"""


def _start(path: Path, recovery_root: Path):
    session = WorkbenchSession.open(path, recovery_root=recovery_root)
    startup = session.start()
    thread = threading.Thread(target=session.serve_forever, daemon=True)
    thread.start()
    for _ in range(100):
        if session.is_running:
            break
        time.sleep(0.01)
    assert session.is_running
    return session, startup, thread


def _api(startup, path: str, payload: dict | None = None):
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = Request(
        startup.base_url + path,
        data=body,
        headers={
            "Accept": "application/json",
            "X-Workbench-Token": startup.token,
            "X-Workbench-Session": startup.session_id,
            **({"Content-Type": "application/json; charset=utf-8"} if body is not None else {}),
        },
        method="POST" if body is not None else "GET",
    )
    try:
        with urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def _current(session: WorkbenchSession) -> tuple[int, str]:
    return session.document.draft_revision, session.document.draft_sha256


def _history_action(session: WorkbenchSession, action: str):
    revision, sha = _current(session)
    return getattr(session, action)(revision, sha)


def _select(session: WorkbenchSession, *, element_id: str):
    preview = session.render_preview(session.document.text)
    item = next(
        selection
        for selection in preview["source_map"].values()
        if selection.get("attributes", {}).get("id") == element_id
    )
    selected = session.preview_selection(
        item["marker"],
        preview["revision"],
        preview["draft_revision"],
        preview["draft_sha256"],
    )
    return preview, selected


def _png_data_uri() -> str:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", binascii.crc32(kind + data) & 0xFFFFFFFF)

    payload = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b"\x00\x20\x40\x60\xff"))
        + chunk(b"IEND", b"")
    )
    return "data:image/png;base64," + base64.b64encode(payload).decode("ascii")


def test_history_http_routes_return_document_preview_patch_and_fresh_capabilities(tmp_path: Path) -> None:
    source = tmp_path / "author.html"
    source.write_text(HTML, encoding="utf-8")
    session, startup, thread = _start(source, tmp_path / "recovery")
    try:
        status, initial = _api(startup, "/api/session")
        assert status == 200
        assert initial["history"] == {
            "can_undo": False,
            "can_redo": False,
            "undo_count": 0,
            "redo_count": 0,
            "message": None,
        }
        stale_status, stale_empty = _api(
            startup,
            "/api/history/undo",
            {"draft_revision": 1, "draft_sha256": initial["document"]["draft_sha256"]},
        )
        assert stale_status == 409
        assert stale_empty["error"]["code"] == "stale_draft"
        assert not stale_empty["history"]["can_undo"]
        original = initial["document"]["text"]
        changed = original.replace("交付复核", "交付复核已完成")
        status, edited = _api(
            startup,
            "/api/draft",
            {
                "text": changed,
                "expected_draft_revision": initial["document"]["draft_revision"],
                "expected_draft_sha256": initial["document"]["draft_sha256"],
            },
        )
        assert status == 200
        assert edited["history"]["can_undo"]
        assert edited["history"]["undo_count"] == 1

        status, undone = _api(
            startup,
            "/api/history/undo",
            {
                "draft_revision": edited["document"]["draft_revision"],
                "draft_sha256": edited["document"]["draft_sha256"],
            },
        )
        assert status == 200
        assert undone["document"]["text"] == original
        assert undone["source_patch"]["diff"]
        assert undone["preview"]["status"] == "CURRENT"
        assert undone["history"]["can_redo"] and not undone["history"]["can_undo"]

        stale_status, stale = _api(
            startup,
            "/api/history/redo",
            {"draft_revision": edited["document"]["draft_revision"], "draft_sha256": edited["document"]["draft_sha256"]},
        )
        assert stale_status == 409
        assert stale["error"]["code"] == "stale_draft"
        assert stale["document"]["text"] == original
        assert stale["history"]["can_redo"]

        status, redone = _api(
            startup,
            "/api/history/redo",
            {
                "draft_revision": undone["document"]["draft_revision"],
                "draft_sha256": undone["document"]["draft_sha256"],
            },
        )
        assert status == 200
        assert redone["document"]["text"] == changed
        assert redone["preview"]["status"] == "CURRENT"

        title = next(
            selection
            for selection in redone["preview"]["source_map"].values()
            if selection.get("attributes", {}).get("id") == "title"
        )
        identity = {
            "preview_revision": redone["preview"]["revision"],
            "draft_revision": redone["preview"]["draft_revision"],
            "draft_sha256": redone["preview"]["draft_sha256"],
        }
        status, selected = _api(startup, "/api/preview/select", {"marker": title["marker"], **identity})
        assert status == 200 and selected["history"]["undo_count"] == 1
        status, inspector_edit = _api(
            startup,
            "/api/inspector/apply",
            {"marker": title["marker"], **identity, "intent": {"kind": "text", "value": "本轮复核已完成"}},
        )
        assert status == 200
        assert inspector_edit["history"]["undo_count"] == 2
        assert inspector_edit["source_patch"]["diff"]
        assert inspector_edit["preview"]["status"] == "CURRENT"
        assert "本轮复核已完成" in inspector_edit["document"]["text"]
        assert source.read_text(encoding="utf-8") == original
    finally:
        session.shutdown()
        thread.join(timeout=5)
        assert not thread.is_alive()


def test_save_after_undo_keeps_redo_and_new_edit_starts_a_branch(tmp_path: Path) -> None:
    source = tmp_path / "author.html"
    source.write_text(HTML, encoding="utf-8")
    session = WorkbenchSession.open(source, recovery_root=tmp_path / "recovery")
    session.start()
    try:
        saved = session.document.text
        changed = saved.replace("交付复核", "复核完成")
        session.update_draft(changed, *_current(session))
        _history_action(session, "undo")
        assert session.document.text == saved
        outcome = session.save_draft(
            SourcePatch(
                session.document.source_sha256,
                session.document.text,
                session.document.draft_revision,
                session.document.draft_sha256,
            )
        )
        assert outcome["outcome"] == "SAVED"
        assert session.history_snapshot()["can_redo"]

        _history_action(session, "redo")
        assert session.document.text == changed
        assert source.read_text(encoding="utf-8") == saved
        _history_action(session, "undo")
        branch = saved.replace("复核", "验收")
        session.update_draft(branch, *_current(session))
        assert not session.history_snapshot()["can_redo"]
        assert session.history_snapshot()["undo_count"] == 1
        _history_action(session, "undo")
        assert session.document.text == saved
        assert source.read_text(encoding="utf-8") == saved
    finally:
        session.close()


def test_recovery_restore_is_one_current_session_history_edit(tmp_path: Path) -> None:
    source = tmp_path / "author.html"
    recovery = tmp_path / "recovery"
    source.write_text(HTML, encoding="utf-8")
    first_session = WorkbenchSession.open(source, recovery_root=recovery)
    first_session.start()
    recovered = first_session.document.text.replace("交付复核", "恢复中的复核")
    first_session.update_draft(recovered, *_current(first_session))
    first_session.close()

    session = WorkbenchSession.open(source, recovery_root=recovery)
    session.start()
    try:
        original = session.document.text
        assert session.document.recovery_summary()["available"]
        session.restore_draft(*_current(session))
        assert session.document.text == recovered
        assert session.history_snapshot()["undo_count"] == 1
        _history_action(session, "undo")
        assert session.document.text == original
        assert source.read_text(encoding="utf-8") == original
    finally:
        session.close()


def test_external_disk_conflict_and_unrecorded_draft_cannot_be_overwritten(tmp_path: Path) -> None:
    source = tmp_path / "author.html"
    source.write_text(HTML, encoding="utf-8")
    session = WorkbenchSession.open(source, recovery_root=tmp_path / "recovery")
    session.start()
    try:
        original = session.document.text
        changed = original.replace("复核", "复核完成")
        session.update_draft(changed, *_current(session))
        external = original + "<!-- external -->"
        source.write_text(external, encoding="utf-8")
        with pytest.raises(WorkbenchError, match="source changed") as conflict:
            _history_action(session, "undo")
        assert conflict.value.code == "CONFLICT"
        assert session.document.text == changed
        assert session.history_snapshot()["can_undo"]
        assert source.read_text(encoding="utf-8") == external

        source.write_text(original, encoding="utf-8")
        unrecorded = changed.replace("完成", "改过")
        session.document.set_draft(
            unrecorded,
            expected_revision=session.document.draft_revision,
            expected_sha256=session.document.draft_sha256,
        )
        with pytest.raises(WorkbenchError, match="no longer matches") as mismatch:
            _history_action(session, "undo")
        assert mismatch.value.code == "history_mismatch"
        assert session.document.text == unrecorded
        assert not session.history_snapshot()["can_undo"]
    finally:
        session.close()


def test_failed_write_that_mutates_memory_clears_old_history(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "author.html"
    source.write_text(HTML, encoding="utf-8")
    session = WorkbenchSession.open(source, recovery_root=tmp_path / "recovery")
    session.start()
    try:
        original = session.document.text
        first = original.replace("复核", "已复核")
        session.update_draft(first, *_current(session))
        persist = session.document._persist_recovery_locked

        def fail_recovery_write() -> None:
            raise OSError("simulated recovery write failure")

        monkeypatch.setattr(session.document, "_persist_recovery_locked", fail_recovery_write)
        second = first.replace("已复核", "复核完成")
        with pytest.raises(WorkbenchError) as failure:
            session.update_draft(second, *_current(session))
        assert failure.value.code == "recovery_write_failed"
        assert session.document.text == second
        assert not session.history_snapshot()["can_undo"]
        monkeypatch.setattr(session.document, "_persist_recovery_locked", persist)
        with pytest.raises(WorkbenchError, match="No current-session"):
            _history_action(session, "undo")
        assert session.document.text == second
    finally:
        session.close()


def test_inspector_text_edit_preserves_draft_when_source_changes_on_disk(tmp_path: Path) -> None:
    source = tmp_path / "author.html"
    source.write_text(HTML, encoding="utf-8")
    session = WorkbenchSession.open(source, recovery_root=tmp_path / "recovery")
    session.start()
    try:
        original = session.document.text
        preview, selected = _select(session, element_id="title")
        external = original + "<!-- external -->"
        source.write_text(external, encoding="utf-8")
        with pytest.raises(WorkbenchError, match="source changed") as conflict:
            session.apply_inspector(
                selected["marker"], preview["revision"], preview["draft_revision"], preview["draft_sha256"],
                {"kind": "text", "value": "不覆盖外部修改"},
            )
        assert conflict.value.code == "CONFLICT"
        assert session.document.text == original
        assert source.read_text(encoding="utf-8") == external
        assert not session.history_snapshot()["can_undo"]
    finally:
        session.close()


def test_inline_edit_cannot_continue_on_a_reassigned_marker(tmp_path):
    source = tmp_path / "slides.html"
    source.write_text('<section class="slide"><div id="first">一</div><p id="second">二</p></section>')
    session = WorkbenchSession.open(source, recovery_root=tmp_path / "recovery")
    session.start()
    try:
        preview, first = _select(session, element_id="first")
        origin = preview["revision"]
        marker = first["marker"]
        cleared = session.apply_inspector(marker, origin, *_current(session),
                                          {"kind": "text", "value": "", "editing_from": origin})["preview"]
        assert cleared["source_map"][marker]["attributes"]["id"] == "second"
        with pytest.raises(WorkbenchError) as error:
            session.apply_inspector(marker, cleared["revision"], *_current(session),
                                    {"kind": "rich-text", "content": ["错误目标"], "editing_from": origin})
        assert error.value.code == "stale_preview"
        assert '<p id="second">二</p>' in session.document.text
    finally:
        session.close()


def test_history_keeps_a_compact_small_edit_and_the_latest_oversized_edit(tmp_path: Path) -> None:
    source = tmp_path / "author.html"
    original = HTML + "<!--" + ("x" * 1024 * 1024) + "-->"
    source.write_text(original, encoding="utf-8")
    session = WorkbenchSession.open(source, recovery_root=tmp_path / "recovery")
    session.start()
    try:
        session._HISTORY_MAX_BYTES = 4096
        changed = original[:-3] + "y-->"
        session.update_draft(changed, *_current(session))
        assert session.history_snapshot()["can_undo"]
        assert session._history_bytes < 1024
        _history_action(session, "undo")
        assert session.document.text == original

        session._HISTORY_MAX_BYTES = 64
        oversized = original + ("z" * 512)
        session.update_draft(oversized, *_current(session))
        assert session.history_snapshot()["undo_count"] == 1
        assert session._history_bytes > session._HISTORY_MAX_BYTES
        _history_action(session, "undo")
        assert session.document.text == original
    finally:
        session.close()


def test_inspector_picture_geometry_and_structure_changes_are_reversible(tmp_path: Path) -> None:
    source = tmp_path / "author.html"
    source.write_text(HTML, encoding="utf-8")
    session = WorkbenchSession.open(source, recovery_root=tmp_path / "recovery")
    session.start()
    try:
        original = session.document.text

        preview, selected = _select(session, element_id="title")
        session.apply_inspector(
            selected["marker"], preview["revision"], preview["draft_revision"], preview["draft_sha256"],
            {"kind": "text", "value": "本周交付复核完成"},
        )
        assert "本周交付复核完成" in session.document.text
        _history_action(session, "undo")
        assert session.document.text == original

        preview, selected = _select(session, element_id="package")
        session.apply_inspector(
            selected["marker"], preview["revision"], preview["draft_revision"], preview["draft_sha256"],
            {"kind": "property", "name": "src", "value": _png_data_uri()},
        )
        assert _png_data_uri() in session.document.text
        _history_action(session, "undo")
        assert session.document.text == original

        preview, selected = _select(session, element_id="title")
        session.apply_inspector(
            selected["marker"], preview["revision"], preview["draft_revision"], preview["draft_sha256"],
            {"kind": "move", "dx": 12, "dy": 8},
        )
        assert "left: 152px" in session.document.text and "top: 148px" in session.document.text
        _history_action(session, "undo")
        assert session.document.text == original

        preview, selected = _select(session, element_id="title")
        session.apply_inspector(
            selected["marker"], preview["revision"], preview["draft_revision"], preview["draft_sha256"],
            {"kind": "duplicate"},
        )
        assert session.document.text.count("<h1 class=\"title\"") == 2
        _history_action(session, "undo")
        assert session.document.text == original

        preview, selected = _select(session, element_id="title")
        session.apply_inspector(
            selected["marker"], preview["revision"], preview["draft_revision"], preview["draft_sha256"],
            {"kind": "delete"},
        )
        assert "id=\"title\"" not in session.document.text
        _history_action(session, "undo")
        assert session.document.text == original
    finally:
        session.close()
