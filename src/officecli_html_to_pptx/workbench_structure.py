"""Bounded source patches for self-contained text, Shape, and Picture objects."""

from __future__ import annotations

from copy import deepcopy
import math
import re
from typing import Any

import cssselect2
import tinycss2
from lxml import html

from .contract import AUTHOR_CANVAS_SIZES, SHAPE_GEOMETRY_TOKEN_SET
from .workbench_inspector import _event_for, _inline_declarations
from .workbench_move import _geometry_target
from .workbench_preview import _kind_for

_INTERACTIVE_TAGS = {"a", "button", "form", "iframe", "input", "label", "select", "textarea"}
_REFERENCE_ATTRIBUTES = {
    "aria-activedescendant", "aria-controls", "aria-describedby", "aria-details",
    "aria-errormessage", "aria-flowto", "aria-labelledby", "aria-owns", "commandfor",
    "for", "form", "headers", "itemref", "list", "usemap",
}
_FRAGMENT_ATTRIBUTES = {"cite", "formaction", "href", "src", "xlink:href"}
_ALLOWED_ATTRIBUTES = {
    "alt", "aria-label", "aria-roledescription", "class", "dir", "height", "id",
    "lang", "role", "src", "style", "title", "width",
}
_STRUCTURAL_SELECTOR = re.compile(
    r"(?<![~=])\s*[+~]\s*(?![=])|"
    r":(?:first|last|only|nth)(?:-last)?-(?:child|of-type)\b|:empty\b|:has\s*\(",
    re.I,
)
_DYNAMIC_SELECTOR = re.compile(
    r":(?:active|checked|default|disabled|enabled|focus(?:-within|-visible)?|hover|invalid|link|"
    r"optional|required|read-only|read-write|target|valid|visited)\b",
    re.I,
)
_PIXEL = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)px\Z", re.I)
_SAFE_ID = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*\Z")
_CSS_URL = re.compile(r"url\(\s*(?P<quote>['\"]?)(?P<value>[^)]*?)(?P=quote)\s*\)", re.I)


def _style_rules(doc):
    for sheet in doc.iter("style"):
        if sheet.get("media"):
            raise ValueError("Conditional CSS makes object structure uncertain.")
        rules = tinycss2.parse_stylesheet(sheet.text or "", skip_comments=True, skip_whitespace=True)
        for rule in rules:
            if rule.type == "at-rule" and rule.lower_at_keyword in {"charset", "font-face"}:
                continue
            if rule.type != "qualified-rule":
                raise ValueError("Conditional or nested CSS makes object structure uncertain.")
            selector = tinycss2.serialize(rule.prelude).strip()
            if "\\" in selector:
                raise ValueError("Escaped CSS selectors cannot be checked safely.")
            try:
                compiled = cssselect2.compile_selector_list(selector)
            except cssselect2.SelectorError as exc:
                raise ValueError("An unresolved CSS selector makes object structure uncertain.") from exc
            yield selector, compiled, rule.content


def _rule_declarations(content):
    for declaration in tinycss2.parse_blocks_contents(content, skip_comments=True, skip_whitespace=True):
        if declaration.type != "declaration":
            raise ValueError("Nested CSS declarations make object structure uncertain.")
        yield declaration.lower_name, tinycss2.serialize(declaration.value).strip().lower(), declaration.important


def _element_wrapper(doc, element):
    root = cssselect2.ElementWrapper.from_html_root(doc)
    return next((node for node in root.iter_subtree() if node.etree_element is element), None)


def _slide_size(doc, slide) -> tuple[float, float]:
    wrapper = _element_wrapper(doc, slide)
    if wrapper is None:
        raise ValueError("The selected slide has no unique source mapping.")
    candidates: dict[str, set[str]] = {"position": set(), "width": set(), "height": set()}
    for selector, compiled, content in _style_rules(doc):
        if not any(item.test(wrapper) for item in compiled):
            continue
        for name, value, important in _rule_declarations(content):
            if name not in candidates:
                continue
            if important or "var(" in value:
                raise ValueError("Slide position or size is not a fixed source value.")
            if ":" in selector:
                raise ValueError("Conditional slide layout cannot be verified.")
            candidates[name].add(value)
    inline = tinycss2.parse_declaration_list(slide.get("style") or "", skip_comments=True, skip_whitespace=True)
    for declaration in inline:
        if declaration.type != "declaration":
            raise ValueError("The slide inline style is ambiguous.")
        name = declaration.lower_name
        if name in candidates:
            value = tinycss2.serialize(declaration.value).strip().lower()
            if declaration.important or "var(" in value:
                raise ValueError("Slide position or size is not a fixed source value.")
            candidates[name] = {value}
    if candidates["position"] != {"relative"}:
        raise ValueError("The slide must be a verified relative positioning container.")
    dimensions = []
    for name in ("width", "height"):
        values = candidates[name]
        if len(values) != 1 or not _PIXEL.fullmatch(next(iter(values))):
            raise ValueError(f"The slide {name} must be one fixed pixel value.")
        value = float(next(iter(values))[:-2])
        if not math.isfinite(value):
            raise ValueError(f"The slide {name} is not finite.")
        dimensions.append(value)
    if (dimensions[0], "px", dimensions[1], "px") not in AUTHOR_CANVAS_SIZES:
        raise ValueError("The slide size is outside the fixed Author canvas sizes.")
    return dimensions[0], dimensions[1]


