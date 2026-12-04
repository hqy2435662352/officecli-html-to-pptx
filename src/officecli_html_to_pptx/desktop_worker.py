"""Private stdio adapter between the native Qt canvas and the existing HTML engine."""

from __future__ import annotations

from collections import defaultdict
from html import unescape
import json
import sys

import cssselect2
from lxml import etree, html

from .workbench import SourcePatch, WorkbenchDocument, WorkbenchError, WorkbenchSession
from .workbench_inspector import _simple_text_leaf, apply_text_patch
from .workbench_move import apply_move, inspect_move
from .workbench_preview import _SourceParser
from .workbench_structure import _rule_declarations, _slide_size, _style_rules


_INHERITED = {"color", "font-family", "font-size", "font-style", "font-weight", "text-align", "visibility"}


def _paint_styles(node, matcher):
    styles = {}
    for ancestor in (*node.ancestors, node):
        styles = {key: value for key, value in styles.items() if key in _INHERITED}
        important = {}
        groups = [declarations for _, _, pseudo, declarations in matcher.match(ancestor) if not pseudo]
        groups.append(_rule_declarations(ancestor.etree_element.get("style", "")))
        for group in groups:
            for name, value, priority in group:
                (important if priority else styles)[name] = value
        styles.update(important)
    return styles


def project_canvas(document):
    text = document.text
    parsed = _SourceParser(text)
    try:
        parsed.feed(text)
        parsed.close()
    except (AssertionError, ValueError):
        parsed.repaired = True
    parsed.finish()
    if not parsed.slide_count:
        return [], {}
    author = html.document_fromstring(text)
    root = cssselect2.ElementWrapper.from_html_root(author)
    slide_nodes = [node for node in root.iter_subtree() if "slide" in node.classes]
    slide_events = [i for i, event in enumerate(parsed.events) if "slide" in (event.attrs.get("class") or "").split()]
    children = defaultdict(list)
    for event in parsed.events:
        children[event.parent_index].append(event)
    matcher = cssselect2.Matcher()
    try:
        for _, selectors, content in _style_rules(author):
            declarations = tuple(_rule_declarations(content))
            for selector in selectors:
                matcher.add_selector(selector, declarations)
    except ValueError as exc:
        return [{"reason": str(exc), "objects": []} for _ in slide_events], {}

    slides, editable = [], {}
    for index, parent in enumerate(slide_events):
        slide = {"objects": [], "omitted": 0}
        slides.append(slide)
        if parsed.repaired or len(slide_nodes) != len(slide_events):
            slide["reason"] = "HTML 结构需要修复，无法可靠定位源码。"
            continue
        container = slide_nodes[index]
        nodes = list(container.iter_children())
        events = children[parent]
        if len(nodes) != len(events) or any(
            node.local_name != event.tag or node.etree_element.get("id") != event.attrs.get("id")
            for node, event in zip(nodes, events)
        ):
            slide["reason"] = "页面对象与源码不一致。"
            continue
        try:
            slide["width"], slide["height"] = _slide_size(author, container.etree_element)
            styles = _paint_styles(container, matcher)
            slide["background"] = styles.get("background-color", styles.get("background", "white"))
        except ValueError as exc:
            slide["reason"] = str(exc)
            continue
        for node, event in zip(nodes, events):
            if event.tag in {"script", "style", "link", "template"}:
                continue
            if not _simple_text_leaf(text, event):
                slide["omitted"] += 1
                continue
            selection = {"kind": "text", "status": "mapped", "source_start": event.start, "source_end": event.end}
            geometry = inspect_move(text, selection)
            if not geometry["editable"]:
                slide["omitted"] += 1
                continue
            styles = _paint_styles(node, matcher)
            if styles.get("display") == "none" or styles.get("visibility") == "hidden":
                continue
            marker = f"{index + 1}/{node.index + 1}"
            slide["objects"].append({
                "marker": marker, "text": unescape(text[event.end:event.end_start]), "tag": event.tag,
                **{key: geometry[key] for key in ("left", "top", "width", "height", "angle")},
                "style": {key: styles[key] for key in _INHERITED if key in styles},
            })
            editable[marker] = selection
    return slides, editable


