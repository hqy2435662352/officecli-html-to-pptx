"""Verify and patch a selected object's position, size or rotation in the source HTML."""

from __future__ import annotations

import math
import re
from typing import Any

import cssselect2
import tinycss2
from lxml import html

from .contract import SHAPE_GEOMETRY_TOKEN_SET
from .workbench_inspector import _event_for, _inline_declarations
from .workbench_preview import _kind_for

_GEOMETRY = {"position", "left", "top", "width", "height"}
_TRANSFORMS = {"transform", "scale", "rotate", "translate", "zoom", "perspective", "transform-box",
               "transform-style", "all"}
_TRANSFORM_EFFECTS = _TRANSFORMS | {"transform-origin"}
_CONSTRAINTS = {"right", "bottom", "min-width", "max-width", "min-height", "max-height",
                "direction", "writing-mode", "inline-size", "block-size", "position-anchor"}
_SIZE_PROPERTIES = {"width", "height", "min-width", "max-width", "min-height", "max-height",
                    "inline-size", "block-size"}
_PIXEL = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)px", re.I)
_ROTATE = re.compile(r"rotate\(\s*(-?(?:\d+(?:\.\d*)?|\.\d+))deg\s*\)", re.I)
_CENTER_ORIGINS = {"center", "center center", "50%", "50% 50%", "center 50%", "50% center"}


def _finite_number(value):
    if type(value) not in {float, int}:
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _declarations(content, *, offsets_only=False):
    for declaration in tinycss2.parse_blocks_contents(content, skip_comments=True, skip_whitespace=True):
        if declaration.type != "declaration":
            raise ValueError("Nested or ambiguous CSS needs a source edit.")
        name = declaration.lower_name
        if offsets_only and name in _SIZE_PROPERTIES:
            continue
        if (name in _GEOMETRY | _CONSTRAINTS | _TRANSFORM_EFFECTS
                or name.startswith(("inset", "animation", "transition", "offset-"))):
            yield name, tinycss2.serialize(declaration.value).strip(), declaration.important


def _computed_pixel(styles, name):
    value = styles.get(name)
    if not isinstance(value, str) or not _PIXEL.fullmatch(value):
        raise ValueError(f"Preview {name} is not a fixed pixel value.")
    number = float(value[:-2])
    if not math.isfinite(number):
        raise ValueError(f"Preview {name} is not finite.")
    return number


