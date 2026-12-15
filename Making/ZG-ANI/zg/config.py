from __future__ import annotations

import json
from pathlib import Path

from .log import get_logger

log = get_logger(__name__)

DEFAULTS: dict = {
    "SkyBackGroundColor": "lightblue",
    "SkyBackGroundOpacity": 1.0,
    "SkyCloudColor": "white",
    "SkyCouldOpacity": 0.4,
    "Sky": {
        "SunElevation": 16.0,
        "SunAzimuth": 148.0,
        "RayleighStrength": 1.0,
        "MieStrength": 0.55,
        "CloudCoverage": 0.42,
        "CloudSpeed": 0.010,
        "CloudAltitude": 1800.0,
    },
    "PBR": {
        "EnvIntensity": 1.0,
        "SpecularOcclusion": True,
        "ShadowMapSize": 2048,
        "ShadowSoftness": 1.4,
        "Exposure": 1.05,
        "ToneMap": "ACES",
        "Texture": {
            "Enabled": 1.0,
            "Anisotropy": 8.0,
            "Parallax": 1.0,
            "ParallaxScale": 1.0,
            "NormalStrength": 1.35,
            "RoughnessBlend": 0.85,
            "AlbedoBlend": 0.92,
            "AOStrength": 0.9,
        },
    },
    "Motion": {"Mode": "opening", "Duration": 7.5, "FadeIn": 1.2},
    "Materials": "materials/default",
}


def _merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


class Config:
    """PBR.json 的读取层。

    旧版本文件里最后一个键没有值（"Sky" 只有键名），这里做了容错：
    解析失败时退回默认配置，而不是让程序直接崩掉。
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.data = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            log.warning("配置文件不存在，使用默认值: %s", self.path)
            return
        raw = self.path.read_text(encoding="utf-8")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            log.warning("PBR.json 解析失败（%s），使用默认值", exc)
            return
        self.data = _merge(DEFAULTS, data)
        log.info("已载入配置: %s", self.path.name)

    def section(self, name: str) -> dict:
        value = self.data.get(name, {})
        return value if isinstance(value, dict) else {}

    def get(self, path: str, default=None):
        node = self.data
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node
