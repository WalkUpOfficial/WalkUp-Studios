"""材质表：内置一套默认值，允许 ResourceBundle/materials/<包名>/materials.json 覆盖。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ..log import get_logger

log = get_logger(__name__)

# 贴图在世界里的重复密度倍率：把贴图缩到 1/8 再拼接，避免 128² 被放大发糊
TEX_DENSITY = 8.0


@dataclass
class Material:
    name: str
    albedo: tuple[float, float, float] = (0.5, 0.5, 0.5)
    metallic: float = 0.0
    roughness: float = 0.5
    emissive: tuple[float, float, float] = (0.0, 0.0, 0.0)
    detail: float = 0.4
    pattern: float = 0.0   # 1 = 铺装石板缝，2 = 水面

    # —— PBR 贴图 ——
    tex: str = ""          # ResourceBundle/textures 下的贴图集名，空 = 不用贴图
    tex_scale: float = 0.3  # 每米重复多少次（1/贴图在世界里的边长）
    tex_depth: float = 0.02  # 视差深度，米；0 = 关掉视差
    leaf_clip: bool = False  # 镂空叶冠：按面片 UV 采样 albedo，alpha<0.5 剔除

    @property
    def is_emissive(self) -> bool:
        return any(c > 0.0 for c in self.emissive)


BUILTIN: dict[str, dict] = {
    # tex_scale = 1 / 贴图在世界里的边长（米）：石板贴图覆盖 3.6 m，砖墙覆盖 3.3 m
    "red_wall": {"albedo": (0.330, 0.030, 0.022), "roughness": 0.62, "detail": 0.65,
                 "tex": "brick_red", "tex_scale": 0.62, "tex_depth": 0.075},
    "red_column": {"albedo": (0.260, 0.020, 0.015), "roughness": 0.45, "detail": 0.35,
                   "tex": "wood_door", "tex_scale": 0.70, "tex_depth": 0.020},
    "roof_tile": {"albedo": (0.860, 0.430, 0.025), "roughness": 0.22, "detail": 0.22,
                  "tex": "roof_tile", "tex_scale": 0.22, "tex_depth": 0.090},
    "roof_ridge": {"albedo": (0.480, 0.200, 0.030), "roughness": 0.26, "detail": 0.30,
                   "tex": "roof_tile", "tex_scale": 0.30, "tex_depth": 0.040},
    "marble": {"albedo": (0.760, 0.740, 0.700), "roughness": 0.34, "detail": 0.50,
               "tex": "stone_white", "tex_scale": 0.45, "tex_depth": 0.055},
    "gold": {"albedo": (1.000, 0.720, 0.260), "metallic": 1.0, "roughness": 0.18, "detail": 0.20},
    "wood_dark": {"albedo": (0.205, 0.048, 0.030), "roughness": 0.52, "detail": 0.45,
                  "tex": "wood_door", "tex_scale": 0.55, "tex_depth": 0.022},
    "door_left": {"albedo": (0.225, 0.055, 0.032), "roughness": 0.48, "detail": 0.45,
                  "tex": "wood_door", "tex_scale": 0.55, "tex_depth": 0.022},
    "door_right": {"albedo": (0.225, 0.055, 0.032), "roughness": 0.48, "detail": 0.45,
                   "tex": "wood_door", "tex_scale": 0.55, "tex_depth": 0.022},
    "wood_beam": {"albedo": (0.030, 0.085, 0.075), "roughness": 0.50, "detail": 0.40},
    "trunk": {"albedo": (0.230, 0.130, 0.070), "roughness": 0.86, "detail": 0.60,
              "tex": "bark", "tex_scale": 0.90, "tex_depth": 0.045},
    "stone_floor": {"albedo": (0.400, 0.390, 0.370), "roughness": 0.60, "detail": 0.55,
                    "tex": "ground_slab", "tex_scale": 0.62, "tex_depth": 0.070},
    "void": {"albedo": (0.020, 0.018, 0.016), "roughness": 0.92, "detail": 0.15},
    "bronze": {"albedo": (0.340, 0.230, 0.120), "metallic": 0.85, "roughness": 0.42, "detail": 0.55},
    "ground": {"albedo": (0.260, 0.255, 0.225), "roughness": 0.88, "detail": 0.85,
               "tex": "ground_slab", "tex_scale": 0.34, "tex_depth": 0.020},

    # —— 周边（site.py 用的） ——
    "water": {"albedo": (0.024, 0.046, 0.048), "roughness": 0.05, "detail": 0.10, "pattern": 2},
    "foliage": {"albedo": (0.085, 0.170, 0.055), "roughness": 0.85, "detail": 0.50,
                "tex": "leaves", "leaf_clip": True},
    "grass": {"albedo": (0.118, 0.188, 0.070), "roughness": 0.90, "detail": 0.75,
              "tex": "grass", "tex_scale": 0.85, "tex_depth": 0.090},
    "city": {"albedo": (0.185, 0.180, 0.170), "roughness": 0.72, "detail": 0.35},
    "lamp": {"albedo": (1.000, 0.870, 0.640), "emissive": (1.700, 1.320, 0.780),
             "roughness": 0.30, "detail": 0.10},
    "flag": {"albedo": (0.430, 0.035, 0.026), "roughness": 0.55, "detail": 0.18},
    # 远山：不带贴图，靠雾自己淡出去，太蓝会像塑料板
    "mountain": {"albedo": (0.085, 0.100, 0.130), "roughness": 0.92, "detail": 0.10, "pattern": 3},
}


class MaterialTable:
    def __init__(self, bundle_dir: Path, pack: str = "materials/default") -> None:
        self.table: dict[str, Material] = {
            name: Material(name=name, **spec) for name, spec in BUILTIN.items()
        }
        self._load_pack(Path(bundle_dir) / pack / "materials.json")
        for mat in self.table.values():
            if mat.tex:
                mat.tex_scale *= TEX_DENSITY

    def _load_pack(self, path: Path) -> None:
        if not path.exists():
            log.warning("材质包不存在，使用内置材质表: %s", path)
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            log.error("材质包 JSON 解析失败，忽略: %s (%s)", path, exc)
            return
        entries = data.get("materials", {})
        for name, spec in entries.items():
            base = self.table.get(name, Material(name=name))
            for key in ("albedo", "emissive"):
                if key in spec:
                    value = spec[key]
                    setattr(base, key, tuple(float(v) for v in value[:3]))
            for key in ("metallic", "roughness", "detail", "pattern", "tex_scale", "tex_depth"):
                if key in spec:
                    setattr(base, key, float(spec[key]))
            if "tex" in spec:
                base.tex = str(spec["tex"])
            if "leaf_clip" in spec:
                base.leaf_clip = bool(spec["leaf_clip"])
            self.table[name] = base
        log.info("材质包已载入: %s（%d 条覆盖）", path.name, len(entries))

    def get(self, name: str) -> Material:
        if name not in self.table:
            log.warning("材质 %s 未定义，用默认灰", name)
            self.table[name] = Material(name=name)
        return self.table[name]
