"""Ephemeral, source-mapped Preview products for the Workbench.

The Preview is deliberately a small adapter around the real Author HTML.  It
never becomes a compiler input: markers, the navigation script, the resource
base, and the isolated-frame policy are added to a transient copy only.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape, unescape
from html.parser import HTMLParser
import json
import mimetypes
from pathlib import Path
import re
from typing import Any
from urllib.parse import quote, unquote, urlsplit

from ._internal.charts import ChartSpecError, parse_chart_spec
from ._internal.slide_layout import SHOW_SLIDE_JS
from .contract import (
    SUPPORTED_INLINE_ELEMENTS,
    TableTopologyError,
    build_logical_table_grid,
)


_RICH_INLINE_TAGS = frozenset((*SUPPORTED_INLINE_ELEMENTS, "br"))


_VOID_TAGS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}
_TEXT_TAGS = {
    "a",
    "blockquote",
    "code",
    "dd",
    "dt",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "label",
    "li",
    "p",
    "pre",
    "span",
    "td",
    "th",
} | set(SUPPORTED_INLINE_ELEMENTS)
_URL_ATTRIBUTES = {
    "action",
    "cite",
    "formaction",
    "href",
    "poster",
    "src",
    "xlink:href",
}
_LOCAL_RESOURCE_SUFFIXES = {
    ".avif",
    ".bmp",
    ".css",
    ".gif",
    ".ico",
    ".jpeg",
    ".jpg",
    ".png",
    ".svg",
    ".ttf",
    ".woff",
    ".woff2",
    ".webp",
}
_EVENT_ATTRIBUTE_RE = re.compile(
    r"\s+on[\w:-]+\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)",
    re.IGNORECASE | re.DOTALL,
)
_MARKER_ATTRIBUTE_RE = re.compile(
    r"\s+data-workbench-marker\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)",
    re.IGNORECASE | re.DOTALL,
)
_ATTRIBUTE_RE = re.compile(
    r"(?P<space>\s+)(?P<name>[\w:-]+)(?P<equals>\s*=\s*)(?P<quote>[\"'])(?P<value>.*?)\4",
    re.IGNORECASE | re.DOTALL,
)
_UNQUOTED_ATTRIBUTE_RE = re.compile(
    r"(?P<space>\s+)(?P<name>[\w:-]+)(?P<equals>\s*=\s*)(?P<value>[^\s\"'=<>`]+)",
    re.IGNORECASE,
)
_CSS_URL_RE = re.compile(
    r"url\(\s*(?:(?P<double>\"[^\"]*\")|(?P<single>'[^']*')|(?P<bare>[^)]*))\s*\)",
    re.IGNORECASE | re.DOTALL,
)


@dataclass(frozen=True)
class PreviewMapEntry:
    marker: str
    kind: str
    tag: str
    slide: int | None
    source_start: int | None
    source_end: int | None
    editor_start: int | None
    editor_end: int | None
    line: int | None
    column: int | None
    status: str
    reason: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "marker": self.marker,
            "kind": self.kind,
            "tag": self.tag,
            "slide": self.slide,
            "source_start": self.source_start,
            "source_end": self.source_end,
            "editor_start": self.editor_start,
            "editor_end": self.editor_end,
            "line": self.line,
            "column": self.column,
            "status": self.status,
            "reason": self.reason,
        }


@dataclass(frozen=True)
class PreviewProduct:
    """One immutable Preview response produced from one draft revision."""

    html: str
    source_map: dict[str, dict[str, Any]]
    slide_count: int
    slides: tuple[dict[str, Any], ...]
    blocked_resources: tuple[dict[str, str], ...]
    parser_repaired: bool
    aspect_ratio: str = "16:9"

    def selection(self, marker: str) -> dict[str, Any]:
        entry = self.source_map.get(marker)
        if entry is None:
            return {"status": "unmapped", "marker": marker, "reason": "unknown_marker"}
        return dict(entry)


@dataclass
class _StartEvent:
    tag: str
    raw: str
    start: int
    end: int
    attrs: dict[str, str | None]
    attr_ranges: dict[str, tuple[int, int]]
    slide: int | None
    self_closing: bool
    inside_special: bool
    parent_index: int | None = None
    table_index: int | None = None
    table_selectable: bool = False
    has_element_child: bool = False
    has_text: bool = False
    has_comment: bool = False
    inline_text_only: bool = True
    end_start: int | None = None
    end_end: int | None = None


def _line_offsets(text: str) -> list[int]:
    offsets = [0]
    for match in re.finditer(r"\n", text):
        offsets.append(match.end())
    return offsets


def _editor_offset(text: str) -> int:
    """Map source offsets to UTF-16 positions in the newline-normalized textarea."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return len(normalized.encode("utf-16-le")) // 2


class _SourceParser(HTMLParser):
    """Collect source-token positions while noting browser-repair hazards."""

    def __init__(self, text: str) -> None:
        super().__init__(convert_charrefs=False)
        self.text = text
        self.offsets = _line_offsets(text)
        self.events: list[_StartEvent] = []
        self.stack: list[tuple[str, bool, int | None, int]] = []
        self.slide_count = 0
        self.current_slide: int | None = None
        self.repaired = False
        self.head_end: int | None = None
        self.body_end: int | None = None
        self.style_data: list[tuple[int, int]] = []

    def _offset(self) -> int:
        line, column = self.getpos()
        if line <= 0 or line > len(self.offsets):
            self.repaired = True
            return 0
        return self.offsets[line - 1] + column

    @staticmethod
    def _attrs_dict(attrs: list[tuple[str, str | None]]) -> dict[str, str | None]:
        # Duplicate attributes are parser-repaired by browsers; retaining one
        # value would make a source click untrustworthy.
        result: dict[str, str | None] = {}
        for key, value in attrs:
            lowered = key.lower()
            if lowered in result:
                result[f"__duplicate__{lowered}"] = value
            else:
                result[lowered] = value
        return result

    def _record_start(self, tag: str, attrs: list[tuple[str, str | None]], *, self_closing: bool) -> None:
        raw = self.get_starttag_text() or ""
        start = self._offset()
        end = start + len(raw)
        lowered = tag.lower()
        attrs_dict = self._attrs_dict(attrs)
        attr_ranges = {
            match.group("name").lower(): (start + match.start("value"), start + match.end("value"))
            for match in _ATTRIBUTE_RE.finditer(raw)
        }
        attr_ranges.update(
            {
                match.group("name").lower(): (start + match.start("value"), start + match.end("value"))
                for match in _UNQUOTED_ATTRIBUTE_RE.finditer(raw)
            }
        )
        if any(key.startswith("__duplicate__") for key in attrs_dict):
            self.repaired = True
        if self.stack:
            self.events[self.stack[-1][3]].has_element_child = True
        parent_index = self.stack[-1][3] if self.stack else None
        table_index = next(
            (item[3] for item in reversed(self.stack) if self.events[item[3]].tag == "table"),
            None,
        )
        table_selectable = (
            table_index is not None and not self.events[table_index].inside_special
        )
        slide = self.current_slide
        if "slide" in set((attrs_dict.get("class") or "").split()):
            self.slide_count += 1
            self.current_slide = self.slide_count
            slide = self.current_slide
        is_special = (
            attrs_dict.get("data-pptx-rasterize") == "localized"
            or "data-pptx-chart" in attrs_dict
            or "data-pptx-shape-geometry" in attrs_dict
            or lowered in {"table", "picture", "svg"}
        )
        self.events.append(
            _StartEvent(
                tag=lowered,
                raw=raw,
                start=start,
                end=end,
                attrs=attrs_dict,
                attr_ranges=attr_ranges,
                slide=slide,
                self_closing=self_closing,
                inside_special=any(is_special for _, is_special, _, _ in self.stack),
                parent_index=parent_index,
                table_index=(len(self.events) if lowered == "table" else table_index),
                table_selectable=table_selectable,
            )
        )
        event_index = len(self.events) - 1
        if lowered == "head":
            self.head_end = end
        if lowered not in _VOID_TAGS and not self_closing:
            self.stack.append((lowered, is_special, self.current_slide, event_index))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._record_start(tag, attrs, self_closing=False)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._record_start(tag, attrs, self_closing=True)

    def handle_endtag(self, tag: str) -> None:
        lowered = tag.lower()
        if lowered == "body":
            self.body_end = self._offset()
        if lowered in _VOID_TAGS:
            self.repaired = True
            return
        if not self.stack or self.stack[-1][0] != lowered:
            self.repaired = True
            stack_tags = [item[0] for item in self.stack]
            if lowered in stack_tags:
                del self.stack[stack_tags.index(lowered) :]
            return
        _, _, parent_slide, event_index = self.stack.pop()
        start = self._offset()
        closing = re.match(r"</\s*[\w:-]+\s*>", self.text[start:], re.IGNORECASE)
        if closing is None:
            self.repaired = True
        else:
            self.events[event_index].end_start = start
            self.events[event_index].end_end = start + closing.end()
        self.current_slide = parent_slide

    def handle_data(self, data: str) -> None:
        if self.stack and self.stack[-1][0] == "style":
            start = self._offset()
            self.style_data.append((start, start + len(data)))
        elif self.stack and data.strip():
            self.events[self.stack[-1][3]].has_text = True

    def handle_entityref(self, name: str) -> None:
        if self.stack:
            self.events[self.stack[-1][3]].has_text = True

    def handle_charref(self, name: str) -> None:
        if self.stack:
            self.events[self.stack[-1][3]].has_text = True

    def handle_comment(self, data: str) -> None:
        if self.stack:
            self.events[self.stack[-1][3]].has_comment = True

    def handle_decl(self, decl: str) -> None:
        if self.stack:
            self.events[self.stack[-1][3]].has_comment = True

    def finish(self) -> None:
        # Whole-paragraph edits may split formatting spans. Keep identified objects
        # and anything with behavior, resources or separate layout out of that path.
        for event in reversed(self.events):
            if event.has_comment:
                event.inline_text_only = False
            if event.parent_index is not None and (
                event.tag not in _RICH_INLINE_TAGS
                or (event.tag != "br" and event.end_start is None)
                or not event.inline_text_only
                or event.attrs.keys() - {"class", "style", "lang", "dir", "title"}
            ):
                self.events[event.parent_index].inline_text_only = False
        if self.stack:
            self.repaired = True