def _geometry_styles(text, event, *, offsets_only):
    marker = "data-workbench-geometry-probe"
    insert = event.start + 1 + len(event.tag)
    doc = html.document_fromstring(text[:insert] + " " + marker + '=""' + text[insert:])
    nodes = doc.xpath(f"//*[@{marker}]")
    if len(nodes) != 1:
        raise ValueError("The source range has ambiguous ownership.")
    element = nodes[0]
    del element.attrib[marker]
    if offsets_only:
        if not any("slide" in (parent.get("class") or "").split() for parent in element.iterancestors()):
            raise ValueError("只能移动幻灯片内的文本框。")
        if any(parent.tag in {"ul", "ol"} for parent in element.iterancestors()):
            raise ValueError("这个列表会导出为一个文本框，条目无法单独移动。")
    elif element.getparent() is None or "slide" not in (element.getparent().get("class") or "").split():
        raise ValueError("Geometry edits support objects directly on the slide.")
    if any("stylesheet" in link.get("rel", "").lower().split() for link in doc.iter("link")):
        raise ValueError("External stylesheet geometry cannot be verified.")

    root = cssselect2.ElementWrapper.from_html_root(doc)
    target = next(node for node in root.iter_subtree() if node.etree_element is element)
    candidates: dict[str, set[str]] = {}

    def collect(declarations, ancestor=False, inline=False):
        for name, value, important in declarations:
            transform_property = name in _TRANSFORM_EFFECTS or name.startswith(("offset-", "animation", "transition"))
            if ancestor and not transform_property:
                continue
            if important or "var(" in value.lower():
                raise ValueError(f"Cannot safely edit with {name}: {value}.")
            if transform_property:
                if ancestor:
                    if name != "transform-origin" and value.strip().lower() != "none":
                        raise ValueError("Ancestor transforms make object geometry ambiguous.")
                    continue
                if name not in {"transform", "transform-origin"} and value.strip().lower() == "none":
                    continue
                if name not in {"transform", "transform-origin"}:
                    raise ValueError(f"Only a simple rotate transform is supported, not {name}.")
                if name != "transform" and value.strip().lower() == "none":
                    continue
                if inline:
                    candidates[name] = {value}
                else:
                    candidates.setdefault(name, set()).add(value)
                continue
            if offsets_only and name in {"right", "bottom"} and value.strip().lower() == "auto":
                continue
            if name not in _GEOMETRY:
                raise ValueError(f"Cannot safely edit with {name}: {value}.")
            if inline:
                candidates[name] = {value}
            else:
                candidates.setdefault(name, set()).add(value)

    for sheet in doc.iter("style"):
        for rule in tinycss2.parse_stylesheet(sheet.text or "", skip_comments=True, skip_whitespace=True):
            if rule.type == "at-rule" and rule.lower_at_keyword in {"charset", "font-face"}:
                continue
            if rule.type != "qualified-rule":
                raise ValueError("Conditional or external CSS needs a source edit.")
            selector = tinycss2.serialize(rule.prelude).strip()
            if re.search(r"\[\s*style\b", selector, re.I):
                raise ValueError("An inline override could change a style-dependent selector.")
            declarations = list(_declarations(rule.content, offsets_only=offsets_only))
            if not declarations:
                continue
            if ":" in selector or sheet.get("media"):
                raise ValueError("Conditional geometry needs a source edit.")
            try:
                selectors = cssselect2.compile_selector_list(selector)
            except cssselect2.SelectorError as exc:
                raise ValueError("The geometry selector cannot be resolved.") from exc
            for node in (*target.ancestors, target):
                if any(selector.test(node) for selector in selectors):
                    collect(declarations, ancestor=node is not target)
    for node in target.ancestors:
        collect(_declarations(node.etree_element.get("style", ""), offsets_only=offsets_only), ancestor=True)
    collect(_declarations(element.get("style", ""), offsets_only=offsets_only), inline=True)
    return candidates


def _text_offsets(candidates, styles):
    position = styles["position"]
    authored = {value.lower() for value in candidates.get("position", {"static"})}
    if position == "static":
        authored = {"static" if value in {"initial", "unset"} else value for value in authored}
    if authored != {position}:
        raise ValueError("源码和画布中的文本定位方式不一致。")
    if candidates.get("transform", {"none"}) - {"none", "initial"}:
        raise ValueError("这个文本框的变换无法按画布坐标移动。")

    offsets = {"position": position}
    for name in ("left", "top"):
        values = candidates.get(name, {"auto"})
        value = next(iter(values)).lower() if len(values) == 1 else ""
        if value in {"auto", "initial", "unset"} and position != "absolute":
            offset = 0.0
        elif value == "0" or _PIXEL.fullmatch(value):
            offset = float(value.removesuffix("px"))
        else:
            raise ValueError("文本框的位置需要能从源码确定为像素偏移。")
        if position == "static" and offset != 0:
            raise ValueError("启用相对定位会同时改变源码中已有的偏移。")
        rendered = styles.get(name)
        if not (rendered == "auto" and offset == 0) and not math.isclose(
            _computed_pixel(styles, name), offset, rel_tol=0, abs_tol=0.02
        ):
            raise ValueError("文本框在画布上的偏移与源码不一致。")
        offsets[name] = offset
    return offsets