def _insert_attribute(text: str, event, name: str) -> str:
    opening = text[event.start:event.end]
    closing = opening.rfind(">")
    if closing < 0:
        raise ValueError("The selected object's opening tag is incomplete.")
    insert_at = closing - 1 if opening[:closing].rstrip().endswith("/") else closing
    return text[:event.start + insert_at] + f' {name}=""' + text[event.start + insert_at:]


def _document_target(text: str, event):
    probe = "data-workbench-structure-probe"
    while re.search(rf"\b{re.escape(probe)}\b", text, re.I):
        probe += "-x"
    marked = _insert_attribute(text, event, probe)
    doc = html.document_fromstring(marked)
    nodes = doc.xpath(f"//*[@{probe}]")
    if len(nodes) != 1:
        raise ValueError("The selected source range has ambiguous ownership.")
    target = nodes[0]
    del target.attrib[probe]
    slide = target.getparent()
    if slide is None or "slide" not in (slide.get("class") or "").split():
        raise ValueError("Duplicate and Delete support complete objects directly on a slide.")
    if any("stylesheet" in link.get("rel", "").lower().split() for link in doc.iter("link")):
        raise ValueError("External stylesheet selectors cannot be checked safely.")
    slides = [node for node in doc.iter() if "slide" in (node.get("class") or "").split()]
    if type(event.slide) is not int or not 1 <= event.slide <= len(slides) or slides[event.slide - 1] is not slide:
        raise ValueError("The selected source range does not map to its exact slide.")
    width, height = _slide_size(doc, slide)
    return doc, target, slide, width, height


def _css_fragment_reference(css: str, identifier: str) -> bool:
    for match in _CSS_URL.finditer(css):
        value = match.group("value").strip().strip("'\"")
        if "var(" in value.lower():
            raise ValueError("A CSS url() variable could hide an ID reference.")
        if "#" in value and "\\" in value:
            raise ValueError("An escaped CSS fragment reference cannot be verified safely.")
        if "#" in value and "%" in value.rsplit("#", 1)[1]:
            raise ValueError("An encoded CSS fragment reference cannot be verified safely.")
        if re.search(rf"#{re.escape(identifier)}(?![\w-])", value):
            return True
    return False


def _html_fragment_reference(value: str, identifier: str) -> bool:
    if "#" not in value:
        return False
    fragment = value.rsplit("#", 1)[1]
    if "%" in fragment:
        raise ValueError("An encoded HTML fragment reference cannot be verified safely.")
    return re.match(rf"^{re.escape(identifier)}(?![\w-])", fragment) is not None


def _id_is_referenced(doc, identifier: str, target=None) -> bool:
    token = re.compile(rf"(?<![\w-]){re.escape(identifier)}(?![\w-])")
    fragment = re.compile(rf"#{re.escape(identifier)}(?![\w-])")
    for node in doc.iter():
        if node is target:
            continue
        for name, value in node.attrib.items():
            if not value:
                continue
            lowered = name.lower()
            if lowered in _REFERENCE_ATTRIBUTES and token.search(value):
                return True
            if lowered in _FRAGMENT_ATTRIBUTES and _html_fragment_reference(value, identifier):
                return True
            if lowered == "style" and _css_fragment_reference(value, identifier):
                return True
            if lowered not in _REFERENCE_ATTRIBUTES | _FRAGMENT_ATTRIBUTES | {
                "alt", "aria-label", "class", "dir", "height", "lang", "role", "style", "title", "width",
            } and token.search(value):
                return True
    return any(_css_fragment_reference(sheet.text or "", identifier) for sheet in doc.iter("style"))


