from pathlib import Path

import pytest

from officecli_html_to_pptx.workbench_preview import build_preview
from officecli_html_to_pptx.workbench_inspector import _event_for
from officecli_html_to_pptx.workbench_structure import apply_structure, inspect_structure


FIXTURE = Path(__file__).parent / "fixtures/v06_03_history.html"
SOURCE = FIXTURE.read_text(encoding="utf-8")


def select(text, class_name, tmp_path, slide=None):
    preview = build_preview(
        text,
        asset_root=tmp_path,
        resource_base_url="/",
        preview_origin="http://localhost",
    )
    return next(
        item for item in preview.source_map.values()
        if class_name in (item.get("attributes", {}).get("class") or "").split()
        and (slide is None or item.get("slide") == slide)
    )


def complete_end(text, selection):
    event, repaired = _event_for(text, selection)
    assert not repaired and event is not None
    return event.end if event.tag == "img" else event.end_end


@pytest.mark.parametrize(("class_name", "kind"), [("status", "shape"), ("title", "text"), ("package", "picture")])
def test_self_contained_class_objects_support_duplicate_and_delete(class_name, kind, tmp_path):
    text = SOURCE
    selection = select(text, class_name, tmp_path)
    assert selection["kind"] == kind
    capabilities = inspect_structure(text, selection)
    assert capabilities == {
        "duplicate": {"editable": True, "reason": ""},
        "delete": {"editable": True, "reason": ""},
    }

    duplicate = apply_structure(text, selection, {"kind": "duplicate"})
    assert duplicate["property"] == "duplicate"
    assert duplicate["before"] == ""
    assert duplicate["after"]
    assert duplicate["local_override"] is True
    end = complete_end(text, selection)
    assert duplicate["text"] == text[:end] + duplicate["after"] + text[end:]
    assert duplicate["after"].count("left:") == 1
    assert duplicate["after"].count("top:") == 1

    deleted = apply_structure(text, selection, {"kind": "delete"})
    assert deleted["property"] == "delete"
    assert deleted["before"]
    assert deleted["after"] == ""
    assert deleted["local_override"] is False
    assert deleted["text"] == text.replace(deleted["before"], "", 1)


def test_duplicate_class_only_shape_uses_24px_local_position_and_preserves_siblings(tmp_path):
    selection = select(SOURCE, "status", tmp_path)
    patch = apply_structure(SOURCE, selection, {"kind": "duplicate"})
    marker = '<div class="status" data-pptx-shape-geometry="rect">抽检完成</div>'
    expected_copy = (
        '<div class="status" data-pptx-shape-geometry="rect" '
        'style="left: 164px; top: 574px">抽检完成</div>'
    )
    assert patch["after"] == expected_copy
    assert patch["text"] == SOURCE.replace(marker, marker + expected_copy, 1)
    assert patch["local_override"] is True


def test_delete_removes_only_selected_complete_element_bytes(tmp_path):
    selection = select(SOURCE, "status", tmp_path)
    patch = apply_structure(SOURCE, selection, {"kind": "delete"})
    marker = '<div class="status" data-pptx-shape-geometry="rect">抽检完成</div>'
    assert patch["before"] == marker
    assert patch["text"] == SOURCE.replace(marker, "", 1)


def test_id_reference_makes_both_actions_read_only(tmp_path):
    text = SOURCE.replace(
        '<div class="status"',
        '<label for="status-id">关联状态</label>\n    <div id="status-id" class="status"',
    )
    selection = select(text, "status", tmp_path)
    capabilities = inspect_structure(text, selection)
    assert not capabilities["duplicate"]["editable"]
    assert not capabilities["delete"]["editable"]
    assert "referenced" in capabilities["delete"]["reason"]
    with pytest.raises(ValueError, match="referenced"):
        apply_structure(text, selection, {"kind": "delete"})


def test_css_url_reference_makes_id_read_only(tmp_path):
    text = SOURCE.replace(
        ".status {",
        ".reference { filter: url('#status-id'); }\n    .status {",
    ).replace(
        '<div class="status"',
        '<div id="status-id" class="status"',
    )
    selection = select(text, "status", tmp_path)
    capabilities = inspect_structure(text, selection)
    assert not capabilities["duplicate"]["editable"]
    assert not capabilities["delete"]["editable"]
    assert "CSS url(#id)" in capabilities["delete"]["reason"]


def test_css_id_style_blocks_duplicate_but_keeps_unreferenced_delete(tmp_path):
    text = SOURCE.replace(
        ".status {",
        "#status-id { font-size: 40px; }\n    .status {",
    ).replace(
        '<div class="status"',
        '<div id="status-id" class="status"',
    )
    selection = select(text, "status", tmp_path)
    capabilities = inspect_structure(text, selection)
    assert not capabilities["duplicate"]["editable"]
    assert "CSS matching" in capabilities["duplicate"]["reason"]
    assert capabilities["delete"]["editable"]
    deleted = apply_structure(text, selection, {"kind": "delete"})
    assert 'id="status-id"' not in deleted["text"]