def _authored_geometry(candidates, computed):
    if candidates.get("position") != {"absolute"}:
        raise ValueError("Geometry edits require absolute positioning.")
    box = {}
    for name in ("left", "top", "width", "height"):
        values = candidates.get(name, set())
        value = next(iter(values)) if len(values) == 1 else ""
        if not _PIXEL.fullmatch(value):
            raise ValueError(f"Geometry edits require one unambiguous pixel value for {name}.")
        box[name] = float(value[:-2])
        if not math.isfinite(box[name]) or (name in {"width", "height"} and box[name] <= 0):
            raise ValueError(f"Invalid fixed geometry for {name}.")

    transforms = candidates.get("transform", {"none"})
    if len(transforms) != 1:
        raise ValueError("A single transform value is required.")
    transform = next(iter(transforms)).strip().lower()
    if transform in {"none", "initial"}:
        angle = 0.0
    else:
        match = _ROTATE.fullmatch(transform)
        if not match:
            raise ValueError("Only one simple rotate(<degrees>) transform is supported.")
        source_angle = float(match.group(1))
        if not math.isfinite(source_angle):
            raise ValueError("Rotation must be finite.")
        angle = source_angle % 360

    origins = candidates.get("transform-origin", set())
    origin_center = (len(origins) <= 1 and
                     (not origins or next(iter(origins)).strip().lower() in _CENTER_ORIGINS))
    if angle and not origin_center:
        raise ValueError("Rotated geometry requires the centered transform origin.")
    metrics = {
        "left": box["left"], "top": box["top"],
        "width": box["width"], "height": box["height"],
        "margin_left": 0.0, "margin_top": 0.0,
        "extra_width": 0.0, "extra_height": 0.0,
        "minimum_width": 0.0, "minimum_height": 0.0,
    }
    if computed is not None:
        styles = computed.get("styles", {}) if isinstance(computed, dict) else {}
        if not isinstance(styles, dict) or styles.get("position") != "absolute":
            raise ValueError("Preview position differs from the fixed source geometry.")
        for name, value in box.items():
            rendered = styles.get(name)
            if (not isinstance(rendered, str) or not _PIXEL.fullmatch(rendered)
                    or not math.isclose(float(rendered[:-2]), value, rel_tol=0, abs_tol=0.02)):
                raise ValueError(f"Preview {name} differs from the fixed source geometry.")
        model = styles.get("box-sizing")
        if model not in {"border-box", "content-box"}:
            raise ValueError("Preview box sizing could not be verified.")
        padding_left = _computed_pixel(styles, "padding-left")
        padding_right = _computed_pixel(styles, "padding-right")
        padding_top = _computed_pixel(styles, "padding-top")
        padding_bottom = _computed_pixel(styles, "padding-bottom")
        border_left = _computed_pixel(styles, "border-left-width")
        border_right = _computed_pixel(styles, "border-right-width")
        border_top = _computed_pixel(styles, "border-top-width")
        border_bottom = _computed_pixel(styles, "border-bottom-width")
        metrics["margin_left"] = _computed_pixel(styles, "margin-left")
        metrics["margin_top"] = _computed_pixel(styles, "margin-top")
        metrics["left"] += metrics["margin_left"]
        metrics["top"] += metrics["margin_top"]
        extra_width = padding_left + padding_right + border_left + border_right
        extra_height = padding_top + padding_bottom + border_top + border_bottom
        metrics["minimum_width"] = extra_width
        metrics["minimum_height"] = extra_height
        if model == "content-box":
            metrics["extra_width"] = extra_width
            metrics["extra_height"] = extra_height
        elif box["width"] < extra_width or box["height"] < extra_height:
            raise ValueError("Preview border-box dimensions are smaller than padding and border.")
        metrics["width"] += metrics["extra_width"]
        metrics["height"] += metrics["extra_height"]
        transform_style = styles.get("transform")
        if not isinstance(transform_style, str):
            raise ValueError("Preview transform could not be verified.")
        _verify_transform(transform_style, angle, styles.get("transform-origin"), metrics)
    return box, angle, origin_center, metrics


