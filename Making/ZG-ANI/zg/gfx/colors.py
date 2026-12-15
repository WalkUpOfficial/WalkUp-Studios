"""颜色工具：把 PBR.json 里的颜色名/十六进制串转成线性空间 RGB。"""

from __future__ import annotations

import re

NAMED = {
    "white": (1.0, 1.0, 1.0),
    "black": (0.0, 0.0, 0.0),
    "gray": (0.5, 0.5, 0.5),
    "grey": (0.5, 0.5, 0.5),
    "lightgray": (0.83, 0.83, 0.83),
    "lightblue": (0.68, 0.85, 0.90),
    "skyblue": (0.53, 0.81, 0.92),
    "deepskyblue": (0.0, 0.75, 1.0),
    "lightcyan": (0.88, 1.0, 1.0),
    "aliceblue": (0.94, 0.97, 1.0),
    "gold": (1.0, 0.84, 0.0),
    "orange": (1.0, 0.65, 0.0),
    "red": (1.0, 0.0, 0.0),
    "white smoke": (0.96, 0.96, 0.96),
}

RGB_RE = re.compile(r"rgba?\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)", re.I)


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def parse_color(value, default=(0.7, 0.8, 0.9)) -> tuple[float, float, float]:
    """支持 "lightblue" / "#88ccee" / "rgb(120,180,220)" / [0.5,0.6,0.7]。返回线性 RGB。"""
    try:
        if isinstance(value, (list, tuple)) and len(value) >= 3:
            return tuple(float(v) for v in value[:3])  # type: ignore[return-value]
        if not isinstance(value, str):
            return default
        text = value.strip().lower()
        if text.startswith("#"):
            hexs = text[1:]
            if len(hexs) == 3:
                hexs = "".join(ch * 2 for ch in hexs)
            r, g, b = (int(hexs[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
            return (srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b))
        match = RGB_RE.match(text)
        if match:
            r, g, b = (float(match.group(i)) / 255.0 for i in (1, 2, 3))
            return (srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b))
        if text in NAMED:
            r, g, b = NAMED[text]
            return (srgb_to_linear(r), srgb_to_linear(g), srgb_to_linear(b))
    except Exception:
        pass
    return default