def test_dynamic_css_selector_on_id_blocks_duplicate_only(tmp_path):
    text = SOURCE.replace(
        ".status {",
        "#status-id:hover { color: #123456; }\n    .status {",
    ).replace(
        '<div class="status"',
        '<div id="status-id" class="status"',
    )
    selection = select(text, "status", tmp_path)
    capabilities = inspect_structure(text, selection)
    assert not capabilities["duplicate"]["editable"]
    assert "dynamic CSS selector" in capabilities["duplicate"]["reason"]
    assert capabilities["delete"]["editable"]


def test_candidate_id_skips_existing_dangling_idref(tmp_path):
    text = SOURCE.replace(
        '<div class="status"',
        '<div id="status-id" class="status"',
    ).replace(
        '<img class="package"',
        '<label for="status-id-copy1">Pending label</label>\n    <img class="package"',
    )
    selection = select(text, "status", tmp_path)
    patch = apply_structure(text, selection, {"kind": "duplicate"})
    assert 'id="status-id-copy2"' in patch["after"]


def test_duplicate_maps_to_exact_second_slide_with_the_same_class(tmp_path):
    second_slide = (
        '<section class="slide active">\n'
        '  <div class="status" data-pptx-shape-geometry="rect">第二状态</div>\n'
        '</section>\n'
    )
    text = SOURCE.replace("</body>", second_slide + "</body>")
    selection = select(text, "status", tmp_path, slide=2)
    patch = apply_structure(text, selection, {"kind": "duplicate"})
    assert patch["after"].endswith(">第二状态</div>")
    assert patch["after"].startswith('<div class="status" data-pptx-shape-geometry="rect"')
    assert patch["text"].count("抽检完成") == 1
    assert patch["text"].count("第二状态") == 2
    assert patch["text"].count('<div class="status"') == 3


def test_sibling_selector_that_matches_following_object_disables_both_actions(tmp_path):
    text = SOURCE.replace(
        ".status {",
        ".status + .package { opacity: 0.5; }\n    .status {",
    )
    selection = select(text, "status", tmp_path)
    capabilities = inspect_structure(text, selection)
    assert not capabilities["duplicate"]["editable"]
    assert not capabilities["delete"]["editable"]
    assert "sibling or structural" in capabilities["duplicate"]["reason"]


def test_unrelated_sibling_selector_on_earlier_objects_does_not_block_status(tmp_path):
    text = SOURCE.replace(
        ".status {",
        ".title + .note { color: #123456; }\n    .status {",
    )
    selection = select(text, "status", tmp_path)
    capabilities = inspect_structure(text, selection)
    assert capabilities["duplicate"]["editable"]
    assert capabilities["delete"]["editable"]


def test_structural_has_selector_is_read_only_across_slides(tmp_path):
    text = SOURCE.replace(
        ".status {",
        "body:has(.status + .status) .title { color: #123456; }\n    .status {",
    )
    selection = select(text, "status", tmp_path)
    capabilities = inspect_structure(text, selection)
    assert not capabilities["duplicate"]["editable"]
    assert not capabilities["delete"]["editable"]
    assert ":has()" in capabilities["duplicate"]["reason"]


def test_copy_offset_that_would_leave_slide_disables_only_duplicate(tmp_path):
    text = SOURCE.replace("left: 140px; top: 550px; width: 300px", "left: 1620px; top: 550px; width: 300px")
    selection = select(text, "status", tmp_path)
    capabilities = inspect_structure(text, selection)
    assert not capabilities["duplicate"]["editable"]
    assert "not enough room" in capabilities["duplicate"]["reason"]
    assert capabilities["delete"]["editable"]


def test_unknown_data_identity_attribute_is_read_only(tmp_path):
    text = SOURCE.replace(
        'data-pptx-shape-geometry="rect"',
        'data-pptx-shape-geometry="rect" data-owner="runtime-object-7"',
    )
    selection = select(text, "status", tmp_path)
    capabilities = inspect_structure(text, selection)
    assert not capabilities["duplicate"]["editable"]
    assert not capabilities["delete"]["editable"]
    assert "data-owner" in capabilities["delete"]["reason"]


@pytest.mark.parametrize(("sibling", "editable"), [
    ('<div data-pptx-chart><script type="application/json" data-pptx-chart-spec>{}</script></div>', True),
    ('<script type="module" data-pptx-chart-spec></script>', False),
    ('<button onclick="updateCounts()">Update</button>', False),
], ids=["chart-data", "module", "event-handler"])
def test_structure_with_inert_chart_data_or_active_behavior(tmp_path, sibling, editable):
    text = SOURCE.replace("</section>", sibling + "</section>")
    selection = select(text, "status", tmp_path)
    capabilities = inspect_structure(text, selection)
    for action in ("duplicate", "delete"):
        assert capabilities[action]["editable"] is editable
        if editable:
            assert sibling in apply_structure(text, selection, {"kind": action})["text"]