def _kind_for(event: _StartEvent) -> str | None:
    attrs = event.attrs
    if event.inside_special:
        if event.tag in {"td", "th"} and event.table_selectable:
            return "table-cell"
        return None
    if event.tag in {"html", "head", "body", "style", "script", "meta", "link", "base"}:
        return None
    if attrs.get("data-pptx-rasterize") == "localized":
        return "localized-fallback"
    if "data-pptx-chart" in attrs:
        return "chart"
    if "data-pptx-shape-geometry" in attrs:
        return "shape"
    if "slide" in (attrs.get("class") or "").split():
        return "slide-background"
    if event.tag in {"img", "picture", "svg"}:
        return "picture"
    if event.tag == "table":
        return "table"
    if event.tag in _TEXT_TAGS or (event.tag == "div" and event.inline_text_only
                                   and (event.has_text or event.has_element_child)
                                   and "slide" not in (attrs.get("class") or "").split()):
        return "text"
    return None


def _ancestor_index(events: list[_StartEvent], index: int | None, tag: str) -> int | None:
    while index is not None:
        if events[index].tag == tag:
            return index
        index = events[index].parent_index
    return None


def _table_cell_metadata(
    text: str, events: list[_StartEvent], *, parser_repaired: bool
) -> dict[int, dict[str, Any]]:
    """Resolve table cell ownership through the Contract's normalized grid."""
    result: dict[int, dict[str, Any]] = {}
    table_number = 0
    for table_index, table in enumerate(events):
        if table.tag != "table" or table.inside_special:
            continue
        table_number += 1
        table_id = str(table.attrs.get("id") or "").strip()
        table_source = f"table#{table_id}" if table_id else f"table[{table_number}]"
        rows = [
            index
            for index, event in enumerate(events)
            if event.tag == "tr" and event.table_index == table_index
        ]
        cell_indexes: list[list[int]] = []
        grid_rows: list[list[dict[str, Any]]] = []
        for row_number, row_index in enumerate(rows, start=1):
            cells = [
                index
                for index, event in enumerate(events)
                if event.tag in {"td", "th"}
                and event.table_index == table_index
                and _ancestor_index(events, event.parent_index, "tr") == row_index
            ]
            cell_indexes.append(cells)
            row: list[dict[str, Any]] = []
            for column_number, cell_index in enumerate(cells, start=1):
                cell = events[cell_index]
                inner = text[cell.end : cell.end_start] if cell.end_start is not None else ""
                cell_source = f"{table_source}/row[{row_number}]/cell[{column_number}]"
                row.append(
                    {
                        "rowspan": cell.attrs.get("rowspan"),
                        "colspan": cell.attrs.get("colspan"),
                        "source_object": cell_source,
                        "text": inner,
                    }
                )
            grid_rows.append(row)

        reason: str | None = "parser_repaired_candidate" if parser_repaired else None
        regions_by_source: dict[str, Any] = {}
        if reason is None:
            try:
                grid = build_logical_table_grid(grid_rows, source_object=table_source)
                regions_by_source = {region.source_object: region for region in grid.regions}
            except TableTopologyError as exc:
                reason = exc.message

        for row_number, cells in enumerate(cell_indexes, start=1):
            for column_number, cell_index in enumerate(cells, start=1):
                cell_source = f"{table_source}/row[{row_number}]/cell[{column_number}]"
                region = regions_by_source.get(cell_source)
                result[cell_index] = {
                    "table_source": table_source,
                    "table_id": table_id or None,
                    "ownership": "anchor" if region is not None else "unknown",
                    "anchor_row": region.anchor_row if region is not None else None,
                    "anchor_column": region.anchor_column if region is not None else None,
                    "row_span": region.row_span if region is not None else None,
                    "column_span": region.column_span if region is not None else None,
                    "source_row": row_number,
                    "source_column": column_number,
                    "topology": (
                        [region.anchor_row, region.anchor_column, region.row_span, region.column_span]
                        if region is not None
                        else None
                    ),
                    "read_only_reason": reason,
                }
    return result


def _chart_projection(spec: Any) -> dict[str, Any]:
    projection = {
        "type": spec.chart_type,
        "title": spec.title,
        "categories": list(spec.categories),
        "series": [
            {"name": series.name, "values": list(series.values), "color": series.color}
            for series in spec.series
        ],
        "legend": spec.legend,
        "labels": spec.data_labels,
        "category_axis_title": spec.category_axis_title,
        "value_axis_title": spec.value_axis_title,
        "value_axis_number_format": spec.value_axis_number_format,
    }
    if spec.doughnut_hole_size is not None:
        projection["hole_size"] = spec.doughnut_hole_size
    return projection