def _verify_transform(transform, angle, origin, metrics):
    actual = [1.0, 0.0, 0.0, 1.0, 0.0, 0.0]
    if transform.strip().lower() != "none":
        match = re.fullmatch(r"matrix\(([^)]+)\)", transform.strip(), re.I)
        if not match:
            raise ValueError("Preview transform is not a simple two-dimensional rotation.")
        try:
            actual = [float(part.strip()) for part in match.group(1).split(",")]
        except ValueError as exc:
            raise ValueError("Preview transform could not be parsed.") from exc
        if len(actual) != 6 or not all(math.isfinite(value) for value in actual):
            raise ValueError("Preview transform could not be parsed.")
    radians = math.radians(angle)
    expected = [math.cos(radians), math.sin(radians), -math.sin(radians), math.cos(radians), 0.0, 0.0]
    if any(not math.isclose(value, wanted, rel_tol=0, abs_tol=0.002) for value, wanted in zip(actual, expected)):
        raise ValueError("Preview transform differs from the source rotation.")
    if angle:
        if not isinstance(origin, str):
            raise ValueError("Preview transform origin could not be verified.")
        parts = origin.split()
        if (len(parts) != 2 or any(not _PIXEL.fullmatch(part) for part in parts)
                or not math.isclose(float(parts[0][:-2]), metrics["width"] / 2, rel_tol=0, abs_tol=0.02)
                or not math.isclose(float(parts[1][:-2]), metrics["height"] / 2, rel_tol=0, abs_tol=0.02)):
            raise ValueError("Preview transform origin differs from the centered source origin.")


def _geometry_target(text, selection, computed=None, *, moving=False):
    if selection.get("kind") not in {"text", "shape", "picture"}:
        raise ValueError("Resize and Rotate support fixed-position text, Shapes and Pictures.")
    event, repaired = _event_for(text, selection)
    if repaired or event is None or _kind_for(event) not in {"text", "shape", "picture"}:
        raise ValueError("Geometry editing requires a uniquely mapped text, Shape, or Picture.")
    if event.has_element_child and not moving:
        raise ValueError("Nested content is read-only for Resize and Rotate.")
    if selection["kind"] == "shape" and event.attrs.get("data-pptx-shape-geometry") not in SHAPE_GEOMETRY_TOKEN_SET:
        raise ValueError("Unsupported native Shape geometry.")
    if selection["kind"] == "picture" and (event.tag != "img" or not (event.attrs.get("src") or "").startswith("data:image/")):
        raise ValueError("Geometry editing supports native data-image Pictures.")
    raw, start, declarations, error = _inline_declarations(text, event)
    if error or (start is not None and (text[start - 1] not in "\"'" or raw != event.attrs.get("style"))):
        raise ValueError(error or "The style attribute has an ambiguous source range.")
    relevant = _GEOMETRY | {"transform", "transform-origin"}
    names = [declaration.name for declaration in declarations if declaration.name in relevant]
    if len(names) != len(set(names)):
        raise ValueError("Duplicate inline geometry needs a source edit.")
    styles = computed.get("styles") if isinstance(computed, dict) else None
    offsets_only = (moving and selection["kind"] == "text" and isinstance(styles, dict)
                    and styles.get("position") in {"static", "relative", "absolute"}
                    and styles.get("transform") == "none")
    candidates = _geometry_styles(text, event, offsets_only=offsets_only)
    if offsets_only:
        if styles.get("display") in {"contents", "none"}:
            raise ValueError("这个元素没有可移动的文本框。")
        if styles["position"] == "static" and event.has_element_child and (
            not event.inline_text_only or computed.get("inline_text_children") is not True
        ):
            raise ValueError("文本框中包含独立定位的内容，移动会改变内部排版。")
        offsets = _text_offsets(candidates, styles)
        return event, raw, start, declarations, offsets, 0.0, False, {}
    box, angle, origin_center, metrics = _authored_geometry(candidates, computed)
    return event, raw, start, declarations, box, angle, origin_center, metrics


