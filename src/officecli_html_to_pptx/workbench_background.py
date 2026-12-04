"""Edit the fill of one mapped slide in the current HTML draft."""

from html import escape, unescape
import math
import re

import tinycss2

from ._internal.slide_background import linear_background, opaque_hex
from .workbench_inspector import _event_for


def inspect_page_background(computed):
    styles = computed.get("styles", {}) if isinstance(computed, dict) else {}
    image = styles.get("background-image", "none") if isinstance(styles, dict) else "none"
    gradient = linear_background(image)
    base = opaque_hex(styles.get("background-color") or "transparent") if isinstance(styles, dict) else None
    color = base or (gradient.start if gradient else "#ffffff")
    return {"mode": "linear" if gradient else "solid" if image == "none" else "other",
            "color": color, "start": gradient.start if gradient else color,
            "end": gradient.end if gradient else "#ffffff", "angle": gradient.angle if gradient else 135}


def apply_page_background(text, selection, intent):
    event, repaired = _event_for(text, selection)
    if repaired or not event or "slide" not in (event.attrs.get("class") or "").split():
        raise ValueError("无法定位这一页的背景，请刷新预览后重试。")

    def color(key):
        value = intent.get(key)
        if not isinstance(value, str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise ValueError("请选择有效的背景颜色。")
        return value.lower()

    mode = intent.get("mode")
    if mode == "solid":
        fill = f"background: {color('color')} !important;"
    elif mode == "linear":
        start, end = color("start"), color("end")
        angle = intent.get("angle")
        if type(angle) not in (int, float) or not 0 <= angle <= 360 or not math.isfinite(angle):
            raise ValueError("渐变角度须在 0 到 360 度之间。")
        fill = f"background: {start} !important; background-image: linear-gradient({angle:g}deg, {start}, {end}) !important;"
    else:
        raise ValueError("请选择纯色或双色线性渐变。")

    before = event.raw
    if "style" in event.attrs:
        bounds = event.attr_ranges.get("style")
        if not bounds or unescape(text[slice(*bounds)]) != event.attrs["style"]:
            raise ValueError("无法安全定位页面的 style 属性。")
        declarations = tinycss2.parse_declaration_list(event.attrs["style"])
        if any(d.type == "error" for d in declarations):
            raise ValueError("页面的内联样式有语法错误，请先检查该页源码。")
        rest = tinycss2.serialize([d for d in declarations if d.type != "declaration" or
                                   d.lower_name not in {"background", "background-image", "background-color"}]).strip()
        new_style = escape((rest + " " if rest else "") + fill, quote=True)
        left, right = (offset - event.start for offset in bounds)
        if before[left - 1] not in "'\"":
            new_style = '"' + new_style + '"'
        after = before[:left] + new_style + before[right:]
    else:
        closing = before.rindex("/>" if event.self_closing else ">")
        after = before[:closing] + f' style="{fill}"' + before[closing:]
    return {"text": text[:event.start] + after + text[event.end:], "before": before, "after": after,
            "diff": f"-{before}\n+{after}", "property": "页面背景", "local_override": True}