def _identifier_safety(doc, target) -> None:
    identifier = target.get("id")
    if not identifier:
        return
    if not _SAFE_ID.fullmatch(identifier):
        raise ValueError("The object's ID cannot be safely copied or checked for references.")
    if sum(1 for node in doc.iter() if node.get("id") == identifier) != 1:
        raise ValueError("The object's ID is already duplicated in the source.")
    if _id_is_referenced(doc, identifier, target):
        raise ValueError("The object's ID is referenced by another element or CSS url(#id).")


def _attribute_safety(event) -> None:
    for name in event.attrs:
        if name.startswith("__duplicate__"):
            raise ValueError("Duplicate source attributes make the object's identity uncertain.")
        if name.startswith("on"):
            raise ValueError("Objects with event handlers cannot be copied or deleted safely.")
        if name.startswith("data-") and name != "data-pptx-shape-geometry":
            raise ValueError(f"The object's {name} attribute may carry application identity or references.")
        if name not in _ALLOWED_ATTRIBUTES | {"data-pptx-shape-geometry"}:
            raise ValueError(f"The object's {name} attribute may carry an external reference or action.")


def _unique_copy_id(identifier: str | None, doc) -> str | None:
    if not identifier:
        return None
    ids = {node.get("id") for node in doc.iter() if node.get("id")}
    suffix = 1
    while (candidate := f"{identifier}-copy{suffix}") in ids or _id_is_referenced(doc, candidate):
        suffix += 1
    return candidate


def _number(value: float) -> str:
    if not math.isfinite(value):
        raise ValueError("The copied position must be finite.")
    return f"{value:.3f}".rstrip("0").rstrip(".")


def _clone_opening(text: str, event, box, declarations, new_id: str | None):
    values = {"left": _number(box["left"] + 24) + "px", "top": _number(box["top"] + 24) + "px"}
    style_range = event.attr_ranges.get("style")
    raw_style, style_start, parsed, error = _inline_declarations(text, event)
    if error:
        raise ValueError(error)
    if (style_range is not None and style_start is not None
            and (text[style_start - 1] not in "\"'" or raw_style != event.attrs.get("style"))):
        raise ValueError("The object's inline style source range is ambiguous.")
    declarations_by_name: dict[str, list[Any]] = {}
    for declaration in parsed:
        declarations_by_name.setdefault(declaration.name, []).append(declaration)
    edits: list[tuple[int, int, str]] = []
    local_override = style_range is None
    if style_range is None:
        opening = event.raw
        closing = opening.rfind(">")
        if closing < 0:
            raise ValueError("The object's opening tag is incomplete.")
        insert_at = closing - 1 if opening[:closing].rstrip().endswith("/") else closing
        style = "; ".join(f"{name}: {value}" for name, value in values.items())
        edits.append((insert_at, insert_at, f' style="{style}"'))
    else:
        updated_style = raw_style or ""
        value_edits = []
        missing = []
        for name, value in values.items():
            matches = declarations_by_name.get(name, [])
            if len(matches) > 1:
                raise ValueError(f"The inline {name} declaration is ambiguous.")
            if not matches:
                missing.append(f"{name}: {value}")
            else:
                value_edits.append((matches[0].value_start, matches[0].value_end, value))
        for start, end, value in sorted(value_edits, reverse=True):
            updated_style = updated_style[:start] + value + updated_style[end:]
        if missing:
            separator = (" " if updated_style.rstrip().endswith(";") else "; ") if updated_style.strip() else ""
            updated_style += separator + "; ".join(missing)
            local_override = True
        local_start, local_end = style_range[0] - event.start, style_range[1] - event.start
        edits.append((local_start, local_end, updated_style))
    if new_id:
        id_range = event.attr_ranges.get("id")
        if id_range is None or event.attrs.get("id") is None:
            raise ValueError("The object's ID source token is ambiguous.")
        edits.append((id_range[0] - event.start, id_range[1] - event.start, new_id))
    opening = event.raw
    for start, end, replacement in sorted(edits, reverse=True):
        opening = opening[:start] + replacement + opening[end:]
    return opening, local_override


def _check_room(metrics, angle: float, width: float, height: float) -> None:
    center_x = metrics["left"] + metrics["width"] / 2 + 24
    center_y = metrics["top"] + metrics["height"] / 2 + 24
    radians = math.radians(angle)
    visual_width = abs(math.cos(radians)) * metrics["width"] + abs(math.sin(radians)) * metrics["height"]
    visual_height = abs(math.sin(radians)) * metrics["width"] + abs(math.cos(radians)) * metrics["height"]
    if (center_x - visual_width / 2 < 0 or center_y - visual_height / 2 < 0
            or center_x + visual_width / 2 > width or center_y + visual_height / 2 > height):
        raise ValueError("There is not enough room to place the copy 24px down and right on this slide.")