def inspect_move(text, selection, computed=None):
    try:
        *_, move_box, angle, _, _metrics = _geometry_target(text, selection, computed, moving=True)
    except ValueError as exc:
        reason = str(exc)
        return {
            "editable": False, "reason": reason,
            "resize": False, "rotate": False, "angle": 0,
            "resize_reason": reason, "rotate_reason": reason,
        }
    if move_box.get("position") in {"static", "relative"}:
        reason = "这个文本框的大小由 HTML 自动排版。"
        return {
            "editable": True, "reason": "", **move_box, "angle": 0,
            "resize": False, "rotate": False, "resize_reason": reason, "rotate_reason": reason,
        }
    try:
        *_, box, angle, origin_center, _metrics = _geometry_target(text, selection, computed)
    except ValueError as exc:
        reason = str(exc)
        return {
            "editable": True, "reason": "", **move_box,
            "resize": False, "rotate": False, "angle": angle,
            "resize_reason": reason, "rotate_reason": reason,
        }
    rotate_reason = "Rotation requires the centered transform origin." if not origin_center else ""
    return {
        "editable": True, "reason": "",
        **box, "resize": True, "rotate": origin_center, "angle": angle,
        "resize_reason": "", "rotate_reason": rotate_reason,
    }


def _format_number(value):
    if not math.isfinite(value):
        raise ValueError("Geometry result must be finite.")
    return f"{value:.3f}".rstrip("0").rstrip(".")


def _changed_pixel(value, previous, *, positive=False):
    if not math.isfinite(value):
        raise ValueError("Geometry result must be finite.")
    rounded = round(value, 3)
    if math.isclose(rounded, previous, rel_tol=0, abs_tol=0.0005):
        return None
    if positive and rounded <= 0:
        raise ValueError("Resize is below the supported pixel precision.")
    return _format_number(rounded) + "px"


def _apply_values(text, event, raw, start, declarations, values, property_name):
    edits = []
    extra = []
    before = text[event.start:event.end]
    for name, value in values.items():
        existing = next((item for item in declarations if item.name == name), None)
        if existing:
            edits.append((start + existing.value_start, start + existing.value_end, value))
        else:
            extra.append(f"{name}: {value}")
    if extra:
        if raw is None:
            end = event.end - (2 if before.endswith("/>") else 1)
            edits.append((end, end, ' style="' + "; ".join(extra) + '"'))
        else:
            separator = "; " if raw.strip() and not raw.rstrip().endswith(";") else " "
            edits.append((start + len(raw), start + len(raw), separator + "; ".join(extra)))
    after = before
    for begin, end, replacement in sorted(edits, reverse=True):
        after = after[:begin - event.start] + replacement + after[end - event.start:]
    if after == before:
        raise ValueError("The geometry is unchanged.")
    return {
        "text": text[:event.start] + after + text[event.end:],
        "property": property_name,
        "before": before,
        "after": after,
        "diff": f"-{before}\n+{after}",
        "local_override": bool(extra),
    }


def apply_move(text, selection, intent: dict[str, Any], computed=None):
    event, raw, start, declarations, box, _, _, _metrics = _geometry_target(
        text, selection, computed, moving=True
    )
    values = {}
    for name, key in (("left", "dx"), ("top", "dy")):
        delta = intent.get(key)
        if not _finite_number(delta) or abs(delta) > 1e308:
            raise ValueError("Move requires finite horizontal and vertical distances.")
        if delta:
            value = _changed_pixel(box[name] + delta, box[name])
            if value:
                values[name] = value
    if values and box.get("position") == "static":
        # Relative offsets keep the original space in flex, grid and normal flow.
        values = {"position": "relative", **values}
    patch = _apply_values(text, event, raw, start, declarations, values, "position")
    patch["move_styles"] = values
    return patch


