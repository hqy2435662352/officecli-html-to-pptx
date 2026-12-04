"""Read-only navigation for findings on the exact draft that was checked."""

from collections import defaultdict
import re

import cssselect2
from lxml import html
import tinycss2

from .contract import (
    ContractDiagnostic, _gradient_rule_targets, _inline_styles, _is_slide_element, _is_visible_author_element, _localized_fallback_ancestor,
    _node_path, _officehtml_parser, _stylesheet_blocks,
)


def _rule_pages(root, selector, slide_for, doc):
    # Measurement moves the active class between slides; the initial DOM cannot identify those pages.
    selector = tinycss2.serialize(tinycss2.parse_component_value_list(selector, skip_comments=True))
    if re.search(r"\.active(?![\w-])|\[\s*class\b[^\]]*\bactive\b", selector, re.I):
        return []
    pages = set()
    try:
        for match in root.query_all(selector):
            node = match.etree_element
            page = slide_for[node]
            if page and page not in pages and _localized_fallback_ancestor(node) is None and _is_visible_author_element(node, doc):
                pages.add(page)
    except (ValueError, TypeError, SyntaxError, NotImplementedError):
        # A selector outside the static matcher can still have a verified source line.
        return []
    return sorted(pages)


def diagnostic_locations(text: str, findings: tuple[ContractDiagnostic, ...]) -> list[dict]:
    if not findings:
        return []
    doc = html.fromstring(text, parser=_officehtml_parser())
    root = cssselect2.ElementWrapper.from_html_root(doc.getroottree().getroot())
    wanted = {item.source_object for item in findings}
    slide_for = {}
    elements = {}
    slide_number = 0
    for node in root.iter_subtree():
        element = node.etree_element
        if "slide" in node.classes:
            slide_number += 1
            slide_for[element] = slide_number
            elements[f"slide[{slide_number}]"] = element
        else:
            slide_for[element] = slide_for.get(element.getparent())
        path = _node_path(element)
        if path in wanted:
            elements[path] = element

    blocks = defaultdict(list)
    for sheet, block, properties in _stylesheet_blocks(doc):
        source = "style:" + block["selectors"].strip()
        if source in wanted:
            declarations = {prop["name"].lower(): prop for prop in properties}
            blocks[source].append((sheet, block, declarations))

    pages_for_rule = {}
    locations = []
    for item in findings:
        source = item.source_object
        pages, line, color = [], None, None
        if source in blocks:
            if source not in pages_for_rule:
                pages_for_rule[source] = _rule_pages(root, source.removeprefix("style:"), slide_for, doc)
            pages = pages_for_rule[source]
            candidates = []
            for sheet, block, declarations in blocks[source]:
                offset = block.start("body")
                if item.css_property:
                    declaration = declarations.get(item.css_property)
                    if declaration is None or declaration["value"].strip() != item.css_value:
                        continue
                    offset += declaration.start("name")
                if sheet.sourceline:
                    fallback = declarations.get("background-color")
                    candidates.append((
                        sheet.sourceline + sheet.text.count("\n", 0, offset),
                        fallback["value"].strip() if fallback else None,
                    ))
            if len(candidates) == 1:
                line, color = candidates[0]
        elif source in elements:
            target = elements[source]
            line = target.sourceline
            if slide_for[target]:
                pages = [slide_for[target]]
            color = _inline_styles(target).get("background-color")
        location = {"source_object": source, "status": "mapped" if line or pages else "unmapped",
                    "line": line, "slides": pages}
        if source in elements:
            location["tag"] = elements[source].tag
        if item.css_property:
            location["property"] = item.css_property
            if item.css_property in {"background", "background-image"} and any(
                token.type == "function" and token.lower_name.endswith("-gradient")
                for token in tinycss2.parse_component_value_list(item.css_value)
            ):
                location["gradient"] = True
                targets = (_gradient_rule_targets(doc, source.removeprefix("style:"), item.css_value)
                           if source in blocks else [elements[source]] if source in elements else None)
                if targets is not None:
                    location["slides"] = sorted({slide_for[node] for node in targets if slide_for[node]})
                    location["background_pages"] = sorted({slide_for[node] for node in targets if _is_slide_element(node)})
                if color and re.fullmatch(r"#(?:[\da-f]{3}|[\da-f]{6})", color, re.I):
                    location["solid_color"] = color
        locations.append(location)
    return locations