def _copy_markup(text: str, event, box, new_id: str | None):
    _, _, declarations, error = _inline_declarations(text, event)
    if error:
        raise ValueError(error)
    opening, local_override = _clone_opening(text, event, box, declarations, new_id)
    if event.tag == "img":
        return opening, local_override
    if event.end_start is None or event.end_end is None:
        raise ValueError("The selected object has no complete closing tag.")
    return opening + text[event.end:event.end_end], local_override


def _candidate_tree(doc, target, clone_markup: str | None):
    candidate = deepcopy(doc)
    path = doc.getroottree().getpath(target)
    candidate_target = candidate.xpath(path)
    if len(candidate_target) != 1:
        raise ValueError("The selected source range cannot be checked against CSS selectors.")
    candidate_target = candidate_target[0]
    slide = candidate_target.getparent()
    if clone_markup is None:
        region_start = candidate_target.getnext()
        slide.remove(candidate_target)
        copied = None
    else:
        copied = html.fragment_fromstring(clone_markup)
        copied.tail = candidate_target.tail
        candidate_target.tail = None
        slide.insert(slide.index(candidate_target) + 1, copied)
        region_start = copied
    return candidate, candidate_target, slide, copied, region_start


def _selector_matches(wrapper, compiled) -> bool:
    return any(selector.test(wrapper) for selector in compiled)


def _affected_wrappers(doc, slide, target, copied=None, region_start=None):
    affected = []
    ancestor = target if target is not None and target.getparent() is not None else slide
    while ancestor is not None:
        affected.append(ancestor)
        if ancestor is slide:
            break
        ancestor = ancestor.getparent()
    first = region_start if region_start is not None else (
        copied if copied is not None else (target.getnext() if target is not None else None)
    )
    while first is not None:
        affected.extend(first.iter())
        first = first.getnext()
    if copied is not None:
        affected.extend(copied.iter())
        first = copied.getnext()
        while first is not None:
            affected.extend(first.iter())
            first = first.getnext()
    return [wrapper for element in affected if (wrapper := _element_wrapper(doc, element)) is not None]


def _rule_hits_affected_region(doc, slide, target, compiled, copied=None, region_start=None) -> bool:
    return any(
        _selector_matches(wrapper, compiled)
        for wrapper in _affected_wrappers(doc, slide, target, copied, region_start)
    )


def _selector_impact(doc, slide, target, clone_markup: str | None) -> None:
    candidate, candidate_target, candidate_slide, copied, region_start = _candidate_tree(doc, target, clone_markup)
    original_target_wrapper = _element_wrapper(doc, target)
    copied_wrapper = _element_wrapper(candidate, copied) if copied is not None else None
    if original_target_wrapper is None or (copied is not None and copied_wrapper is None):
        raise ValueError("The selected source range cannot be checked against CSS selectors.")
    for selector, compiled, _content in _style_rules(doc):
        if ":has" in selector.lower():
            raise ValueError("CSS :has() can change selectors across slides, so structure edits are read-only.")
        identifier = target.get("id")
        mentions_id = bool(identifier and (
            re.search(rf"(?<![\w-])#{re.escape(identifier)}(?![\w-])", selector)
            or re.search(rf"\[\s*id\s*[*^$|~]?=\s*['\"]?{re.escape(identifier)}['\"]?\s*\]", selector, re.I)
        ))
        if copied is not None and mentions_id and _DYNAMIC_SELECTOR.search(selector):
            raise ValueError("A dynamic CSS selector uses the object's ID, so a copy could change appearance.")
        if _STRUCTURAL_SELECTOR.search(selector):
            if (_rule_hits_affected_region(doc, slide, target, compiled)
                    or _rule_hits_affected_region(
                        candidate, candidate_slide, candidate_target, compiled, copied, region_start
                    )):
                raise ValueError("A sibling or structural CSS selector could change another slide object.")
        if copied is not None and _selector_matches(original_target_wrapper, compiled) != _selector_matches(copied_wrapper, compiled):
            raise ValueError("The copy's ID or style changes CSS matching, so its appearance is not self-contained.")


