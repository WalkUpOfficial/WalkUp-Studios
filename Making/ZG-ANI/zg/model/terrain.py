"""地面：远景起伏地形 + 建筑脚下的铺装高度查询。

渲染和玩家行走共用同一份高度函数，人才不会一脚踩进地里或者飘在空中。
"""

from __future__ import annotations

import math

from . import site
from .primitives import MeshBuilder
from .dims import DIMS

GROUND_BASE = -0.62
TERRAIN_SEGMENTS = 72
TERRAIN_SIZE = 24000.0


def terrain_height(x: float, z: float) -> float:
    """远景地形高度（不含广场铺装）。和 build_ground 里用的是同一个公式。"""
    dist = math.hypot(x, z)
    if dist <= 700.0:
        return GROUND_BASE
    k = min(1.0, (dist - 700.0) / 2600.0)
    h = k * (60.0 * (0.5 + 0.5 * math.sin(x * 0.0011) * math.cos(z * 0.0009))
             + 26.0 * (0.5 + 0.5 * math.sin(x * 0.0043 + 1.7) * math.cos(z * 0.0037)))
    return h + GROUND_BASE


def plaza_rect() -> tuple[float, float, float, float]:
    pd = DIMS["podium_depth"]
    z0 = pd / 2 + 8.0
    return (-DIMS["plaza_width"] / 2, DIMS["plaza_width"] / 2, z0, z0 + DIMS["plaza_depth"])


def ground_height(x: float, z: float) -> float:
    """玩家脚下的高度：桥面 → 河床 → 台阶 → 须弥座顶 → 铺装 → 草地 → 远景地形。"""
    pd = DIMS["podium_depth"]
    margin = DIMS["terrace_margin"]
    stair_z0 = pd / 2 + margin
    stair_depth = 12.0
    stair_top = DIMS["terrace_height"] + 0.02

    # 桥面是拱起来的，先查桥，再查河
    deck = site.bridge_height(x, z)
    if deck is not None:
        return deck
    if site.in_river(x, z):
        return site.RIVER_BED

    stair_lanes = ((0.0, 26.0, 9), (-14.5, 7.0, 8), (14.5, 7.0, 8))
    for cx, width, steps in stair_lanes:
        depth = stair_depth if steps == 9 else 9.0
        if abs(x - cx) <= width / 2.0 and stair_z0 <= z <= stair_z0 + depth:
            t = (stair_z0 + depth - z) / depth
            return stair_top * max(0.0, min(1.0, t))

    pw = DIMS["podium_width"]
    ph = DIMS["podium_height"]
    hw, hd = DIMS["hall_width"], DIMS["hall_depth"]
    main_half = DIMS["arches"][0]["width"] / 2.0
    top_y = DIMS["terrace_height"] + ph + 0.25          # 城台顶面铺地
    hall_floor = top_y + 0.2 + 0.5                       # 大殿一层地面

    # 正面中央踏跺：从广场逐级上到城台顶面
    stair_z0 = pd / 2.0
    stair_z1 = pd / 2.0 + 12.0
    if abs(x) <= 4.0 and stair_z0 <= z <= stair_z1:
        t = (stair_z1 - z) / (stair_z1 - stair_z0)
        return top_y * max(0.0, min(1.0, t))

    floor2 = hall_floor + 5.0
    fw = hw / 2.0 - 3.0
    fd = hd / 2.0 - 0.4
    side_w = 4.0
    front_d = 3.0

    # 殿内直跑楼梯：沿 z 方向逐级抬升到二层
    if 21.5 <= x <= 24.5 and -3.5 <= z <= 5.5:
        t = (5.5 - z) / 9.0
        return hall_floor + (floor2 - hall_floor) * max(0.0, min(1.0, t))

    # 二层回廊（前后沿 + 左右沿，楼梯侧加宽）
    in_fb = fd - front_d <= abs(z) <= fd and abs(x) <= fw
    in_side = fw - side_w <= abs(x) <= fw and abs(z) <= fd - front_d
    if in_fb or in_side:
        return floor2

    # 大殿一层内部地面
    if abs(x) <= hw / 2.0 and abs(z) <= hd / 2.0:
        return hall_floor
    # 城台顶面（大殿之外）
    if abs(x) <= pw / 2.0 and abs(z) <= pd / 2.0:
        return top_y
    # 主门走廊：穿城通道，地面仍是须弥座高度
    if abs(x) <= main_half and abs(z) <= pd / 2.0:
        return DIMS["terrace_height"] + 0.02
    # 须弥座外围台阶层
    if abs(x) <= pw / 2 + margin and abs(z) <= pd / 2 + margin:
        return DIMS["terrace_height"] + 0.02

    if abs(x) <= site.PAVE_HALF_X and site.PAVE_Z0 <= z <= site.PAVE_Z1:
        return 0.0

    if abs(x) <= site.SITE_HALF_X and site.SITE_Z_MIN <= z <= site.SITE_Z_MAX:
        return site.PARK_Y          # 广场外的草坡

    return terrain_height(x, z)


