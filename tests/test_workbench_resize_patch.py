"""Source-level checks for the safe canvas Resize and Rotate actions."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from officecli_html_to_pptx.workbench import WorkbenchError, WorkbenchSession
from officecli_html_to_pptx.workbench_move import apply_geometry, apply_move, inspect_move
from officecli_html_to_pptx.workbench_preview import build_preview

SOURCE = (Path(__file__).parent / "fixtures/v06_03_move.html").read_text(encoding="utf-8")
TITLE = '<h1 id="title" class="heading">'


def selection_for(text, tmp_path):
    preview = build_preview(text, asset_root=tmp_path, resource_base_url="/", preview_origin="http://localhost")
    return next(item for item in preview.source_map.values() if item["attributes"].get("id") == "title")


@pytest.mark.parametrize(("handle", "expected"), [
    ("nw", (130, 85, 1110, 115)), ("n", (120, 85, 1120, 115)),
    ("ne", (120, 85, 1130, 115)), ("e", (120, 80, 1130, 120)),
    ("se", (120, 80, 1130, 125)), ("s", (120, 80, 1120, 125)),
    ("sw", (130, 80, 1110, 125)), ("w", (130, 80, 1110, 120)),
])
def test_resize_handles_keep_the_opposite_edge_anchored(tmp_path, handle, expected):
    selection = selection_for(SOURCE, tmp_path)
    patch = apply_geometry(SOURCE, selection, {"kind": "resize", "handle": handle, "dx": 10, "dy": 5})
    result = patch["text"]
    assert 'left: ' + str(expected[0]) + 'px' in result
    assert 'top: ' + str(expected[1]) + 'px' in result
    assert 'width: ' + str(expected[2]) + 'px' in result
    assert 'height: ' + str(expected[3]) + 'px' in result
    assert patch["local_override"]
    assert "本周产线运行情况" in result


def test_resize_rotated_object_converts_pointer_delta_and_keeps_anchor(tmp_path):
    text = SOURCE.replace(".heading {", ".heading { transform: rotate(90deg); transform-origin: center center;")
    selection = selection_for(text, tmp_path)
    capabilities = inspect_move(text, selection)
    assert capabilities["resize"] and capabilities["rotate"]
    assert capabilities["angle"] == 90
    patch = apply_geometry(text, selection, {"kind": "resize", "handle": "e", "dx": 0, "dy": 10})
    assert "left: 115px" in patch["text"]
    assert "top: 85px" in patch["text"]
    assert "width: 1130px" in patch["text"]
    assert "height: 120px" in patch["text"]


def test_content_box_padding_keeps_rotated_resize_supported_after_patch(tmp_path):
    text = SOURCE.replace(
        ".heading {",
        ".heading { box-sizing: content-box; width: 100px; height: 60px; padding: 5px 10px; "
        "border: 1px solid black; margin: 3px 4px; transform: rotate(30deg); transform-origin: center;",
    ).replace("width: 1120px; height: 120px;", "width: 100px; height: 60px;")
    selection = selection_for(text, tmp_path)
    computed = {"styles": {
        "position": "absolute", "left": "120px", "top": "80px", "width": "100px", "height": "60px",
        "box-sizing": "content-box", "padding-left": "10px", "padding-right": "10px",
        "padding-top": "5px", "padding-bottom": "5px", "border-left-width": "1px",
        "border-right-width": "1px", "border-top-width": "1px", "border-bottom-width": "1px",
        "margin-left": "4px", "margin-top": "3px", "transform": "matrix(0.866025, 0.5, -0.5, 0.866025, 0, 0)",
        "transform-origin": "61px 36px",
    }}
    assert inspect_move(text, selection, computed)["rotate"]
    patch = apply_geometry(text, selection, {"kind": "resize", "handle": "e", "dx": 10, "dy": 0}, computed)
    assert "width: 108.66px" in patch["text"]

    after = patch["text"]
    style = after.split('style="', 1)[1].split('"', 1)[0]
    values = dict(re.findall(r"(left|top|width): ([^;]+)", style))
    updated = {"styles": dict(computed["styles"])}
    updated["styles"].update(values)
    updated["styles"]["transform-origin"] = "65.33px 36px"
    assert inspect_move(after, selection_for(after, tmp_path), updated)["rotate"]


def test_border_box_smaller_than_padding_is_read_only(tmp_path):
    text = SOURCE.replace(
        ".heading {",
        ".heading { box-sizing: border-box; width: 100px; height: 60px; padding: 40px;",
    ).replace("width: 1120px; height: 120px;", "width: 100px; height: 60px;")
    selection = selection_for(text, tmp_path)
    computed = {"styles": {
        "position": "absolute", "left": "120px", "top": "80px", "width": "100px", "height": "60px",
        "box-sizing": "border-box", "padding-left": "40px", "padding-right": "40px",
        "padding-top": "40px", "padding-bottom": "40px", "border-left-width": "0px",
        "border-right-width": "0px", "border-top-width": "0px", "border-bottom-width": "0px",
        "margin-left": "0px", "margin-top": "0px", "transform": "none",
        "transform-origin": "50px 30px",
    }}
    assert not inspect_move(text, selection, computed)["resize"]


def test_border_box_resize_cannot_shrink_below_padding_and_border(tmp_path):
    text = SOURCE.replace(
        ".heading {",
        ".heading { box-sizing: border-box; width: 100px; height: 60px; padding: 10px;",
    ).replace("width: 1120px; height: 120px;", "width: 100px; height: 60px;")
    selection = selection_for(text, tmp_path)
    computed = {"styles": {
        "position": "absolute", "left": "120px", "top": "80px", "width": "100px", "height": "60px",
        "box-sizing": "border-box", "padding-left": "10px", "padding-right": "10px",
        "padding-top": "10px", "padding-bottom": "10px", "border-left-width": "0px",
        "border-right-width": "0px", "border-top-width": "0px", "border-bottom-width": "0px",
        "margin-left": "0px", "margin-top": "0px", "transform": "none",
        "transform-origin": "50px 30px",
    }}
    assert inspect_move(text, selection, computed)["resize"]
    with pytest.raises(ValueError, match="padding and border"):
        apply_geometry(text, selection, {"kind": "resize", "handle": "e", "dx": -95, "dy": 0}, computed)


def test_move_remains_available_for_simple_centered_rotation(tmp_path):
    text = SOURCE.replace(".heading {", ".heading { transform: rotate(90deg); transform-origin: center center;")
    selection = selection_for(text, tmp_path)
    assert inspect_move(text, selection)["editable"]
    patch = apply_move(text, selection, {"kind": "move", "dx": 10, "dy": 20})
    assert "left: 130px" in patch["text"]
    assert "top: 100px" in patch["text"]


@pytest.mark.parametrize(("angle", "expected"), [(405, "rotate(45deg)"), (-90, "rotate(270deg)"), (360, "transform: none")])
def test_rotate_normalizes_and_locally_overrides_class_transform(tmp_path, angle, expected):
    text = SOURCE.replace(".heading {", ".heading { transform: rotate(30deg); transform-origin: center center;")
    selection = selection_for(text, tmp_path)
    result = inspect_move(text, selection)
    assert result["angle"] == 30 and result["rotate"] and result["resize"]
    patch = apply_geometry(text, selection, {"kind": "rotate", "angle": angle})
    assert expected in patch["text"]
    assert ".heading { transform: rotate(30deg)" in patch["text"]
    assert patch["local_override"]


@pytest.mark.parametrize("css", [
    "width: 50%", "transform: matrix(1, 0, 0, 1, 0, 0)",
    "transform: rotate(+30deg)", "transform: rotate(20deg) scale(2)",
    "transform: rotate(20deg); transform-origin: 20% 50%",
    "transform: rotate(20deg); transform: scale(2)",
    "left: 1px !important", "width: 0px", "width: var(--width)",
])
def test_unsafe_resize_or_rotation_is_read_only(tmp_path, css):
    text = SOURCE.replace(TITLE, TITLE[:-1] + ' style="' + css + '">')
    capabilities = inspect_move(text, selection_for(text, tmp_path))
    assert not capabilities["resize"]
    assert not capabilities["rotate"]
    assert capabilities["resize_reason"]
    assert capabilities["rotate_reason"]
    with pytest.raises(ValueError):
        apply_geometry(text, selection_for(text, tmp_path), {"kind": "resize", "handle": "se", "dx": 1, "dy": 1})


def test_contract_supported_initial_transform_is_identity(tmp_path):
    text = SOURCE.replace(".heading {", ".heading { transform: initial;")
    capabilities = inspect_move(text, selection_for(text, tmp_path))
    assert capabilities["editable"] and capabilities["resize"] and capabilities["rotate"]
    assert capabilities["angle"] == 0


def test_resize_edge_does_not_copy_unchanged_class_geometry(tmp_path):
    patch = apply_geometry(SOURCE, selection_for(SOURCE, tmp_path),
                           {"kind": "resize", "handle": "e", "dx": 10, "dy": 0})
    assert '<h1 id="title" class="heading" style="width: 1130px">' in patch["text"]


def test_nested_text_container_and_computed_transform_mismatch_are_read_only(tmp_path):
    nested = SOURCE.replace("包装线运行周报</h1>", "<span>包装线运行</span>周报</h1>")
    capabilities = inspect_move(nested, selection_for(nested, tmp_path))
    assert capabilities["editable"]
    assert not capabilities["resize"] and not capabilities["rotate"]
    patch = apply_move(nested, selection_for(nested, tmp_path), {"dx": 10, "dy": 0})
    assert 'left: 130px' in patch["text"]

    commented = SOURCE.replace("包装线运行周报</h1>", "包装线<!-- geometry note -->运行周报</h1>")
    assert inspect_move(commented, selection_for(commented, tmp_path))["resize"]

    selection = selection_for(SOURCE, tmp_path)
    computed = {"styles": {"position": "absolute", "left": "120px", "top": "80px",
                           "width": "1120px", "height": "120px", "transform": "matrix(1, 0.2, 0, 1, 0, 0)"}}
    assert not inspect_move(SOURCE, selection, computed)["rotate"]


@pytest.mark.parametrize("intent", [
    {"kind": "resize", "handle": "e", "dx": -2000, "dy": 0},
    {"kind": "resize", "handle": "bad", "dx": 1, "dy": 1},
    {"kind": "resize", "handle": "e", "dx": 10**1000, "dy": 0},
    {"kind": "rotate", "angle": float("inf")},
])
def test_invalid_geometry_intents_fail_closed(tmp_path, intent):
    with pytest.raises(ValueError):
        apply_geometry(SOURCE, selection_for(SOURCE, tmp_path), intent)


@pytest.mark.parametrize("kind", ["resize", "rotate"])
def test_geometry_edits_reject_stale_identity_and_external_source(tmp_path, kind):
    path = tmp_path / "deck.html"
    path.write_text(SOURCE, encoding="utf-8")
    session = WorkbenchSession.open(path, recovery_root=tmp_path / "recovery")
    session.start()
    try:
        preview = session.render_preview(SOURCE)
        marker = selection_for(SOURCE, tmp_path)["marker"]
        identity = (marker, preview["revision"], preview["draft_revision"], preview["draft_sha256"])
        session.preview_selection(*identity)
        session.update_draft(SOURCE + "\n", preview["draft_revision"], preview["draft_sha256"])
        session.update_draft(SOURCE, session.document.draft_revision, session.document.draft_sha256)
        intent = ({"kind": "rotate", "angle": 45} if kind == "rotate" else
                  {"kind": "resize", "handle": "se", "dx": 10, "dy": 10})
        with pytest.raises(WorkbenchError, match="stale"):
            session.apply_inspector(*identity, intent)

        preview = session.render_preview(SOURCE)
        identity = (marker, preview["revision"], preview["draft_revision"], preview["draft_sha256"])
        session.preview_selection(*identity)
        path.write_text("external edit", encoding="utf-8")
        with pytest.raises(WorkbenchError, match="source changed"):
            session.apply_inspector(*identity, intent)
        assert session.document.text == SOURCE
        assert session.document.draft_revision == identity[2]
        assert path.read_text(encoding="utf-8") == "external edit"
    finally:
        session.close()