def _chart_info(
    text: str,
    events: list[_StartEvent],
    chart_index: int,
    *,
    parser_repaired: bool,
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    spec_events = [
        event
        for event in events
        if event.tag == "script"
        and "data-pptx-chart-spec" in event.attrs
        and _chart_ancestor_index(events, event.parent_index) == chart_index
    ]
    info: dict[str, Any] = {"count": len(spec_events)}
    if len(spec_events) != 1:
        info["reason"] = "The selected chart must contain exactly one inert ChartSpec."
        return info, None
    spec_event = spec_events[0]
    mime_type = str(spec_event.attrs.get("type") or "").strip().lower()
    info["mime_type"] = mime_type
    if mime_type != "application/json":
        info["reason"] = "The chart spec must be an inert script type=application/json."
        return info, None
    if parser_repaired or spec_event.end_start is None:
        info["reason"] = "The Preview parser repaired this Candidate, so chart source ranges are read-only."
        return info, None
    spec_start = spec_event.end
    spec_end = spec_event.end_start
    info.update({"spec_start": spec_start, "spec_end": spec_end})
    source_object = f"chart[{chart_index + 1}]"
    try:
        parsed = parse_chart_spec(text[spec_start:spec_end], source_object=source_object)
    except ChartSpecError as exc:
        info["reason"] = exc.message
        return info, None
    info["valid"] = True
    return info, _chart_projection(parsed)


def _chart_ancestor_index(events: list[_StartEvent], index: int | None) -> int | None:
    while index is not None:
        if "data-pptx-chart" in events[index].attrs:
            return index
        index = events[index].parent_index
    return None


def _quoted_attribute_value(value: str) -> str:
    return escape(value, quote=True)


def _is_data_resource(value: str) -> bool:
    lowered = value.strip().lower()
    return lowered.startswith("data:image/") or lowered.startswith("data:font/")


def _file_url_relative(value: str, asset_root: Path) -> str | None:
    parsed = urlsplit(value)
    if parsed.scheme.lower() != "file":
        return None
    raw_path = unquote(parsed.path)
    if parsed.netloc and parsed.netloc not in {"", "localhost"}:
        raw_path = f"//{parsed.netloc}{raw_path}"
    if asset_root.drive and raw_path.startswith("/") and len(raw_path) >= 3 and raw_path[2] == ":":
        raw_path = raw_path[1:]
    try:
        candidate = Path(raw_path).resolve()
        relative = candidate.relative_to(asset_root.resolve())
    except (OSError, ValueError):
        return None
    if not candidate.is_file():
        return None
    return relative.as_posix()


def _resource_url(
    value: str,
    *,
    asset_root: Path,
    base_url: str,
    blocked: list[dict[str, str]],
    context: str,
) -> str:
    stripped = value.strip().strip("\"'")
    if not stripped or stripped.startswith("#"):
        return value
    lowered = stripped.lower()
    if _is_data_resource(stripped):
        return value
    if lowered.startswith("data:"):
        blocked.append({"value": stripped, "context": context, "reason": "data_type_not_allowed"})
        return "about:blank"
    if lowered.startswith("javascript:"):
        blocked.append({"value": stripped, "context": context, "reason": "javascript_url"})
        return "about:blank"
    parsed = urlsplit(stripped)
    if parsed.scheme.lower() in {"http", "https", "ftp", "ws", "wss"} or parsed.netloc:
        blocked.append({"value": stripped, "context": context, "reason": "public_network"})
        return "about:blank"
    if parsed.scheme.lower() == "file":
        relative = _file_url_relative(stripped, asset_root)
        if relative is None:
            blocked.append({"value": stripped, "context": context, "reason": "outside_authorized_root"})
            return "about:blank"
        return f"{base_url}{quote(relative, safe='/')}"
    # Resolve relative resource attributes before the document reaches the
    # sandbox.  A query string on <base> is not retained by browser URL
    # resolution, so absolute session-bound URLs are used for deterministic
    # local assets instead.
    raw_path = unquote(parsed.path)
    try:
        candidate = (asset_root / Path(raw_path)).resolve()
        relative = candidate.relative_to(asset_root.resolve())
    except (OSError, ValueError):
        blocked.append({"value": stripped, "context": context, "reason": "outside_authorized_root"})
        return "about:blank"
    if not candidate.is_file():
        blocked.append({"value": stripped, "context": context, "reason": "resource_not_found"})
        return "about:blank"
    suffix = ""
    if parsed.query:
        suffix += f"?{parsed.query}"
    if parsed.fragment:
        suffix += f"#{parsed.fragment}"
    return f"{base_url}{quote(relative.as_posix(), safe='/')}{suffix}"


def _sanitize_css(
    value: str,
    *,
    asset_root: Path,
    base_url: str,
    blocked: list[dict[str, str]],
) -> str:
    def replace(match: re.Match[str]) -> str:
        raw = next((match.group(name) for name in ("double", "single", "bare") if match.group(name) is not None), "")
        unquoted = raw[1:-1] if len(raw) >= 2 and raw[0] in "\"'" and raw[-1] == raw[0] else raw
        safe = _resource_url(
            unquoted,
            asset_root=asset_root,
            base_url=base_url,
            blocked=blocked,
            context="style",
        )
        return f"url('{safe}')"

    return _CSS_URL_RE.sub(replace, value)


def _sanitize_srcset(
    value: str,
    *,
    asset_root: Path,
    base_url: str,
    blocked: list[dict[str, str]],
) -> str:
    candidates: list[str] = []
    for item in value.split(","):
        parts = item.strip().split(None, 1)
        if not parts:
            continue
        safe = _resource_url(
            parts[0],
            asset_root=asset_root,
            base_url=base_url,
            blocked=blocked,
            context="srcset",
        )
        candidates.append(safe if len(parts) == 1 else f"{safe} {parts[1]}")
    return ", ".join(candidates)


def _sanitize_start_tag(
    event: _StartEvent,
    *,
    asset_root: Path,
    base_url: str,
    blocked: list[dict[str, str]],
) -> str:
    blocked_script = event.tag == "script" and "json" not in (event.attrs.get("type") or "").lower()

    def sanitize_value(name: str, value: str) -> str:
        if name == "style":
            return _sanitize_css(value, asset_root=asset_root, base_url=base_url, blocked=blocked)
        if name == "srcset":
            return _sanitize_srcset(value, asset_root=asset_root, base_url=base_url, blocked=blocked)
        if name in _URL_ATTRIBUTES:
            return _resource_url(
                value,
                asset_root=asset_root,
                base_url=base_url,
                blocked=blocked,
                context=f"{event.tag}.{name}",
            )
        return value

    raw = _EVENT_ATTRIBUTE_RE.sub("", event.raw)
    raw = _MARKER_ATTRIBUTE_RE.sub("", raw)

    def replace_attribute(match: re.Match[str]) -> str:
        name = match.group("name").lower()
        value = match.group("value")
        if blocked_script and name == "type":
            return ""
        value = sanitize_value(name, value)
        return f"{match.group('space')}{match.group('name')}{match.group('equals')}{match.group('quote')}{_quoted_attribute_value(value)}{match.group('quote')}"

    raw = _ATTRIBUTE_RE.sub(replace_attribute, raw)
    def replace_unquoted_attribute(match: re.Match[str]) -> str:
        name = match.group("name").lower()
        if blocked_script and name == "type":
            return ""
        if name not in _URL_ATTRIBUTES and name not in {"srcset", "style"}:
            return match.group(0)
        value = sanitize_value(name, match.group("value"))
        return f'{match.group("space")}{match.group("name")}{match.group("equals")}"{_quoted_attribute_value(value)}"'

    raw = _UNQUOTED_ATTRIBUTE_RE.sub(replace_unquoted_attribute, raw)
    if blocked_script:
        # JSON chart specs remain inert data; every other candidate script is
        # made inert before the document reaches the sandbox.
        closing = "/>" if raw.rstrip().endswith("/>") else ">"
        raw = raw.rstrip()[: -len(closing)] + ' type="application/workbench-blocked"' + closing
    return raw


def _insert_marker(raw: str, marker: str, *, rich_owner: bool = False) -> str:
    closing = "/>" if raw.rstrip().endswith("/>") else ">"
    index = raw.rfind(closing)
    if index < 0:
        return raw
    owner = " data-workbench-rich-owner" if rich_owner else ""
    return f'{raw[:index]} data-workbench-marker="{marker}"{owner}{raw[index:]}'


_CANVAS_INPUT = r"""
  const selectionStyle = document.createElement("style");
  selectionStyle.nonce = document.currentScript.nonce;
  selectionStyle.textContent = `
    /* The canvas polygon marks focus and includes overflowing text. Keep slide-authored outlines. */
    @layer { :where([data-workbench-marker]:focus) { outline-style:none; } }
    #workbench-selection-overlay { position:fixed!important; inset:0!important; width:100vw!important; height:100vh!important;
      overflow:visible!important; pointer-events:none!important; z-index:2147483646!important; }
    #workbench-selection-overlay polygon, #workbench-selection-overlay line { fill:none; stroke:#5046ec; stroke-width:1.5;
      vector-effect:non-scaling-stroke; }
    #workbench-handle-layer { position:fixed!important; inset:0!important; pointer-events:none!important; z-index:2147483647!important; }
    #workbench-handle-layer button.workbench-handle { position:fixed!important; width:14px!important; height:14px!important;
      min-width:14px!important; min-height:14px!important; padding:0!important; margin:0!important; border:2px solid transparent!important;
      border-radius:1px!important; background:transparent!important; box-shadow:none!important;
      pointer-events:auto!important; touch-action:none!important; }
    #workbench-handle-layer button.workbench-handle::after { content:""; position:absolute; inset:0; box-sizing:border-box;
      border:2px solid #5046ec; background:#fff; border-radius:inherit; pointer-events:none; }
    #workbench-handle-layer button[data-workbench-handle="rotate"] { width:16px!important; height:16px!important;
      min-width:16px!important; min-height:16px!important; border-radius:50%!important; cursor:crosshair!important; }
    #workbench-handle-layer button:focus-visible { outline:3px solid #d97706!important; outline-offset:3px!important; }
    [data-workbench-text-editing="true"]:focus { cursor:text!important; }
    @keyframes workbench-caret-blink { 0%,49% { caret-color:currentColor; } 50%,100% { caret-color:transparent; } }
    @supports (caret-animation: manual) {
      [data-workbench-text-editing="true"] { caret-animation:manual!important; caret-color:currentColor; }
      @media (prefers-reduced-motion: no-preference) {
        [data-workbench-text-editing="true"] { animation:workbench-caret-blink 750ms steps(1,end) infinite; }
      }
    }
  `;
  document.head.prepend(selectionStyle);
  const movePreviewRule = selectionStyle.sheet.cssRules[selectionStyle.sheet.insertRule(":not(*) {}")];
  const overlay = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  overlay.id = "workbench-selection-overlay";
  overlay.setAttribute("aria-hidden", "true");
  const selectionPolygon = document.createElementNS("http://www.w3.org/2000/svg", "polygon");
  const rotationStem = document.createElementNS("http://www.w3.org/2000/svg", "line");
  const moveBorder = document.createElementNS("http://www.w3.org/2000/svg", "path");
  moveBorder.style.cssText = "fill:none;stroke:transparent;stroke-width:8;cursor:move;pointer-events:none";
  overlay.append(selectionPolygon, moveBorder, rotationStem);
  document.documentElement.appendChild(overlay);
  const handleLayer = document.createElement("div");
  handleLayer.id = "workbench-handle-layer";
  handleLayer.setAttribute("role", "group");
  handleLayer.setAttribute("aria-label", "选中对象的尺寸与旋转控制柄");
  const resizeNames = ["nw", "n", "ne", "e", "se", "s", "sw", "w"];
  const resizeLabels = {nw:"左上",n:"上",ne:"右上",e:"右",se:"右下",s:"下",sw:"左下",w:"左"};
  const resizeCursors = {nw:"nwse-resize",n:"ns-resize",ne:"nesw-resize",e:"ew-resize",
    se:"nwse-resize",s:"ns-resize",sw:"nesw-resize",w:"ew-resize"};
  const handles = new Map();
  for (const name of [...resizeNames, "rotate"]) {
    const button = document.createElement("button");
    button.type = "button";
    button.hidden = true;
    button.className = "workbench-handle";
    button.dataset.workbenchHandle = name;
    button.setAttribute("aria-label", name === "rotate" ? "旋转选中对象" : `从${resizeLabels[name]}调整对象大小`);
    button.title = button.getAttribute("aria-label");
    button.style.cursor = name === "rotate" ? "crosshair" : resizeCursors[name];
    handleLayer.appendChild(button);
    handles.set(name, button);
  }
  document.documentElement.appendChild(handleLayer);
  let target = null, pick = 0, movable = false, resizable = false, rotatable = false;
  let textEditable = false, pictureEditable = false, textEditing = false, textComposing = false;
  let textEditInput = null, textEditSaved = null, textEditRuns = null, lastTextMarkup = null;
  let textSubmitted = false, finishAfterComposition = null;
  let pendingTextEdit = null, pendingPictureReplace = false;
  let rotationAngle = 0, verified = false, drag = null, pendingNudge = null, restoreFocusHandle = null;
  let pendingMovePick = null;
  const inlineTextChildren = node => [...node.querySelectorAll("*")].every(child => {
    const style = getComputedStyle(child);
    return style.display.startsWith("inline") && !["absolute","fixed","sticky"].includes(style.position);
  });
  const mark = (node, pointer) => {
    if (node === moveBorder) {
      const underneath = pointer && document.elementsFromPoint(pointer.clientX, pointer.clientY)
        .find(el => el.closest("[data-workbench-marker]"));
      const owner = underneath && mark(underneath);
      return owner && !owner.matches(".slide") ? owner : target;
    }
    const marked = node?.closest?.("[data-workbench-marker]");
    const owner = marked?.closest("[data-workbench-rich-owner]");
    return owner && owner !== marked && inlineTextChildren(owner) ? owner : marked;
  };
  const marker = () => target?.getAttribute("data-workbench-marker");
  const previewScale = () => {
    const transform = getComputedStyle(document.body).transform;
    const scale = transform === "none" ? 1 : new DOMMatrix(transform).a;
    return Number.isFinite(scale) && scale > 0 ? scale : 1;
  };
  const rotatePoint = (point, center, radians) => {
    const x = point.x-center.x, y = point.y-center.y;
    const cosine = Math.cos(radians), sine = Math.sin(radians);
    return {x:center.x+x*cosine-y*sine,y:center.y+x*sine+y*cosine};
  };
  const selectionPoints = () => {
    const quad = target?.getBoxQuads?.()[0];
    if (quad) return [quad.p1, quad.p2, quad.p3, quad.p4].map(point => ({x: point.x, y: point.y}));
    const box = target?.getBoundingClientRect();
    if (!box) return [];
    const width = target.offsetWidth*previewScale(), height = target.offsetHeight*previewScale();
    const center = {x:(box.left+box.right)/2,y:(box.top+box.bottom)/2};
    const radians = rotationAngle*Math.PI/180;
    const ux = {x:Math.cos(radians),y:Math.sin(radians)};
    const uy = {x:-Math.sin(radians),y:Math.cos(radians)};
    return [
      {x:center.x-(ux.x*width+uy.x*height)/2,y:center.y-(ux.y*width+uy.y*height)/2},
      {x:center.x+(ux.x*width-uy.x*height)/2,y:center.y+(ux.y*width-uy.y*height)/2},
      {x:center.x+(ux.x*width+uy.x*height)/2,y:center.y+(ux.y*width+uy.y*height)/2},
      {x:center.x+(-ux.x*width+uy.x*height)/2,y:center.y+(-ux.y*width+uy.y*height)/2},
    ];
  };
  const expandTextOutline = points => {
    if (!textEditable || !target || points.length !== 4) return points;
    const style = getComputedStyle(target);
    const extraWidth = style.overflowX === "visible" ? Math.max(0, target.scrollWidth - target.clientWidth) : 0;
    const extraHeight = style.overflowY === "visible" ? Math.max(0, target.scrollHeight - target.clientHeight) : 0;
    if (!extraWidth && !extraHeight) return points;
    // Overflow is measured in slide pixels before scaling and rotation.
    const [nw, ne, se, sw] = points;
    const xFactor = extraWidth / (target.offsetWidth || 1);
    const yFactor = extraHeight / (target.offsetHeight || 1);
    const x = {x:(ne.x - nw.x) * xFactor, y:(ne.y - nw.y) * xFactor};
    const y = {x:(sw.x - nw.x) * yFactor, y:(sw.y - nw.y) * yFactor};
    return [nw, {x:ne.x+x.x, y:ne.y+x.y}, {x:se.x+x.x+y.x, y:se.y+x.y+y.y}, {x:sw.x+y.x, y:sw.y+y.y}];
  };
  const midpoint = (a, b) => ({x:(a.x+b.x)/2, y:(a.y+b.y)/2});
  const positionHandle = (button, point) => {
    button.style.left = `${point.x}px`;
    button.style.top = `${point.y}px`;
    button.style.transform = "translate(-50%, -50%)";
  };
  const formatState = (extra = {}) => {
    send("text-format-state", {editing:!!textEditInput, marker:marker(), pick,
      modified:!!textEditInput && textEditInput.innerHTML !== lastTextMarkup,
      bold:!!textEditInput && document.queryCommandState("bold"),
      italic:!!textEditInput && document.queryCommandState("italic"), ...extra});
  };
  const formatSelection = command => {
    const selection = window.getSelection();
    if (!textEditInput || textComposing || !["bold","italic"].includes(command) || !selection.rangeCount ||
        !textEditInput.contains(selection.anchorNode) || !textEditInput.contains(selection.focusNode)) return;
    // Native editing commands keep the selection, typing style and browser undo stack.
    document.execCommand(command, false);
    if (!selection.isCollapsed) submitTextEdit();
    formatState();
    draw();
  };
  const richChildren = parent => {
    const content = [];
    for (const child of parent.childNodes) {
      if (child.nodeType === Node.TEXT_NODE) { content.push(child.data); continue; }
      const tag = child.localName;
      if (tag === "div" || tag === "p") {
        if (content.length) content.push({tag:"br"});
        content.push(...richChildren(child));
        continue;
      }
      const ref = child.getAttribute("data-workbench-run");
      const original = ref === null ? null : textEditRuns[Number(ref)];
      if (!original && !["b","strong","i","em","br","span"].includes(tag))
        throw new Error("此格式无法直接应用。可以撤销本次输入，或粘贴纯文本。");
      const item = original ? {ref:Number(ref)} : {tag:({strong:"b",em:"i"})[tag] || tag};
      if (tag !== "br") {
        item.children = richChildren(child);
        // Chromium can split styled spans or neutralize a <strong>/<em> when toggling off.
        // Keep author attributes on the server and send only the two changed font properties.
        for (const [property, key, semantic] of [["fontWeight","weight",["b","strong"]],["fontStyle","slant",["i","em"]]]) {
          if (child.style[property] !== (original?.style[property] || "") ||
              (original && semantic.includes(original.localName) !== semantic.includes(tag))) {
            item[key] = getComputedStyle(child)[property];
          }
        }
      }
      content.push(item);
    }
    return content;
  };
  const submitTextEdit = () => {
    const input = textEditInput;
    const markup = input.innerHTML;
    if (markup === lastTextMarkup) return true;
    let patch;
    if (!textSubmitted && !textEditSaved.childElementCount && !input.querySelector(":not(br,div,p)")) {
      const value = input.childElementCount ? input.innerText.replace(/\r\n?/g,"\n") : input.textContent;
      if (value !== textEditSaved.textContent) patch = {value};
    } else {
      try { patch = {content:richChildren(input)}; }
      catch (error) { send("gesture-invalid", {message:error.message}); return false; }
    }
    if (patch) {
      send("direct-text", {marker:marker(), pick, ...patch});
      textSubmitted = true;
    }
    lastTextMarkup = markup;
    return true;
  };
  const endTextEdit = (commit, nextMarker = marker(), showDiff = false) => {
    if (!textEditInput) return true;
    if (commit && textComposing) {
      finishAfterComposition = {nextMarker, showDiff};
      return false;
    }
    if (commit && !submitTextEdit()) {
      send("text-finish-blocked", {marker:marker(), pick});
      return false;
    }
    finishAfterComposition = null;
    const input = textEditInput;
    textEditing = textComposing = false;
    textEditInput = null;
    if (!textSubmitted || !commit) input.replaceChildren(...textEditSaved.childNodes);
    for (const name of ["contenteditable","role","aria-label","aria-multiline","data-workbench-text-editing","style"]) {
      if (textEditSaved.hasAttribute(name)) input.setAttribute(name,textEditSaved.getAttribute(name));
      else input.removeAttribute(name);
    }
    textEditSaved = textEditRuns = lastTextMarkup = null;
    formatState({nextMarker, showDiff});
    draw();
    return true;
  };
  const beginTextEdit = point => {
    if (!target || !verified || !textEditable || textEditing) return false;
    const input = target;
    textEditSaved = input.cloneNode(true);
    textEditRuns = [...textEditSaved.querySelectorAll("*")];
    const style = getComputedStyle(input);
    const textLayoutProperties = ["white-space","white-space-collapse","overflow-wrap","word-break","line-break","-webkit-line-break"]
      .map(name=>[name,style.getPropertyValue(name)]).filter(([,value])=>value);
    input.querySelectorAll("*").forEach((child,index) => {
      child.dataset.workbenchRun = index;
      child.removeAttribute("tabindex");
    });
    input.setAttribute("contenteditable","true");
    input.setAttribute("role","textbox");
    input.setAttribute("aria-label","编辑幻灯片文本");
    input.setAttribute("aria-multiline","true");
    input.setAttribute("data-workbench-text-editing","true");
    for (const [name,value] of textLayoutProperties) input.style.setProperty(name,value,"important");
    textEditInput = input;
    textEditing = true;
    textComposing = false;
    lastTextMarkup = input.innerHTML;
    textSubmitted = false;
    input.focus({preventScroll:true});
    let range = point && document.caretRangeFromPoint?.(point.x, point.y);
    if (!range || !input.contains(range.startContainer)) {
      range = document.createRange();
      range.selectNodeContents(input);
      range.collapse(false);
    }
    const selection = window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    draw();
    formatState();
    return true;
  };
  const draw = (dx = 0, dy = 0, customPoints = null) => {
    const points = customPoints || selectionPoints();
    overlay.style.display = points.length ? "block" : "none";
    handleLayer.style.display = points.length ? "block" : "none";
    if (!points.length) return;
    const shown = points.map(point => ({x:point.x+dx,y:point.y+dy}));
    const outline = expandTextOutline(shown);
    overlay.setAttribute("viewBox", `0 0 ${window.innerWidth} ${window.innerHeight}`);
    const corners = outline.map(point => `${point.x},${point.y}`).join(" ");
    selectionPolygon.setAttribute("points", corners);
    moveBorder.setAttribute("d", "M" + corners + "Z");
    moveBorder.style.pointerEvents = movable && !textEditing ? "stroke" : "none";
    selectionPolygon.style.stroke = drag?.valid === false ? "#dc2626" : "#5046ec";
    const positions = [outline[0], midpoint(outline[0],outline[1]), outline[1], midpoint(outline[1],outline[2]),
      outline[2], midpoint(outline[2],outline[3]), outline[3], midpoint(outline[3],outline[0])];
    resizeNames.forEach((name, index) => {
      const button = handles.get(name);
      button.hidden = !resizable || textEditing;
      if (resizable && !textEditing) positionHandle(button, positions[index]);
    });
    const top = midpoint(outline[0], outline[1]);
    const down = {x:outline[3].x-outline[0].x, y:outline[3].y-outline[0].y};
    const length = Math.hypot(down.x, down.y) || 1;
    const outside = (edge, distance) => ({
      x: Math.max(10, Math.min(window.innerWidth-10, edge.x + distance*down.x/length)),
      y: Math.max(10, Math.min(window.innerHeight-10, edge.y + distance*down.y/length)),
    });
    let edge = top, rotate = outside(edge, -32);
    // Keep the shorter top stem when both handles still fit separately.
    if (((top.x-rotate.x)*down.x + (top.y-rotate.y)*down.y)/length < 18) {
      edge = midpoint(outline[3], outline[2]);
      rotate = outside(edge, 32);
    }
    const rotateButton = handles.get("rotate");
    rotateButton.hidden = !rotatable || textEditing;
    if (rotatable && !textEditing) {
      positionHandle(rotateButton, rotate);
      rotationStem.setAttribute("x1", edge.x);
      rotationStem.setAttribute("y1", edge.y);
      rotationStem.setAttribute("x2", rotate.x);
      rotationStem.setAttribute("y2", rotate.y);
      rotationStem.style.display = "block";
    } else rotationStem.style.display = "none";
  };
  const cancel = () => {
    if (pendingMovePick === null) movePreviewRule.style.cssText = "";
    drag = null;
    pendingNudge = null;
    draw();
  };
  const beginGesture = (action, handle, event, captureTarget) => {
    const points = selectionPoints();
    if (points.length !== 4) return;
    const style = getComputedStyle(target);
    const width = parseFloat(style.width);
    const height = parseFloat(style.height);
    const xLength = Math.hypot(points[1].x-points[0].x, points[1].y-points[0].y);
    const yLength = Math.hypot(points[3].x-points[0].x, points[3].y-points[0].y);
    const center = {x:(points[0].x+points[2].x)/2,y:(points[0].y+points[2].y)/2};
    drag = {action, handle, pointer:event.pointerId, x:event.clientX, y:event.clientY, dx:0, dy:0, ended:false,
      points, width, height, xLength, yLength, scale:previewScale(),
      ux:{x:(points[1].x-points[0].x)/(xLength||1),y:(points[1].y-points[0].y)/(xLength||1)},
      uy:{x:(points[3].x-points[0].x)/(yLength||1),y:(points[3].y-points[0].y)/(yLength||1)},
      baseAngle:rotationAngle, angle:rotationAngle, center,
      pointerAngle:Math.atan2(event.clientY-center.y,event.clientX-center.x), previewPoints:points, valid:true};
    if (action === "move") {
      drag.position = style.position;
      drag.left = parseFloat(style.left) || 0;
      drag.top = parseFloat(style.top) || 0;
      movePreviewRule.selectorText = `[data-workbench-marker="${CSS.escape(marker())}"]`;
    }
    captureTarget.setPointerCapture(event.pointerId);
  };
  const updateGesture = () => {
    if (!drag) return;
    if (drag.action === "move") {
      if (verified && movable && (movePreviewRule.style.length || Math.hypot(drag.dx, drag.dy) >= 3)) {
        const position = drag.position === "static" ? "position: relative !important;" : "";
        movePreviewRule.style.cssText = `${position}left: ${drag.left + drag.dx/drag.scale}px !important; top: ${drag.top + drag.dy/drag.scale}px !important;`;
        draw();
      }
      return;
    }
    if (drag.action === "resize") {
      const localX = (drag.dx*drag.ux.x+drag.dy*drag.ux.y)/drag.scale;
      const localY = (drag.dx*drag.uy.x+drag.dy*drag.uy.y)/drag.scale;
      const horizontal = drag.handle.includes("w") ? -1 : drag.handle.includes("e") ? 1 : 0;
      const vertical = drag.handle.includes("n") ? -1 : drag.handle.includes("s") ? 1 : 0;
      const width = drag.width + horizontal*localX;
      const height = drag.height + vertical*localY;
      drag.valid = width > 0 && height > 0 && Number.isFinite(width) && Number.isFinite(height);
      const left = horizontal === -1 ? localX*drag.scale : 0;
      const top = vertical === -1 ? localY*drag.scale : 0;
      const shownWidth = Math.max(1, drag.xLength + horizontal*localX*drag.scale);
      const shownHeight = Math.max(1, drag.yLength + vertical*localY*drag.scale);
      const p1 = {x:drag.points[0].x+left*drag.ux.x+top*drag.uy.x,
        y:drag.points[0].y+left*drag.ux.y+top*drag.uy.y};
      drag.previewPoints = [
        p1,
        {x:p1.x+drag.ux.x*shownWidth,y:p1.y+drag.ux.y*shownWidth},
        {x:p1.x+drag.ux.x*shownWidth+drag.uy.x*shownHeight,y:p1.y+drag.ux.y*shownWidth+drag.uy.y*shownHeight},
        {x:p1.x+drag.uy.x*shownHeight,y:p1.y+drag.uy.y*shownHeight},
      ];
      draw(0,0,drag.previewPoints);
      return;
    }
    const center = drag.center;
    const pointerAngle = Math.atan2(drag.y+drag.dy-center.y,drag.x+drag.dx-center.x);
    const rawDelta = pointerAngle-drag.pointerAngle;
    const delta = Math.atan2(Math.sin(rawDelta),Math.cos(rawDelta))*180/Math.PI;
    drag.angle = ((drag.baseAngle+delta)%360+360)%360;
    drag.previewPoints = drag.points.map(point=>rotatePoint(point,center,delta*Math.PI/180));
    draw(0,0,drag.previewPoints);
  };
  const finish = () => {
    if (!drag?.ended || !verified) return;
    const current = drag;
    const message = current.action === "move"
      ? {type:"move",marker:marker(),pick,dx:current.dx/current.scale,dy:current.dy/current.scale}
      : current.action === "resize"
        ? {type:"resize",marker:marker(),pick,handle:current.handle,dx:current.dx/current.scale,dy:current.dy/current.scale}
        : {type:"rotate",marker:marker(),pick,angle:current.angle};
    const localX = (current.dx*current.ux.x+current.dy*current.ux.y)/current.scale;
    const localY = (current.dx*current.uy.x+current.dy*current.uy.y)/current.scale;
    const horizontal = current.handle?.includes("w") ? -1 : current.handle?.includes("e") ? 1 : 0;
    const vertical = current.handle?.includes("n") ? -1 : current.handle?.includes("s") ? 1 : 0;
    const resizeChanged = Math.abs(horizontal*localX)>=0.0005 || Math.abs(vertical*localY)>=0.0005;
    const rotateDelta = Math.atan2(Math.sin((current.angle-current.baseAngle)*Math.PI/180),
      Math.cos((current.angle-current.baseAngle)*Math.PI/180));
    const shouldApply = current.action === "move" ? movable && Math.hypot(current.dx,current.dy)>=3
      : current.action === "resize" ? resizable && current.valid && resizeChanged && Math.hypot(current.dx,current.dy)>=3
        : rotatable && Math.abs(rotateDelta)>=0.00001 && Math.hypot(current.dx,current.dy)>=3;
    if (shouldApply && current.action === "move") {
      // Keep the dropped position painted until the draft accepts or rejects it.
      pendingMovePick = pick;
      drag = null;
      send(message.type, message);
      return;
    }
    cancel();
    if (!shouldApply) {
      if (current.action === "resize" && !current.valid) send("gesture-invalid", {message:"Resize needs positive width and height."});
      return;
    }
    movable = resizable = rotatable = false;
    send(message.type,message);
  };
  const reportSelection = () => send("selection", Object.assign({marker:marker(), pick,
    slide:Number(target.closest(".slide")?.dataset.workbenchSlide)}, inspectStyles(target)));
  const choose = (node, unmapped = false) => {
    cancel();
    if (pendingTextEdit && pendingTextEdit.marker !== node?.getAttribute?.("data-workbench-marker")) pendingTextEdit = null;
    if (pendingPictureReplace && !node) pendingPictureReplace = false;
    target = node;
    pick += 1;
    verified = movable = resizable = rotatable = false;
    draw();
    if (!node) { send("clear", {unmapped}); return; }
    reportSelection();
  };
  document.querySelectorAll("[data-workbench-marker]").forEach(node => { node.tabIndex = node.matches(".slide") ? -1 : 0; });
  document.addEventListener("compositionstart", e => {
    if (e.target === textEditInput) textComposing = true;
  });
  document.addEventListener("compositionend", e => {
    if (e.target !== textEditInput) return;
    textComposing = false;
    const finish = finishAfterComposition;
    if (finish) setTimeout(() => {
      if (textEditInput === e.target && finishAfterComposition === finish)
        endTextEdit(true, finish.nextMarker, finish.showDiff);
    }, 0);
  });
  document.addEventListener("input", e => {
    if (textEditInput?.contains(e.target)) { draw(); formatState(); }
  });
  document.addEventListener("focusout", e => {
    if (e.target === textEditInput && !textEditInput.contains(e.relatedTarget))
      endTextEdit(true, mark(e.relatedTarget)?.dataset.workbenchMarker || null);
  });
  document.addEventListener("selectionchange", () => { if (textEditing) formatState(); });
  document.addEventListener("paste", e => {
    if (!textEditInput?.contains(e.target)) return;
    e.preventDefault();
    const plain = e.clipboardData?.getData("text/plain");
    if (plain) document.execCommand("insertText", false, plain);
  });
  document.addEventListener("drop", e => { if (textEditInput?.contains(e.target)) e.preventDefault(); });
  document.addEventListener("focusin", e => {
    if (textEditInput?.contains(e.target)) return;
    const node = mark(e.target);
    if (node && node !== target) choose(node);
  });
  document.addEventListener("click", e => {
    if (textEditInput?.contains(e.target)) return;
    const node = mark(e.target, e);
    if (node && node !== target) choose(node);
  });
  document.addEventListener("dblclick", e => {
    const node = mark(e.target, e);
    if (!node || textEditInput?.contains(e.target)) return;
    const point = {x:e.clientX,y:e.clientY};
    e.preventDefault();
    e.stopPropagation();
    const markerValue = node.getAttribute("data-workbench-marker");
    if (node !== target) {
      pendingTextEdit = {marker:markerValue, pick:pick+1, point};
      pendingPictureReplace = true;
      choose(node);
      return;
    }
    if (!verified) {
      pendingTextEdit = {marker:markerValue, pick, point};
      pendingPictureReplace = true;
      return;
    }
    if (textEditable) beginTextEdit(point);
    else if (pictureEditable) send("picture-replace-request", {marker:marker(),pick});
  });
  document.addEventListener("pointerdown", e => {
    if (!e.isPrimary || e.button !== 0) return;
    if (textEditing) {
      if (textEditInput.contains(e.target)) return;
      if (textComposing || !endTextEdit(true, mark(e.target)?.dataset.workbenchMarker || null)) return;
    }
    const handle = e.target.closest?.("[data-workbench-handle]")?.dataset.workbenchHandle;
    const node = mark(e.target, e) || (handle ? target : null);
    if (!node) { choose(null, !e.target.matches("html,body,.slide")); return; }
    e.preventDefault();
    if (handle) e.target.closest("[data-workbench-handle]").focus({preventScroll:true});
    else node.focus({preventScroll: true});
    if (node !== target) choose(node);
    if (pendingMovePick !== null) return;
    const action = handle === "rotate" ? "rotate" : resizeNames.includes(handle) ? "resize" : "move";
    if (handle && (action === "resize" ? !resizable : !rotatable)) return;
    if (!handle && verified && !movable) return;
    const captureTarget = handle ? e.target.closest("[data-workbench-handle]") : node;
    beginGesture(action, handle, e, captureTarget);
  });
  document.addEventListener("pointermove", e => {
    if (!drag || drag.pointer !== e.pointerId || drag.ended) return;
    drag.dx = e.clientX - drag.x;
    drag.dy = e.clientY - drag.y;
    updateGesture();
  });
  document.addEventListener("pointerup", e => {
    if (!drag || drag.pointer !== e.pointerId) return;
    Object.assign(drag, {dx: e.clientX - drag.x, dy: e.clientY - drag.y, ended: true});
    updateGesture();
    finish();
  });
  document.addEventListener("lostpointercapture", () => { if (drag && !drag.ended) cancel(); });
  document.addEventListener("pointercancel", cancel);
  document.addEventListener("dragstart", e => e.preventDefault());
  window.addEventListener("blur", () => { cancel(); endTextEdit(true, null); });
  const nudge = step => {
    if (!verified || pendingMovePick !== null) { pendingNudge = step; return; }
    if (!movable) return;
    pendingMovePick = pick;
    send("move", {marker: marker(), pick, dx: step[0], dy: step[1]});
  };
  document.addEventListener("keydown", e => {
    if (!textEditing && !e.target.isContentEditable && !e.repeat && !e.isComposing && e.altKey && e.shiftKey && !e.ctrlKey && !e.metaKey) {
      const action = e.code === "KeyO" ? "open" : e.code === "KeyF" ? "reveal" : null;
      if (action) { e.preventDefault(); send("artifact-action-shortcut", {action}); return; }
    }
    if (textEditInput?.contains(e.target)) {
      if (e.isComposing || textComposing || e.keyCode === 229) return;
      const key = e.key.toLowerCase();
      if (textSubmitted && textEditInput.innerHTML === lastTextMarkup && (e.ctrlKey || e.metaKey) &&
          !e.altKey && ["z", "y"].includes(key)) {
        e.preventDefault();
        send("history", {action:key === "y" || e.shiftKey ? "redo" : "undo"});
      } else if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && ["b", "i"].includes(key)) {
        e.preventDefault();
        formatSelection(e.key.toLowerCase() === "b" ? "bold" : "italic");
      } else if (e.key === "Escape") {
        e.preventDefault();
        endTextEdit(false);
      } else if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        endTextEdit(true, marker(), true);
      }
      return;
    }
    const control = e.target.closest?.("[data-workbench-handle]");
    if (control && /^Arrow/.test(e.key)) {
      if (control.dataset.workbenchHandle === "rotate" && rotatable) {
        const delta = e.key === "ArrowRight" || e.key === "ArrowUp" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowDown" ? -1 : 0;
        if (delta) { e.preventDefault(); rotatable = false; send("rotate", {marker:marker(),pick,angle:((rotationAngle+delta)%360+360)%360}); }
        return;
      }
      const handle = control.dataset.workbenchHandle;
      if (resizeNames.includes(handle) && resizable) {
        const delta = {ArrowRight:[1,0],ArrowLeft:[-1,0],ArrowDown:[0,1],ArrowUp:[0,-1]}[e.key];
        if (delta) { e.preventDefault(); resizable = false; send("resize", {marker:marker(),pick,handle,dx:delta[0],dy:delta[1]}); }
        return;
      }
    }
    if (e.key === "Escape") {
      if (drag) cancel(); else choose(null);
      e.preventDefault();
      return;
    }
    const step = {ArrowRight:[1,0], ArrowLeft:[-1,0], ArrowUp:[0,-1], ArrowDown:[0,1]}[e.key];
    if (step && target && (!verified || movable) && !drag && !e.ctrlKey && !e.metaKey && !e.altKey) {
      e.preventDefault();
      nudge(step);
    }
  });
  window.addEventListener("message", e => {
    if (e.source !== window.parent || e.data?.channel !== channel) return;
    if (e.data.type === "move-applied" && e.data.fromRevision === renderRevision) {
      const node = document.querySelector('[data-workbench-marker="' + CSS.escape(e.data.marker) + '"]');
      if (!node) return;
      for (const name of ["position", "left", "top"]) {
        if (Object.hasOwn(e.data.styles, name)) node.style.setProperty(name, e.data.styles[name]);
      }
      renderRevision = e.data.revision;
      pendingMovePick = null;
      movePreviewRule.style.cssText = "";
      draw();
      if (target) { verified = false; reportSelection(); }
      return;
    }
    if (e.data.type === "move-rejected" && e.data.fromRevision === renderRevision && e.data.pick === pendingMovePick) {
      pendingMovePick = null;
      cancel();
      return;
    }
    if (e.data.type === "format-text" && e.data.pick === pick && textEditing) {
      if (e.data.command === "apply") endTextEdit(true, marker(), true);
      else formatSelection(e.data.command);
      return;
    }
    if (e.data.type === "cancel-text-edit") {
      if (textEditing) endTextEdit(false);
      pendingTextEdit = null;
      pendingPictureReplace = false;
      return;
    }
    if (e.data.type === "finish-text-edit" && e.data.pick === pick) {
      endTextEdit(true, null);
      return;
    }
    if (e.data.type === "show-slide") {
      if (target && Number(target.closest(".slide")?.dataset.workbenchSlide) !== e.data.index + 1) {
        if (!endTextEdit(true, null)) return;
        choose(null);
      }
      activate(e.data.index);
    } else if (e.data.type === "reselect") {
      const node = document.querySelector('[data-workbench-marker="' + CSS.escape(e.data.marker) + '"]');
      restoreFocusHandle = e.data.handle || null;
      if (node?.getClientRects().length) node.focus({preventScroll:true});
    } else if (e.data.type === "selection-result" && e.data.pick === pick) {
      verified = true;
      movable = e.data.movable;
      resizable = !!e.data.resizable;
      rotatable = !!e.data.rotatable;
      rotationAngle = Number.isFinite(e.data.angle) ? e.data.angle : 0;
      textEditable = !!e.data.textEditable;
      pictureEditable = !!e.data.pictureEditable;
      if (target) target.style.cursor = movable ? "move" : "default";
      if (drag) {
        if (drag.action === "move" ? movable : drag.action === "resize" ? resizable : rotatable) updateGesture();
        else cancel();
      } else draw();
      if (!drag && restoreFocusHandle) {
        const control = handles.get(restoreFocusHandle);
        restoreFocusHandle = null;
        if (control && !control.hidden) control.focus({preventScroll:true});
      }
      finish();
      if (pendingTextEdit?.marker === marker() && pendingTextEdit.pick === pick) {
        const point = pendingTextEdit.point;
        pendingTextEdit = null;
        if (textEditable) beginTextEdit(point);
        else if (pictureEditable && pendingPictureReplace) send("picture-replace-request", {marker:marker(),pick});
        pendingPictureReplace = false;
      }
      if (pendingNudge) { const step = pendingNudge; pendingNudge = null; nudge(step); }
    }
  });
  document.addEventListener("keydown", e => {
    if (e.defaultPrevented || e.altKey || !(e.ctrlKey || e.metaKey)) return;
    if (e.target.closest?.("input, textarea, select, [contenteditable]:not([contenteditable='false']), [role='textbox']")) return;
    const key = e.key.toLowerCase();
    const action = key === "z" ? (e.shiftKey ? "redo" : "undo") : key === "y" ? "redo" : null;
    if (!action) return;
    e.preventDefault();
    send("history", {action});
  });
"""


def _injected_script(nonce: str, chart_projections: dict[str, dict[str, Any]], revision: int) -> str:
    # Keep this script self-contained: it is the only executable code allowed
    # in the Preview frame, and it communicates through postMessage only.
    chart_projection_json = (
        json.dumps(chart_projections, ensure_ascii=False, separators=(",", ":"))
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
    return f"""<script nonce=\"{nonce}\">
(() => {{
  const channel = "officecli-workbench-preview";
  let renderRevision = {revision};
  const send = (type, data) => window.parent.postMessage(Object.assign({{channel, type, renderRevision}}, data || {{}}), "*");
  const chartProjections = {chart_projection_json};
  const inspectedProperties = new Set([
    "font-family", "font-size", "color", "font-weight", "font-style", "text-align", "font", "all",
    "background", "background-color", "background-image", "border", "border-color", "border-width",
    "border-top", "border-right", "border-bottom", "border-left", "border-top-color", "border-right-color",
    "border-bottom-color", "border-left-color", "border-top-width", "border-right-width", "border-bottom-width",
    "border-left-width", "border-top-style", "border-right-style", "border-bottom-style", "border-left-style",
    "border-radius", "opacity", "object-fit",
  ]);
  const inspectStyles = (target) => {{
    const styles = {{}};
    const computed = getComputedStyle(target);
    if (target.matches(".slide")) {{
      return {{styles: {{"background-color": computed.backgroundColor, "background-image": computed.backgroundImage}}}};
    }}
    [
      "font-family", "font-size", "color", "font-weight", "font-style", "text-align", "display",
      "background-color", "background-image", "border-color", "border-width", "opacity", "object-fit",
      "border-radius", "position", "left", "top", "width", "height", "transform", "transform-origin", "box-sizing",
      "border-top-color", "border-right-color", "border-bottom-color", "border-left-color",
      "border-top-width", "border-right-width", "border-bottom-width", "border-left-width",
      "padding-left", "padding-right", "padding-top", "padding-bottom", "margin-left", "margin-top",
      "border-top-style", "border-right-style", "border-bottom-style", "border-left-style",
    ].forEach((name) => {{
      styles[name] = computed.getPropertyValue(name);
    }});
    const sources = [];
    let rulesComplete = true;
    const collectDeclarations = (style, selector, scope) => {{
      for (let index = 0; index < style.length; index += 1) {{
        const property = style.item(index).toLowerCase();
        if (!inspectedProperties.has(property)) continue;
        sources.push({{
          property,
          value: style.getPropertyValue(property),
          important: style.getPropertyPriority(property) === "important",
          selector,
          scope,
        }});
        if (sources.length >= 200) {{ rulesComplete = false; return; }}
      }}
    }};
    const visitRules = (rules, element, scope) => {{
      for (const rule of rules) {{
        if (rule.selectorText && rule.style) {{
          try {{
            if (element.matches(rule.selectorText)) collectDeclarations(rule.style, rule.selectorText, scope);
          }} catch (_) {{ rulesComplete = false; }}
        }} else if (rule.cssRules) {{
          let active = true;
          if (rule.conditionText) {{
            if (rule.constructor.name === "CSSMediaRule") active = matchMedia(rule.conditionText).matches;
            else if (rule.constructor.name === "CSSSupportsRule") active = CSS.supports(rule.conditionText);
            else {{ rulesComplete = false; active = false; }}
          }} else if (!new Set(["CSSMediaRule", "CSSSupportsRule"]).has(rule.constructor.name)) {{
            rulesComplete = false;
            active = false;
          }}
          if (active) visitRules(rule.cssRules, element, scope);
        }} else rulesComplete = false;
      }}
    }};
    for (let element = target, scope = "element"; element; element = element.parentElement, scope = "ancestor") {{
      collectDeclarations(element.style, "element.style", scope);
      for (const sheet of document.styleSheets) {{
        if (sheet.ownerNode === selectionStyle || sheet.ownerNode === shapeProjectionStyle) continue;
        try {{ if (sheet.cssRules) visitRules(sheet.cssRules, element, scope); }}
        catch (_) {{ rulesComplete = false; }}
      }}
    }}
    return {{text: target.textContent || "", styles, inline_text_children: inlineTextChildren(target), matched_styles: {{rules_complete: rulesComplete, sources}}}};
  }};
  const slides = Array.from(document.querySelectorAll(".slide"));
  const shapeProjectionStyle = document.createElement("style");
  shapeProjectionStyle.nonce = "{nonce}";
  shapeProjectionStyle.textContent = [
    '[data-workbench-preview-shape="ellipse"] {{ border-radius: 50% !important; }}',
    '[data-workbench-preview-shape="roundRect"] {{ border-radius: var(--workbench-roundrect-radius) !important; }}',
  ].join("\\n");
  document.head.appendChild(shapeProjectionStyle);
  const renderShapeProjections = () => document.querySelectorAll("[data-pptx-shape-geometry]").forEach((shape) => {{
    const geometry = shape.getAttribute("data-pptx-shape-geometry");
    delete shape.dataset.workbenchPreviewShape;
    if (geometry === "ellipse") {{
      shape.dataset.workbenchPreviewShape = "ellipse";
      return;
    }}
    if (geometry !== "roundRect") return;
    const currentStyle = getComputedStyle(shape);
    const currentRadius = currentStyle.borderRadius;
    if (!/^0(?:\\.0+)?(?:px|pt)?$/.test(currentRadius)) return;
    const width = parseFloat(currentStyle.width);
    const height = parseFloat(currentStyle.height);
    const radius = Math.max(0, Math.min(width || 0, height || 0) * 0.16667);
    shape.style.setProperty("--workbench-roundrect-radius", `${{radius}}px`);
    shape.dataset.workbenchPreviewShape = "roundRect";
  }});
  const svgElement = (name, attributes) => {{
    const element = document.createElementNS("http://www.w3.org/2000/svg", name);
    Object.entries(attributes || {{}}).forEach(([key, value]) => element.setAttribute(key, String(value)));
    return element;
  }};
  const renderChartProjection = (chart) => {{
    const spec = chartProjections[chart.getAttribute("data-workbench-marker")];
    if (!spec || !Array.isArray(spec.categories) || !Array.isArray(spec.series)) return;
    const width = parseFloat(getComputedStyle(chart).width) || 760;
    const boxHeight = parseFloat(getComputedStyle(chart).height) || 480;
    const hasAxisTitles = spec.category_axis_title || spec.value_axis_title;
    const left = Math.min(132, Math.max(54, width * 0.2));
    const right = width - 12;
    const top = hasAxisTitles ? 76 : 64;
    // Fit the full table into a short chart using the SVG's uniform scale.
    const height = Math.max(boxHeight, top + 15 * spec.series.length + 8);
    const rowHeight = Math.min(30, (height - top - 8) / spec.series.length);
    const columnWidth = Math.max(1, (right - left) / Math.max(1, spec.categories.length));
    const svg = svgElement("svg", {{
      class: "workbench-chart-projection",
      "aria-label": `${{spec.type}} chart semantic projection: ${{spec.categories.length}} categories, ${{spec.series.length}} series`,
      role: "table",
      viewBox: `0 0 ${{width}} ${{height}}`,
      preserveAspectRatio: "xMinYMin meet",
    }});
    svg.style.cssText = "display:block;width:100%;height:100%;pointer-events:none;overflow:hidden;background:#fff";
    const title = svgElement("text", {{x: 10, y: 18, fill: "#0f172a", "font-family": "Segoe UI, Microsoft YaHei, sans-serif", "font-size": Math.max(11, Math.min(16, height * 0.04)), "font-weight": 700}});
    title.textContent = String(spec.title || "Untitled chart");
    svg.appendChild(title);
    const summary = svgElement("text", {{x: 10, y: 35, fill: "#475569", "font-family": "Segoe UI, Microsoft YaHei, sans-serif", "font-size": 10}});
    const hole = spec.hole_size == null ? "" : ` · Hole: ${{spec.hole_size}}%`;
    summary.textContent = `${{String(spec.type).toUpperCase()}} · Legend: ${{spec.legend}} · Labels: ${{spec.labels}} · Number format: ${{spec.value_axis_number_format}}${{hole}}`;
    svg.appendChild(summary);
    if (hasAxisTitles) {{
      const axes = svgElement("text", {{x: 10, y: 47, fill: "#64748b", "font-family": "Segoe UI, Microsoft YaHei, sans-serif", "font-size": 9}});
      axes.textContent = `Axes: ${{spec.category_axis_title || "—"}} / ${{spec.value_axis_title || "—"}}`;
      svg.appendChild(axes);
    }}
    const clips = svgElement("defs", {{}});
    svg.appendChild(clips);
    const columnClip = (key, x, cellWidth) => {{
      const id = chart.dataset.workbenchMarker + "-column-" + key;
      const clip = svgElement("clipPath", {{id}});
      clip.appendChild(svgElement("path", {{d: `M${{x}} 0h${{Math.max(0, cellWidth)}}v${{height}}H${{x}}z`}}));
      clips.appendChild(clip);
      return `url(#${{id}})`;
    }};
    const nameClip = columnClip("series", 20, left - 22);
    const columnClips = spec.categories.map((_, i) => columnClip(i, left + i * columnWidth + 1, columnWidth - 2));
    spec.categories.forEach((category, index) => {{
      const x = left + columnWidth * (index + 0.5);
      const header = svgElement("text", {{x, y: top - 8, "text-anchor": "middle", fill: "#334155", "font-family": "Segoe UI, Microsoft YaHei, sans-serif", "font-size": Math.max(6, Math.min(11, columnWidth * 0.2)), "clip-path": columnClips[index]}});
      header.textContent = String(category);
      const tip = svgElement("title", {{}}); tip.textContent = `Category ${{index + 1}}: ${{category}}`; header.appendChild(tip);
      svg.appendChild(header);
      svg.appendChild(svgElement("line", {{x1: left + columnWidth * index, y1: top, x2: left + columnWidth * index, y2: height - 6, stroke: "#e2e8f0", "stroke-width": 0.7}}));
    }});
    spec.series.forEach((series, rowIndex) => {{
      const y = top + rowIndex * rowHeight;
      const color = /^#[0-9a-f]{{6}}$/i.test(String(series.color || "")) ? String(series.color) : "#64748b";
      svg.appendChild(svgElement("rect", {{x: 8, y: y + 1, width: 8, height: 8, fill: color}}));
      const name = svgElement("text", {{x: 21, y: y + 9, fill: "#334155", "font-family": "Segoe UI, Microsoft YaHei, sans-serif", "font-size": 9, "clip-path": nameClip}});
      name.textContent = String(series.name);
      const seriesTip = svgElement("title", {{}}); seriesTip.textContent = `Series ${{rowIndex + 1}}: ${{series.name}}, color ${{series.color}}`; name.appendChild(seriesTip);
      svg.appendChild(name);
      series.values.forEach((value, categoryIndex) => {{
        const x = left + columnWidth * (categoryIndex + 0.5);
        const cell = svgElement("text", {{x, y: y + 9, "text-anchor": "middle", fill: "#0f172a", "font-family": "Segoe UI, Microsoft YaHei, sans-serif", "font-size": Math.max(6, Math.min(11, columnWidth * 0.2)), "clip-path": columnClips[categoryIndex]}});
        cell.textContent = String(value);
        const valueTip = svgElement("title", {{}}); valueTip.textContent = `${{series.name}} · ${{spec.categories[categoryIndex]}}: ${{value}}`; cell.appendChild(valueTip);
        svg.appendChild(cell);
      }});
      svg.appendChild(svgElement("line", {{x1: 6, y1: y + rowHeight, x2: right, y2: y + rowHeight, stroke: "#cbd5e1", "stroke-width": 0.7}}));
    }});
    chart.replaceChildren(svg, chart.querySelector("script[data-pptx-chart-spec]"));
  }};
  const renderChartProjections = () => document.querySelectorAll("[data-pptx-chart]").forEach(renderChartProjection);
  const initial = Math.max(0, slides.findIndex((slide) => slide.classList.contains("active")));
  let activeSlide = initial;
  const showSlide = {SHOW_SLIDE_JS};
  const activate = (index) => {{
    const selected = Math.max(0, Math.min(Number(index) || 0, slides.length - 1));
    activeSlide = selected;
    showSlide(selected);
    slides.forEach((slide, i) => {{
      slide.dataset.workbenchSlideState = i === selected ? "current" : "hidden";
    }});
    send("slide", {{index: selected + 1, ...fit()}});
  }};
  const fit = () => {{
    const slide = slides[activeSlide];
    if (!slide) return;
    const width = parseFloat(getComputedStyle(slide).width) || 1920;
    const height = parseFloat(getComputedStyle(slide).height) || 1080;
    const scale = Math.min(window.innerWidth / width, window.innerHeight / height);
    document.documentElement.style.width = width + "px";
    document.documentElement.style.height = height + "px";
    document.body.style.width = width + "px";
    document.body.style.height = height + "px";
    document.body.style.transformOrigin = "0 0";
    document.body.style.transform = `scale(${{Math.max(0.01, scale)}})`;
    return {{width, height}};
  }};
  {_CANVAS_INPUT}
  slides.forEach((slide, index) => {{ slide.dataset.workbenchSlide = String(index + 1); }});
  renderChartProjections();
  renderShapeProjections();
  window.addEventListener("resize", () => {{ fit(); cancel(); }});
  activate(initial);
  send("ready", {{slideCount: slides.length, currentSlide: initial + 1}});
}})();
</script>"""


def build_preview(
    text: str,
    *,
    asset_root: Path,
    resource_base_url: str,
    preview_origin: str,
    revision: int = 0,
) -> PreviewProduct:
    """Instrument one draft in memory and return the isolated Preview product."""
    parser = _SourceParser(text)
    try:
        parser.feed(text)
        parser.close()
    except Exception:
        parser.repaired = True
    parser.finish()

    blocked_resources: list[dict[str, str]] = []
    replacements: list[tuple[int, int, str]] = []
    source_map: dict[str, dict[str, Any]] = {}
    chart_projections: dict[str, dict[str, Any]] = {}
    table_cells = _table_cell_metadata(text, parser.events, parser_repaired=parser.repaired)
    marker_count = 0
    for event_index, event in enumerate(parser.events):
        sanitized = _sanitize_start_tag(
            event,
            asset_root=asset_root,
            base_url=resource_base_url,
            blocked=blocked_resources,
        )
        kind = _kind_for(event)
        if event.tag == "base":
            replacements.append((event.start, event.end, "<!-- workbench blocked candidate base -->"))
            continue
        if event.tag == "meta" and (event.attrs.get("http-equiv") or "").lower() == "refresh":
            replacements.append((event.start, event.end, "<!-- workbench blocked candidate refresh -->"))
            continue
        if kind is None:
            if sanitized != event.raw:
                replacements.append((event.start, event.end, sanitized))
            continue
        if kind == "slide-background":
            marker = f"wb-slide-{event.slide}"
        else:
            marker = f"wb-{marker_count}"
            marker_count += 1
        status = "unmapped" if parser.repaired else "mapped"
        reason = "parser_repaired_candidate" if parser.repaired else None
        # ``HTMLParser.getpos`` points at the most recent callback, so derive
        # the stable source line/column from the collected character offset.
        line_number = text.count("\n", 0, event.start) + 1
        last_newline = text.rfind("\n", 0, event.start)
        column_number = event.start if last_newline < 0 else event.start - last_newline - 1
        entry = PreviewMapEntry(
            marker=marker,
            kind=kind,
            tag=event.tag,
            slide=event.slide,
            source_start=None if parser.repaired else event.start,
            source_end=None if parser.repaired else event.end,
            editor_start=None if parser.repaired else _editor_offset(text[:event.start]),
            editor_end=None if parser.repaired else _editor_offset(text[:event.end]),
            line=None if parser.repaired else line_number,
            column=None if parser.repaired else column_number,
            status=status,
            reason=reason,
        ).as_dict()
        inner_start = event.end
        inner_end = event.end_start
        inner = text[inner_start:inner_end] if inner_end is not None else ""
        editable_text = (
            kind in {"text", "table-cell"}
            and not parser.repaired
            and not event.self_closing
            and not event.has_element_child
            and not event.has_comment
            and inner_end is not None
            and "<" not in inner
        )
        rich_text = kind == "text" and event.inline_text_only and not parser.repaired and inner_end is not None
        entry.update(
            {
                "rich_text_editable": rich_text,
                "text_start": inner_start if editable_text else None,
                "text_end": inner_end if editable_text else None,
                "text_value": unescape(inner) if editable_text else None,
                "text_editable": editable_text,
                "text_reason": None
                if editable_text
                else (
                    "parser_repaired_candidate"
                    if parser.repaired
                    else "text_leaf_required"
                    if kind == "text"
                    else "not_text"
                ),
                "attributes": dict(event.attrs),
                "attribute_ranges": dict(event.attr_ranges),
            }
        )
        if kind == "table-cell":
            entry["table_cell"] = table_cells.get(
                event_index,
                {
                    "ownership": "unknown",
                    "read_only_reason": "The selected cell has no reliable table-grid mapping.",
                },
            )
        elif kind == "chart":
            chart_info, projection = _chart_info(
                text,
                parser.events,
                event_index,
                parser_repaired=parser.repaired,
            )
            entry["chart_spec"] = chart_info
            if projection is not None:
                chart_projections[marker] = projection
        source_map[marker] = entry
        rich_owner = rich_text and event.tag not in SUPPORTED_INLINE_ELEMENTS
        replacements.append((event.start, event.end, _insert_marker(sanitized, marker, rich_owner=rich_owner)))

    for start, end in parser.style_data:
        value = _sanitize_css(
            text[start:end],
            asset_root=asset_root,
            base_url=resource_base_url,
            blocked=blocked_resources,
        )
        if value != text[start:end]:
            replacements.append((start, end, value))

    nonce = quote(f"preview-{marker_count}-{len(text)}", safe="")
    csp = (
        "default-src 'none'; "
        "base-uri 'none'; "
        f"style-src 'unsafe-inline' {preview_origin}; "
        f"img-src data: blob: {preview_origin}; "
        f"font-src data: {preview_origin}; "
        f"media-src data: {preview_origin}; "
        f"script-src 'nonce-{nonce}'; connect-src 'none'; "
        "frame-src 'none'; child-src 'none'; object-src 'none'; form-action 'none'; "
        "navigate-to 'none'"
    )
    prefix = (
        '<meta name="workbench-preview" content="16:9">'
        f'<meta http-equiv="Content-Security-Policy" content="{escape(csp, quote=True)}">'
        '<style data-workbench-style="ephemeral">html,body{margin:0;overflow:hidden;}</style>'
    )
    script = _injected_script(nonce, chart_projections, revision)
    insertions: dict[int, list[str]] = {}
    if parser.head_end is not None:
        insertions.setdefault(parser.head_end, []).append(prefix)
    else:
        insertions.setdefault(0, []).append(prefix)
    if parser.body_end is not None:
        insertions.setdefault(parser.body_end, []).append(script)
    else:
        insertions.setdefault(len(text), []).append(script)

    pieces: list[str] = []
    replacement_by_start = {start: (end, value) for start, end, value in replacements}
    index = 0
    while index < len(text):
        if index in insertions:
            pieces.extend(insertions[index])
        replacement = replacement_by_start.get(index)
        if replacement is not None:
            end, value = replacement
            pieces.append(value)
            index = end
            continue
        pieces.append(text[index])
        index += 1
    if len(text) in insertions:
        pieces.extend(insertions[len(text)])
    rendered = "".join(pieces)

    slides: list[dict[str, Any]] = []
    for index in range(parser.slide_count):
        slides.append({"index": index + 1, "label": f"Slide {index + 1}", "thumbnail": "ephemeral"})
    return PreviewProduct(
        html=rendered,
        source_map=source_map,
        slide_count=parser.slide_count,
        slides=tuple(slides),
        blocked_resources=tuple(blocked_resources),
        parser_repaired=parser.repaired,
    )


def resource_content_type(path: Path) -> str:
    if path.suffix.lower() not in _LOCAL_RESOURCE_SUFFIXES:
        return "application/octet-stream"
    content_type, _ = mimetypes.guess_type(path.name)
    return content_type or "application/octet-stream"


__all__ = ["PreviewProduct", "build_preview", "resource_content_type"]