def _validate_source(text: str, selection: dict[str, Any], computed=None):
    kind = selection.get("kind")
    if kind not in {"text", "shape", "picture"}:
        raise ValueError("Duplicate and Delete only support text, Shapes, and Pictures.")
    event, repaired = _event_for(text, selection)
    if repaired or event is None or event.end != selection.get("source_end"):
        raise ValueError("The selected object does not have a unique, complete source range.")
    if selection.get("status", "mapped") != "mapped" or _kind_for(event) != kind:
        raise ValueError("The selected source kind changed; refresh Preview before editing.")
    if event.has_element_child or event.has_comment:
        raise ValueError("Nested or commented objects cannot be copied or deleted safely.")
    if kind == "text":
        if event.tag in _INTERACTIVE_TAGS or event.end_start is None:
            raise ValueError("Only complete, non-interactive text leaves can be copied or deleted.")
        if "<" in text[event.end:event.end_start]:
            raise ValueError("Rich text with nested markup cannot be copied or deleted safely.")
    if kind == "shape" and event.attrs.get("data-pptx-shape-geometry") not in SHAPE_GEOMETRY_TOKEN_SET:
        raise ValueError("The native Shape geometry is unsupported.")
    if kind == "picture" and (
        event.tag != "img" or not str(event.attrs.get("src") or "").lower().startswith("data:image/")
    ):
        raise ValueError("Only self-contained data-image Pictures can be copied or deleted.")
    _attribute_safety(event)
    doc, target, slide, width, height = _document_target(text, event)
    has_script = any(
        "data-pptx-chart-spec" not in script.attrib
        or script.get("type", "").strip().lower() != "application/json"
        or "src" in script.attrib
        for script in doc.iter("script")
    )
    if has_script or any(name.startswith("on") for node in doc.iter() for name in node.attrib):
        raise ValueError("Source scripts can depend on object counts or IDs, so structure edits are read-only.")
    geometry = _geometry_target(text, selection, computed)
    event, _raw_style, _style_start, declarations, box, angle, _origin_center, metrics = geometry
    _identifier_safety(doc, target)
    return event, doc, target, slide, width, height, declarations, box, angle, metrics


def _inactive(reason: str) -> dict[str, Any]:
    return {"editable": False, "reason": reason}


def _analyze_structure(text: str, selection: dict[str, Any], computed=None):
    try:
        event, doc, target, slide, width, height, _declarations, box, angle, metrics = _validate_source(
            text, selection, computed
        )
    except ValueError as exc:
        reason = str(exc)
        return None, {"duplicate": _inactive(reason), "delete": _inactive(reason)}

    try:
        _selector_impact(doc, slide, target, None)
        delete = {"editable": True, "reason": ""}
    except ValueError as exc:
        delete = _inactive(str(exc))

    try:
        new_id = _unique_copy_id(target.get("id"), doc)
        clone_markup, _local_override = _copy_markup(text, event, box, new_id)
        _check_room(metrics, angle, width, height)
        _selector_impact(doc, slide, target, clone_markup)
        duplicate = {"editable": True, "reason": ""}
    except ValueError as exc:
        duplicate = _inactive(str(exc))
        clone_markup = None
        _local_override = False
    context = {
        "event": event, "doc": doc, "target": target, "box": box,
        "clone_markup": clone_markup, "local_override": _local_override,
    }
    return context, {"duplicate": duplicate, "delete": delete}


def inspect_structure(text: str, selection: dict[str, Any], computed=None) -> dict[str, dict[str, Any]]:
    _context, capabilities = _analyze_structure(text, selection, computed)
    return capabilities


def apply_structure(text: str, selection: dict[str, Any], intent: dict[str, Any], computed=None) -> dict[str, Any]:
    action = intent.get("kind") if isinstance(intent, dict) else None
    if action not in {"duplicate", "delete"}:
        raise ValueError("Structure intent must be duplicate or delete.")
    context, result = _analyze_structure(text, selection, computed)
    if not result[action]["editable"]:
        raise ValueError(result[action]["reason"])
    event = context["event"]
    if action == "delete":
        end = event.end if event.tag == "img" else event.end_end
        if end is None:
            raise ValueError("The selected object has no complete source range.")
        before = text[event.start:end]
        after = ""
        updated = text[:event.start] + text[end:]
        local_override = False
    else:
        clone_markup = context["clone_markup"]
        local_override = context["local_override"]
        end = event.end if event.tag == "img" else event.end_end
        if end is None:
            raise ValueError("The selected object has no complete source range.")
        before = ""
        after = clone_markup
        updated = text[:end] + after + text[end:]
    return {
        "text": updated,
        "property": action,
        "before": before,
        "after": after,
        "diff": f"-{before}\n+{after}",
        "local_override": local_override if action == "duplicate" else False,
    }