class DesktopWorker:
    def __init__(self):
        self.document = None
        self.slides = []
        self.editable = {}
        self.projected_sha = None

    def state(self):
        doc = self.document
        if doc is None:
            return {}
        state = doc.snapshot(include_text=False)
        if doc.draft_sha256 != self.projected_sha:
            self.slides, self.editable = project_canvas(doc)
            self.projected_sha = doc.draft_sha256
        return {
            **{key: state[key] for key in ("source_path", "source_sha256", "draft_sha256", "draft_revision", "state")},
            "slides": self.slides, "recovery": doc.recovery_summary(),
        }

    def execute(self, request):
        action = request["action"]
        if action == "open":
            candidate = WorkbenchDocument.open(request["path"], recovery_root=request["recovery_root"])
            slides, editable = project_canvas(candidate)
            self.document, self.slides, self.editable = candidate, slides, editable
            self.projected_sha = candidate.draft_sha256
            return {}

        doc = self.document
        if doc is None:
            raise ValueError("请先打开 HTML 文件。")
        revision, sha = request["draft_revision"], request["draft_sha256"]
        if (revision, sha, request["source_sha256"]) != (doc.draft_revision, doc.draft_sha256, doc.source_sha256):
            raise ValueError("请求对应的草稿版本已过期。")
        if action in {"move", "text"}:
            selection = self.editable.get(request["marker"])
            if selection is None:
                raise ValueError("当前草稿中无法定位所选对象。")
            if action == "move":
                patch = apply_move(doc.text, selection, request)
            else:
                patch = apply_text_patch(doc.text, selection, {"kind": "text", "value": request["value"]}, None)
            doc.set_draft(patch["text"], expected_revision=revision, expected_sha256=sha, require_current_disk=True)
        elif action == "restore":
            doc.restore_recovery(expected_revision=revision, expected_sha256=sha)
        elif action == "save":
            result = doc.save(SourcePatch(doc.source_sha256, doc.text, revision, sha))
            if result["outcome"] != "SAVED":
                raise ValueError("磁盘上的 HTML 已更改。已保留草稿，可另存副本。")
        elif action == "keep":
            state = doc.snapshot(include_text=False)
            if state["disk_sha256"] != doc.source_sha256 or not doc.recovery_summary()["available"]:
                raise ValueError("磁盘上的 HTML 已更改，或恢复记录不可用。请先另存草稿副本。")
        elif action == "copy":
            return {"text": doc.text}
        elif action == "export":
            if sha != doc.source_sha256:
                raise ValueError("请先保存当前草稿。")
            checked = doc.check()
            if checked["status"] != "PASS":
                raise ValueError(_diagnostics(checked))
            output = doc.source_path.parent / ".officecli-workbench"
            output.mkdir(exist_ok=True)
            result = WorkbenchSession(doc, output).build_revision()
            if result.get("stale") or not result.get("artifact_pair_complete"):
                raise ValueError(_diagnostics(result))
            return {key: result[key] for key in ("target_pptx", "target_evidence", "status")}
        else:
            raise ValueError(f"未知操作 {action!r}")
        return {}


def _diagnostics(result):
    messages = [item["message"] for item in result.get("diagnostics", []) if item.get("message")]
    return "\n".join(messages) or result.get("status", "导出失败。")


def main():
    worker = DesktopWorker()
    for line in sys.stdin.buffer:
        try:
            request = json.loads(line)
            result = worker.execute(request)
            response = {"ok": True, "result": result, "document": worker.state()}
        except (WorkbenchError, ValueError, KeyError, OSError, TypeError, etree.ParserError) as exc:
            response = {"ok": False, "error": str(exc), "document": worker.state()}
        sys.stdout.buffer.write(json.dumps(response, ensure_ascii=False).encode("utf-8") + b"\n")
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