def build_ground() -> dict:
    asm_mb = MeshBuilder()
    seg = TERRAIN_SEGMENTS
    size = TERRAIN_SIZE
    step = size / seg
    grid: list[list[tuple[float, float, float]]] = []
    for r in range(seg + 1):
        row = []
        z = -size / 2 + r * step
        for c in range(seg + 1):
            x = -size / 2 + c * step
            row.append((x, terrain_height(x, z), z))
        grid.append(row)
    asm_mb.add_grid_surface(grid)
    return {"ground": asm_mb.build()}


def ridge_height(theta: float) -> float:
    """远山山脊的高度：几个整数倍频的正弦叠起来，绕一圈首尾自然闭合。"""
    a = 0.5 + 0.5 * math.sin(theta * 3.0 + 0.7)
    b = 0.5 + 0.5 * math.sin(theta * 7.0 + 2.1)
    c = 0.5 + 0.5 * math.cos(theta * 11.0 - 1.3)
    d = 0.5 + 0.5 * math.sin(theta * 2.0 + 3.4)
    e = 0.5 + 0.5 * math.sin(theta * 19.0 + 0.9)
    ridge = a * 0.38 + b * 0.26 + c * 0.16 + d * 0.08 + e * 0.12
    return 130.0 + 400.0 * ridge


def build_far_mountains() -> dict:
    """两圈远山，把地平线从一条直线变成连绵的山脊。

    半径 3.2 / 6.2 / 9.8 km，最里面那道山脊 200–830 m 高，
    从广场上抬头能在地平线以上看到它，靠雾自然变淡，纵深感就出来了。
    """
    mb = MeshBuilder()
    seg = 128
    ring_in, ring_peak, ring_out = 1400.0, 2600.0, 5200.0
    base = GROUND_BASE - 4.0

    def point(radius: float, theta: float, y: float) -> tuple[float, float, float]:
        return (radius * math.cos(theta), y, radius * math.sin(theta))

    for i in range(seg):
        t0 = 2.0 * math.pi * i / seg
        t1 = 2.0 * math.pi * (i + 1) / seg
        h0, h1 = ridge_height(t0), ridge_height(t1)
        # 山坡内侧：从山脚抬到山脊，法线朝圆心（shader 里会按视线再翻一次）
        mb.add_quad(
            point(ring_in, t0, base), point(ring_in, t1, base),
            point(ring_peak, t1, h1), point(ring_peak, t0, h0),
            nrm=(-math.cos(t0), 0.55, -math.sin(t0)),
        )
        # 山脊外侧：缓缓落向地平线，远看就是山脊背后的第二层
        mb.add_quad(
            point(ring_peak, t0, h0), point(ring_peak, t1, h1),
            point(ring_out, t1, base + 30.0), point(ring_out, t0, base + 30.0),
            nrm=(-math.cos(t0), 0.35, -math.sin(t0)),
        )
    return {"mountain": mb.build()}
