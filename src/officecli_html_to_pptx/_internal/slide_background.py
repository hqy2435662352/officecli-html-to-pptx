"""The native two-stop slide gradient shared by Check, the editor and the compiler."""

from dataclasses import dataclass
import math
import re

import tinycss2
from tinycss2.color3 import parse_color


def opaque_hex(value):
    if not isinstance(value, str) and not hasattr(value, "type"):
        return None
    color = parse_color(value)
    if not color or color == "currentColor" or color.alpha != 1:
        return None
    return "#" + "".join(f"{round(min(1, max(0, channel)) * 255):02x}" for channel in color[:3])


@dataclass(frozen=True)
class LinearBackground:
    start: str
    end: str
    angle: float

def linear_background(value):
    if not isinstance(value, str) or "linear-gradient" not in value.lower():
        return None
    tokens = [t for t in tinycss2.parse_component_value_list(value, skip_comments=True) if t.type != "whitespace"]
    if len(tokens) != 1 or tokens[0].type != "function" or tokens[0].lower_name != "linear-gradient":
        return None
    parts = [[]]
    for t in tokens[0].arguments:
        if t.type == "literal" and t.value == ",":
            parts.append([])
        elif t.type != "whitespace":
            parts[-1].append(t)
    angle = 180
    if len(parts) == 3:
        direction = parts.pop(0)
        if len(direction) == 1 and direction[0].type == "dimension" and direction[0].lower_unit == "deg":
            angle = direction[0].value
        else:
            side = tuple(t.lower_value for t in direction if t.type == "ident")
            angle = {("to", "top"): 0, ("to", "right"): 90, ("to", "bottom"): 180,
                     ("to", "left"): 270}.get(side) if len(direction) == 2 else None
    if len(parts) != 2 or angle is None or not math.isfinite(angle):
        return None
    colors = []
    for stop, endpoint in zip(parts, (0, 100)):
        if len(stop) == 2 and stop[1].type == "percentage" and stop[1].value == endpoint:
            stop = stop[:1]
        color = opaque_hex(stop[0]) if len(stop) == 1 else None
        if color is None:
            return None
        colors.append(color)
    return LinearBackground(*colors, angle % 360)


def css_value(value):
    return re.sub(r"\s*!\s*important\s*$", "", value, flags=re.I).strip()
