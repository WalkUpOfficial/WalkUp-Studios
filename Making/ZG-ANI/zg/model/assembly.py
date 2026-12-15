"""把构件拼成一整座天安门。输出 {材质名: MeshData}，渲染器按材质分批次提交。"""

from __future__ import annotations

import math
from collections import defaultdict

from . import parts
from .dims import DIMS
from .primitives import MeshBuilder, MeshData


class Assembly:
    def __init__(self) -> None:
        self._buckets: dict[str, MeshBuilder] = defaultdict(MeshBuilder)

    def mb(self, material: str) -> MeshBuilder:
        return self._buckets[material]

    def meshes(self) -> dict[str, MeshData]:
        out: dict[str, MeshData] = {}
        for material, builder in self._buckets.items():
            data = builder.build()
            if data.triangle_count:
                out[material] = data
        return out

    def stats(self) -> tuple[int, int]:
        verts = sum(b.build().vertex_count for b in self._buckets.values())
        tris = sum(b.build().triangle_count for b in self._buckets.values())
        return verts, tris


def build_tiananmen(dims: dict = DIMS) -> dict[str, MeshData]:
    asm = Assembly()

    pw = dims["podium_width"]
    pd = dims["podium_depth"]
    ph = dims["podium_height"]
    margin = dims["terrace_margin"]
    th = dims["terrace_height"]

    # —— 须弥座 + 带五个券门的城台 ——
    parts.plinth(asm, "marble", -pw / 2 - margin, pw / 2 + margin,
                 -pd / 2 - margin, pd / 2 + margin, 0.0, th)
    main_gate = dims["arches"][0]
    parts.podium_with_gates(asm, "red_wall", "void", "marble", -pw / 2, pw / 2, -pd / 2, pd / 2,
                            th, ph, dims["arches"], pd / 2, open_gates={main_gate["x"]})

    # 主门洞进去的内部走廊（两侧墙/地面/顶盖/尽头墙）
    parts.gate_corridor(asm, "red_wall", "stone_floor", main_gate["width"] / 2.0,
                        -pd / 2 + 0.6, pd / 2, th, ph)

    # 主门双扇门板（独立批次，开门时绕铰链旋转）
    parts.door_leaf(asm, "door_left", -main_gate["width"] / 2.0, th,
                    main_gate["width"] / 2.0 - 0.05, main_gate["height"], pd / 2, -1)
    parts.door_leaf(asm, "door_right", main_gate["width"] / 2.0, th,
                    main_gate["width"] / 2.0 - 0.05, main_gate["height"], pd / 2, +1)

    # 城台顶面（铺地）
    parts.plinth(asm, "stone_floor", -pw / 2, pw / 2, -pd / 2, pd / 2, th + ph, 0.25)

    # 五个券门（朝 +Z 一面）已由 podium_with_gates 挖出，这里只加门楣压顶
    for arch in dims["arches"]:
        parts.box(asm, "marble", (arch["x"], th + arch["height"] + 0.62, pd / 2 + 0.18),
                  (arch["width"] + 1.9, 0.75, 0.55))

    # 城台顶部女儿墙式栏杆
    rail_y = th + ph + 0.25
    parts.railing(asm, "marble", -pw / 2 + 0.6, pw / 2 - 0.6, pd / 2 - 0.5, rail_y, 1.25)
    parts.railing(asm, "marble", -pw / 2 + 0.6, pw / 2 - 0.6, -pd / 2 + 0.5, rail_y, 1.25)

    # —— 城楼 ——
    hw = dims["hall_width"]
    hd = dims["hall_depth"]
    col_h = dims["hall_column_height"]
    col_r = dims["hall_column_radius"]
    bays = dims["hall_bays"]
    hall_y = rail_y + 0.2

    parts.plinth(asm, "stone_floor", -hw / 2 - 2, hw / 2 + 2, -hd / 2 - 2, hd / 2 + 2, hall_y, 0.5)

    xs = [-hw / 2 + hw * i / bays for i in range(bays + 1)]
    for z in (hd / 2 - 0.6, -hd / 2 + 0.6):
        parts.colonnade(asm, "red_column", xs, z, hall_y + 0.5, col_h, col_r)
    side_zs = [-hd / 2 + 0.6 + (hd - 1.2) * i / 4 for i in range(5)]
    for sx in (-1.0, 1.0):
        for z in side_zs:
            parts.colonnade(asm, "red_column", [sx * (hw / 2)], z, hall_y + 0.5, col_h, col_r)

    # 正面隔扇门窗（九间：中间五间门、两侧窗）
    for i in range(bays):
        x = (xs[i] + xs[i + 1]) / 2.0
        bay_w = (xs[i + 1] - xs[i]) * 0.92
        if i in (2, 3, 4, 5, 6):
            parts.door_leaves(asm, "wood_dark", x, hall_y + 0.5, bay_w, col_h * 0.92,
                              hd / 2 - 0.55, leaves=4)
        else:
            parts.lattice_window(asm, "wood_dark", x, hall_y + col_h * 0.30, bay_w,
                                 col_h * 0.62, hd / 2 - 0.55)

    # 侧墙与后墙
    for sx in (-1.0, 1.0):
        parts.plinth(asm, "red_wall", sx * (hw / 2 - 0.4) - 0.35, sx * (hw / 2 - 0.4) + 0.35,
                     -hd / 2 + 0.6, hd / 2 - 0.6, hall_y + 0.5, col_h)
    parts.plinth(asm, "red_wall", -hw / 2, hw / 2, -hd / 2 + 0.2, -hd / 2 + 0.9,
                 hall_y + 0.5, col_h)

    # 大殿一层内部陈设：御座、宝座、屏风、匾额、香炉、礼器
    hf = hall_y + 0.5
    parts.hall_interior(asm, hf, hw, hd)

    # 二层回廊 + 殿内直跑楼梯（右侧，从一层上到二层平台）
    floor2 = hf + 5.0
    parts.gallery(asm, floor2, hw, hd)
    parts.interior_stair(asm, 23.0, 5.5, -3.5, hf, floor2, 3.0, 14)

    # 额枋
    beam_y = hall_y + 0.5 + col_h
    parts.box(asm, "wood_beam", (0.0, beam_y + 0.5, hd / 2 - 0.6), (hw + 1.4, 1.0, 1.1))
    parts.box(asm, "wood_beam", (0.0, beam_y + 0.5, -hd / 2 + 0.6), (hw + 1.4, 1.0, 1.1))
    for sx in (-1.0, 1.0):
        parts.box(asm, "wood_beam", (sx * (hw / 2), beam_y + 0.5, 0.0), (1.1, 1.0, hd + 1.4))

    # 下层檐：斗拱带 + 庑殿屋面
    dg_y = beam_y + 1.0
    parts.dougong_band(asm, "wood_beam", -hw / 2, hw / 2, -hd / 2, hd / 2, dg_y, 1.5)
    roof_eave = dg_y + 1.5
    overhang = dims["roof_lower_overhang"]
    lower_hw = hw / 2 + overhang
    lower_hd = hd / 2 + overhang
    lower_rise = dims["roof_lower_rise"]
    taper = 0.55
    parts.hip_roof(asm, "roof_tile", 0.0, 0.0, roof_eave, lower_hw, lower_hd,
                   lower_rise, rows=20, cols=36, corner_lift=0.7, taper=taper)
    lower_ridge_y = roof_eave + lower_rise
    ridge_half = lower_hw * (1.0 - taper)
    parts.ridge(asm, "roof_ridge", -ridge_half, ridge_half, lower_ridge_y, 0.0, 0.6, 0.8)

    # 上层檐：沿下层屋面的轮廓往上收，第二层檐口落在下层坡面 62% 高度处，
    # 这才是重檐的层次感；直接怼到正脊上会变成"薄薄一圈裙边"。
    t_up = 0.62
    upper_eave = roof_eave + lower_rise * (t_up ** 1.6)
    upper_hw = lower_hw * (1.0 - taper * t_up) + 0.8
    upper_hd = lower_hd * (1.0 - t_up) + 1.6

    wall_y0 = upper_eave - 2.2
    parts.plinth(asm, "roof_ridge", -upper_hw + 0.6, upper_hw - 0.6,
                 -upper_hd + 0.6, upper_hd - 0.6, wall_y0, upper_eave - wall_y0)
    parts.dougong_band(asm, "wood_beam", -upper_hw + 0.6, upper_hw - 0.6,
                       -upper_hd + 0.6, upper_hd - 0.6, upper_eave - 1.1, 1.1)

    # 上层檐
    parts.hip_roof(asm, "roof_tile", 0.0, 0.0, upper_eave, upper_hw, upper_hd,
                   dims["roof_upper_rise"], rows=16, cols=28, corner_lift=0.55, taper=0.44)
    upper_ridge_y = upper_eave + dims["roof_upper_rise"]
    upper_ridge_half = upper_hw * (1.0 - 0.44)
    parts.ridge(asm, "roof_ridge", -upper_ridge_half, upper_ridge_half, upper_ridge_y, 0.0, 0.7, 0.95)

    # —— 台阶 ——
    total = th + 0.02
    parts.stairs(asm, "marble", 0.0, pd / 2 + margin, 0.0, 26.0, 9, 12.0, total / 9)
    parts.stairs(asm, "marble", -14.5, pd / 2 + margin, 0.0, 7.0, 8, 9.0, total / 8)
    parts.stairs(asm, "marble", 14.5, pd / 2 + margin, 0.0, 7.0, 8, 9.0, total / 8)
    # 中央踏跺：从广场一直上到城台顶面，进大殿（rise 为每级高 = 总高/步数）
    parts.stairs(asm, "marble", 0.0, pd / 2, 0.0, 8.0, 18, 12.0, (th + ph + 0.25) / 18.0)

    # —— 华表、石狮（广场、金水河、桥在 site.py 里） ——
    for sx in (-1.0, 1.0):
        parts.huabiao(asm, "marble", sx * dims["huabiao_offset_x"],
                      pd / 2 + dims["huabiao_offset_z"], 0.0, dims["huabiao_height"])
        parts.lion(asm, "bronze", sx * 9.5, pd / 2 + 15.0, 0.0)

    return asm.meshes()