def apply_geometry(text, selection, intent: dict[str, Any], computed=None):
    event, raw, start, declarations, box, angle, origin_center, metrics = _geometry_target(
        text, selection, computed
    )
    if intent.get("kind") == "rotate":
        target = intent.get("angle")
        if not _finite_number(target):
            raise ValueError("Rotation requires a finite angle in degrees.")
        if not origin_center:
            raise ValueError("Rotation requires the centered transform origin.")
        normalized = round(target % 360, 3)
        if normalized >= 360:
            normalized = 0
        value = "none" if normalized == 0 else f"rotate({normalized:g}deg)"
        current = 0 if angle % 360 == 0 else round(angle % 360, 3)
        if normalized == current:
            raise ValueError("The rotation is unchanged.")
        return _apply_values(text, event, raw, start, declarations, {"transform": value}, "rotation")

    if intent.get("kind") != "resize":
        raise ValueError("Geometry intent must be resize or rotate.")
    handle = intent.get("handle")
    if not isinstance(handle, str) or handle not in {"nw", "n", "ne", "e", "se", "s", "sw", "w"}:
        raise ValueError("Resize requires one of the eight named canvas handles.")
    dx, dy = intent.get("dx"), intent.get("dy")
    if any(not _finite_number(value) or abs(value) > 1e308
           for value in (dx, dy)):
        raise ValueError("Resize requires finite horizontal and vertical distances.")

    radians = math.radians(angle)
    cosine, sine = math.cos(radians), math.sin(radians)
    local_dx = cosine * dx + sine * dy
    local_dy = -sine * dx + cosine * dy
    horizontal = handle[-1] if handle[-1] in "we" else ""
    vertical = handle[0] if handle[0] in "ns" else (handle[1] if len(handle) == 2 else "")
    width = metrics["width"] + (local_dx if horizontal == "e" else -local_dx if horizontal == "w" else 0)
    height = metrics["height"] + (local_dy if vertical == "s" else -local_dy if vertical == "n" else 0)
    if not all(math.isfinite(value) and value > 0 for value in (width, height)):
        raise ValueError("Resize must leave positive width and height without flipping the object.")
    if width < metrics["minimum_width"] or height < metrics["minimum_height"]:
        raise ValueError("Resize cannot shrink below the object's padding and border.")

    anchor_x = metrics["width"] / 2 if horizontal == "w" else -metrics["width"] / 2 if horizontal == "e" else 0
    anchor_y = metrics["height"] / 2 if vertical == "n" else -metrics["height"] / 2 if vertical == "s" else 0
    new_anchor_x = width / 2 if horizontal == "w" else -width / 2 if horizontal == "e" else 0
    new_anchor_y = height / 2 if vertical == "n" else -height / 2 if vertical == "s" else 0
    center_x = metrics["left"] + metrics["width"] / 2
    center_y = metrics["top"] + metrics["height"] / 2
    anchor_world_x = center_x + cosine * anchor_x - sine * anchor_y
    anchor_world_y = center_y + sine * anchor_x + cosine * anchor_y
    new_center_x = anchor_world_x - cosine * new_anchor_x + sine * new_anchor_y
    new_center_y = anchor_world_y - sine * new_anchor_x - cosine * new_anchor_y
    left = new_center_x - width / 2 - metrics["margin_left"]
    top = new_center_y - height / 2 - metrics["margin_top"]
    if not all(math.isfinite(value) for value in (left, top)):
        raise ValueError("Resize produced invalid object coordinates.")
    values = {}
    new_width = width - metrics["extra_width"]
    new_height = height - metrics["extra_height"]
    if new_width <= 0 or new_height <= 0:
        raise ValueError("Resize would consume the object's padding and border.")
    for name, value in (("left", left), ("top", top), ("width", new_width), ("height", new_height)):
        formatted = _changed_pixel(value, box[name], positive=name in {"width", "height"})
        if formatted:
            values[name] = formatted
    return _apply_values(text, event, raw, start, declarations, values, "size")
