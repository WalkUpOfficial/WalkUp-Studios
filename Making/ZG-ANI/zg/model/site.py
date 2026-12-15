"""天安门周边：金水河、五座桥、河岸栏杆、东西翼红墙、树木、华灯、旗杆、远景宫殿与城市。

尺寸和位置都跟城楼共用一套坐标：城台正中在 (0, 0, 0)，+Z 朝南（观礼的人站的方向），
城台南沿 z = 15，须弥座再往南 2.4 m，台阶到 z ≈ 29.4，广场从 z = 23 一直铺到 640。

这里的坐标同时被三处引用，改一处就全跟着变：
- `zg/model/terrain.py`  行走的地面高度
- `zg/scene/player.py`   撞什么、能不能过河
- 几何本身
"""

from __future__ import annotations

import math

from . import parts
from .dims import DIMS
from .primitives import MeshBuilder

# —— 场地范围：西东 1000 m、南北 1000 m，城楼靠北 ——
SITE_HALF_X = 500.0
SITE_Z_MIN = -180.0
SITE_Z_MAX = 820.0

# —— 铺装广场 ——
PAVE_HALF_X = 220.0
PAVE_Z0 = 23.0
PAVE_Z1 = 640.0
PARK_Y = -0.30            # 广场外的草坡，比铺装低一档

# —— 金水河：横在城楼前面，五座桥跨过去 ——
# 河挖得深一点，站在广场上才看得出前面是一道河，而不是一块灰地面
RIVER_Z0 = 44.0
RIVER_Z1 = 66.0
RIVER_HALF_X = 200.0
RIVER_BED = -2.90
WATER_Y = -1.95

# (中心 x, 桥宽)：中间御路桥最宽，两侧王公桥，再外是品级桥
BRIDGES = ((0.0, 12.0), (-10.5, 8.0), (10.5, 8.0), (-19.5, 7.0), (19.5, 7.0))
BRIDGE_RISE = 1.05


def bridge_height(x: float, z: float) -> float | None:
    """踩在桥上时脚下的高度；不在桥上返回 None。"""
    if not (RIVER_Z0 <= z <= RIVER_Z1):
        return None
    for cx, width in BRIDGES:
        if abs(x - cx) <= width / 2.0 - 0.08:
            t = (z - RIVER_Z0) / (RIVER_Z1 - RIVER_Z0)
            return BRIDGE_RISE * math.sin(math.pi * t)
    return None


def in_river(x: float, z: float) -> bool:
    return abs(x) <= RIVER_HALF_X and RIVER_Z0 <= z <= RIVER_Z1


def obstacles() -> list[tuple[float, float, float, float, float, float]]:
    """不能穿过去的矮墙：河两岸栏杆、桥两侧栏杆。

    桥面是拱起来的，人上了桥地面高度就抬到 0.6 m，栏杆则一直挡到 1.2 m，
    所以在桥上跑也不会一脚踩进河里。
    """
    boxes: list[tuple[float, float, float, float, float, float]] = []
    lanes = sorted((cx - w / 2.0, cx + w / 2.0) for cx, w in BRIDGES)
    gaps: list[tuple[float, float]] = []
    cursor = -RIVER_HALF_X
    for a, b in lanes:
        if a - cursor > 0.4:
            gaps.append((cursor, a))
        cursor = b
    if RIVER_HALF_X - cursor > 0.4:
        gaps.append((cursor, RIVER_HALF_X))

    for z in (RIVER_Z0, RIVER_Z1):
        for a, b in gaps:
            boxes.append((a, b, z - 0.4, z + 0.4, -2.0, 1.05))
    for cx, width in BRIDGES:
        for side in (-1.0, 1.0):
            x = cx + side * (width / 2.0 - 0.12)
            boxes.append((x - 0.16, x + 0.16, RIVER_Z0, RIVER_Z1, -0.4, 1.25))
    return boxes


# —— 构件 ——
def _bridge(asm, cx: float, width: float) -> None:
    mb_deck = asm.mb("marble")
    steps = 22
    half = width / 2.0
    lift = BRIDGE_RISE

    def deck_y(z: float) -> float:
        t = (z - RIVER_Z0) / (RIVER_Z1 - RIVER_Z0)
        return lift * math.sin(math.pi * t)

    # 桥面
    for i in range(steps):
        z0 = RIVER_Z0 + (RIVER_Z1 - RIVER_Z0) * i / steps
        z1 = RIVER_Z0 + (RIVER_Z1 - RIVER_Z0) * (i + 1) / steps
        y0, y1 = deck_y(z0), deck_y(z1)
        mb_deck.add_quad((cx - half, y0, z0), (cx + half, y0, z0),
                         (cx + half, y1, z1), (cx - half, y1, z1), nrm=(0.0, 1.0, 0.0))
        # 桥身两侧的立面（带拱）
        for sx in (-1.0, 1.0):
            x = cx + sx * half
            mb_deck.add_quad((x, y0 - 0.42, z0), (x, y1 - 0.42, z1),
                             (x, y1, z1), (x, y0, z0), nrm=(sx, 0.0, 0.0))
        # 桥底
        mb_deck.add_quad((cx - half, y0 - 0.42, z0), (cx + half, y0 - 0.42, z0),
                         (cx + half, y1 - 0.42, z1), (cx - half, y1 - 0.42, z1),
                         nrm=(0.0, -1.0, 0.0))

    # 两侧栏杆：立柱 + 两道扶手，跟着拱形走
    posts = max(4, int((RIVER_Z1 - RIVER_Z0) / 1.5))
    for sx in (-1.0, 1.0):
        x = cx + sx * (half - 0.12)
        prev = None
        for i in range(posts + 1):
            z = RIVER_Z0 + (RIVER_Z1 - RIVER_Z0) * i / posts
            y = deck_y(z)
            mb_deck.add_box((x, y + 0.46, z), (0.2, 0.92, 0.2))
            if prev is not None:
                (pz, py) = prev
                for lift_h, thick in ((0.86, 0.14), (0.44, 0.11)):
                    asm.mb("marble").add_segment(
                        (x, py + lift_h, pz), (x, y + lift_h, z), 0.09, thick / 2.0)
            prev = (z, y)
        # 桥头四根抱鼓石
        for z in (RIVER_Z0, RIVER_Z1):
            mb_deck.add_box((x, deck_y(z) + 0.5, z), (0.42, 1.0, 0.42))


def _river(asm) -> None:
    half = RIVER_HALF_X
    # 河底
    parts.plinth(asm, "stone_floor", -half, half, RIVER_Z0, RIVER_Z1, RIVER_BED - 0.5, 0.5)
    # 水面
    water = asm.mb("water")
    water.add_quad((-half, WATER_Y, RIVER_Z0), (half, WATER_Y, RIVER_Z0),
                   (half, WATER_Y, RIVER_Z1), (-half, WATER_Y, RIVER_Z1), nrm=(0.0, 1.0, 0.0))
    # 两侧河岸石壁 + 压顶
    for z0, z1 in ((RIVER_Z0 - 1.0, RIVER_Z0), (RIVER_Z1, RIVER_Z1 + 1.0)):
        parts.plinth(asm, "stone_floor", -half, half, z0, z1, RIVER_BED - 0.5, 1.05)
    for sx in (-1.0, 1.0):
        x = sx * half
        parts.plinth(asm, "stone_floor", x - 0.5 * sx, x + 0.5 * sx, RIVER_Z0, RIVER_Z1,
                     RIVER_BED - 0.5, 1.05)

    # 两岸栏杆：桥洞处留口
    lanes = sorted((cx - w / 2.0, cx + w / 2.0) for cx, w in BRIDGES)
    spans: list[tuple[float, float]] = []
    cursor = -half
    for a, b in lanes:
        if a - cursor > 1.0:
            spans.append((cursor, a - 0.3))
        cursor = b + 0.3
    if half - cursor > 1.0:
        spans.append((cursor, half))

    for z in (RIVER_Z0 - 0.5, RIVER_Z1 + 0.5):
        parts.plinth(asm, "marble", -half, half, z - 0.42, z + 0.42, -0.05, 0.3)
        for a, b in spans:
            parts.railing(asm, "marble", a, b, z, 0.25, 0.95, post_step=2.6)


def _pavement(asm) -> None:
    """铺装广场被河切断成南北两块，河面单独铺水面。"""
    hx = PAVE_HALF_X
    parts.plinth(asm, "stone_floor", -hx, hx, PAVE_Z0, RIVER_Z0 - 1.0, -0.7, 0.7)
    parts.plinth(asm, "stone_floor", -hx, hx, RIVER_Z1 + 1.0, PAVE_Z1, -0.7, 0.7)
    # 河两端的铺装补角（河宽小于广场宽）
    for sx in (-1.0, 1.0):
        x0 = sx * RIVER_HALF_X
        x1 = sx * hx
        parts.plinth(asm, "stone_floor", min(x0, x1), max(x0, x1), RIVER_Z0 - 1.0, RIVER_Z1 + 1.0,
                     -0.7, 0.7)

    # 广场外的草坡/林地
    for z0, z1 in ((SITE_Z_MIN, PAVE_Z0), (PAVE_Z1, SITE_Z_MAX)):
        parts.plinth(asm, "grass", -SITE_HALF_X, SITE_HALF_X, z0, z1, PARK_Y - 0.5, 0.5)
    for z0, z1 in ((PAVE_Z0, PAVE_Z1),):
        for sx in (-1.0, 1.0):
            x0, x1 = sx * PAVE_HALF_X, sx * SITE_HALF_X
            parts.plinth(asm, "grass", min(x0, x1), max(x0, x1), z0, z1, PARK_Y - 0.5, 0.5)


def _wing_walls(asm) -> None:
    """城台两翼的红墙，把画面横向撑开。"""
    pw = DIMS["podium_width"]
    margin = DIMS["terrace_margin"]
    inner = pw / 2.0 + margin
    for sx in (-1.0, 1.0):
        x0 = sx * inner
        x1 = sx * (PAVE_HALF_X - 6.0)
        parts.plinth(asm, "red_wall", min(x0, x1), max(x0, x1), 13.0, 16.6, 0.0, 6.4)
        # 黄琉璃瓦压顶
        parts.plinth(asm, "roof_ridge", min(x0, x1), max(x0, x1), 12.4, 17.2, 6.4, 0.42)
        parts.plinth(asm, "roof_tile", min(x0, x1), max(x0, x1), 13.8, 15.8, 6.82, 0.34)


def _tree(asm, x: float, z: float, scale: float, seed: float) -> None:
    y = PARK_Y
    trunk_h = 4.6 * scale
    trunk = asm.mb("trunk")
    trunk.add_cylinder((x, y + trunk_h / 2.0, z), 0.38 * scale, trunk_h, segments=8)
    # 两根斜分枝，把树冠和树干接上，别看着像三个球摞在棍子上
    for b in range(2):
        ang = seed * 1.7 + b * 2.4
        bx = x + math.cos(ang) * 1.1 * scale
        bz = z + math.sin(ang) * 1.1 * scale
        trunk.add_segment((x, y + trunk_h * 0.6, z), (bx, y + trunk_h * 0.95, bz),
                          0.12 * scale, 0.12 * scale)
    # 叶冠：顶部主团 + 五团侧冠，每团用两片正交竖直交叉面片贴镂空叶簇剪影
    blobs = [
        (0.0, trunk_h + 3.6 * scale, 0.0, 3.9 * scale),
        (1.9 * scale, trunk_h + 2.2 * scale, 0.9 * scale, 2.9 * scale),
        (-1.7 * scale, trunk_h + 2.0 * scale, -1.0 * scale, 2.7 * scale),
        (0.6 * scale, trunk_h + 1.9 * scale, 1.9 * scale, 2.5 * scale),
        (-0.8 * scale, trunk_h + 2.1 * scale, -1.8 * scale, 2.6 * scale),
        (0.0, trunk_h + 1.4 * scale, 0.0, 2.4 * scale),
    ]
    fol = asm.mb("foliage")
    for i, (dx, dy, dz, r) in enumerate(blobs):
        wobble = math.sin(seed * 3.1 + i * 2.3) * 0.5 * scale
        cx = x + dx + wobble
        cy = y + dy
        cz = z + dz
        rx, ry, rz = r, r * 0.85, r
        # 面片 A：竖直、法向朝 +Z
        fol.add_quad(
            (cx - rx, cy - ry, cz), (cx + rx, cy - ry, cz),
            (cx + rx, cy + ry, cz), (cx - rx, cy + ry, cz),
            nrm=(0.0, 0.0, 1.0))
        # 面片 B：竖直、法向朝 +X，与 A 正交成十字
        fol.add_quad(
            (cx, cy - ry, cz - rz), (cx, cy - ry, cz + rz),
            (cx, cy + ry, cz + rz), (cx, cy + ry, cz - rz),
            nrm=(1.0, 0.0, 0.0))
        # 面片 C：竖直、绕 Y 转 45°，补住 A/B 之间的侧缝
        hx, hz = rx * 0.7071, rz * 0.7071
        fol.add_quad(
            (cx - hx, cy - ry, cz - hz), (cx + hx, cy - ry, cz + hz),
            (cx + hx, cy + ry, cz + hz), (cx - hx, cy + ry, cz - hz),
            nrm=(0.7071, 0.0, 0.7071))
        # 主冠心再压一片水平顶片，补住交叉面片的顶部空档
        if i == 0:
            fol.add_quad(
                (cx - rx, cy, cz - rz), (cx + rx, cy, cz - rz),
                (cx + rx, cy, cz + rz), (cx - rx, cy, cz + rz),
                nrm=(0.0, 1.0, 0.0))


def _trees(asm) -> None:
    rows = (228.0, 262.0, 300.0, 342.0, 388.0)
    for row_i, ax in enumerate(rows):
        step = 16.0 + row_i * 2.0
        z = 76.0 + row_i * 5.0
        while z < PAVE_Z1 + 160.0:
            seed = ax * 0.13 + z * 0.37
            jitter = math.sin(seed) * 3.6
            scale = 1.0 + 0.45 * abs(math.cos(seed * 1.7))
            for sx in (-1.0, 1.0):
                _tree(asm, sx * (ax + jitter), z + jitter * 0.6, scale, seed + sx)
            z += step

    # 城楼两翼墙后的几株，把城台后面也填上
    for i in range(12):
        for sx in (-1.0, 1.0):
            x = sx * (44.0 + i * 13.0)
            z = -6.0 - (i % 3) * 11.0
            _tree(asm, x, z, 1.05 + 0.2 * (i % 3), x * 0.31 + z)

    # 金水河两岸的树带，沿河道铺开
    for side_z in (RIVER_Z0 - 3.0, RIVER_Z1 + 3.0):
        x = -RIVER_HALF_X + 6.0
        while x < RIVER_HALF_X - 6.0:
            seed = x * 0.21 + side_z
            jitter = math.sin(seed * 1.3) * 2.2
            _tree(asm, x + jitter, side_z + math.cos(seed) * 1.4,
                  0.95 + 0.3 * abs(math.cos(seed)), seed)
            x += 15.0

    # 广场两侧草地上散布的树丛，把画面往两边撑开
    for i in range(44):
        t = i * 0.61803398875
        x = (240.0 + 230.0 * ((t * 7.0) % 1.0)) * (-1.0 if i % 2 else 1.0)
        z = PAVE_Z0 + (PAVE_Z1 - PAVE_Z0) * ((t * 3.0) % 1.0)
        seed = x * 0.17 + z * 0.29
        _tree(asm, x, z, 0.9 + 0.5 * abs(math.sin(seed)), seed)


def _street_lamp(asm, x: float, z: float) -> None:
    """华灯：一根杆，五盏灯。"""
    pole_h = 8.6
    asm.mb("bronze").add_cylinder((x, pole_h / 2.0, z), 0.16, pole_h, segments=8)
    asm.mb("bronze").add_cylinder((x, 0.35, z), 0.42, 0.7, segments=8)
    globes = [(x, pole_h + 0.45, z)]
    for k in range(4):
        a = math.pi / 4.0 + k * math.pi / 2.0
        globes.append((x + 0.95 * math.cos(a), pole_h - 0.15, z + 0.95 * math.sin(a)))
        asm.mb("bronze").add_segment((x, pole_h - 0.35, z),
                                     (x + 0.95 * math.cos(a), pole_h - 0.15, z + 0.95 * math.sin(a)),
                                     0.06, 0.06)
    for gx, gy, gz in globes:
        asm.mb("lamp").add_ellipsoid((gx, gy, gz), (0.34, 0.42, 0.34), segments=8, rings=4)


def _lamps(asm) -> None:
    # 往里靠一点，站在广场中间左右都能看见灯杆排过去，不至于空得像停机坪
    for ax in (44.0, 104.0, 168.0):
        z = 84.0
        while z < PAVE_Z1 - 16.0:
            for sx in (-1.0, 1.0):
                _street_lamp(asm, sx * ax, z)
            z += 40.0


def _flagpole(asm) -> None:
    z = 250.0
    height = 32.0
    asm.mb("marble").add_cylinder((0.0, 0.7, z), 1.9, 1.4, segments=16)
    asm.mb("marble").add_cylinder((0.0, height / 2.0, z), 0.22, height, segments=10)
    # 旗面：从杆顶往下挂，稍微有点波浪
    flag_w, flag_h = 6.6, 4.2
    cols, rows = 8, 4
    top = height - 0.4
    mb = asm.mb("flag")
    for c in range(cols):
        for r in range(rows):
            x0 = 0.22 + flag_w * c / cols
            x1 = 0.22 + flag_w * (c + 1) / cols
            y0 = top - flag_h * r / rows
            y1 = top - flag_h * (r + 1) / rows
            wave = lambda xx, yy: (xx, yy + 0.16 * math.sin(xx * 1.2 + yy * 0.6), z)
            p0, p1 = wave(x0, y0), wave(x1, y0)
            p2, p3 = wave(x1, y1), wave(x0, y1)
            mb.add_quad(p0, p1, p2, p3)
            mb.add_quad(p1, p0, p3, p2)      # 背面，两面都要能看到红


def _palace_behind(asm) -> None:
    """城门后面的故宫轮廓：几组红墙黄瓦，只做体量和屋顶，不做细节。"""
    for i, (cz, hw, hd, rise, y) in enumerate((
            (-70.0, 34.0, 15.0, 8.0, 9.0),
            (-128.0, 42.0, 18.0, 9.0, 11.0),
            (-192.0, 38.0, 16.0, 8.5, 10.0))):
        parts.plinth(asm, "marble", -hw - 3.0, hw + 3.0, cz - hd - 3.0, cz + hd + 3.0, PARK_Y, 1.6)
        parts.plinth(asm, "red_wall", -hw, hw, cz - hd, cz + hd, 1.6, y)
        parts.hip_roof(asm, "roof_tile", 0.0, cz, 1.6 + y, hw + 4.0, hd + 4.0, rise,
                       rows=10, cols=20, corner_lift=0.6, taper=0.5)
        parts.ridge(asm, "roof_ridge", -(hw + 4.0) * 0.5, (hw + 4.0) * 0.5, 1.6 + y + rise,
                    cz, 0.5, 0.8)
    # 两侧的连廊墙，把故宫那边连成一片
    for sx in (-1.0, 1.0):
        parts.plinth(asm, "red_wall", sx * 120.0 - 0.9, sx * 120.0 + 0.9, -230.0, 12.0, PARK_Y, 5.6)
        parts.plinth(asm, "roof_ridge", sx * 120.0 - 1.6, sx * 120.0 + 1.6, -230.0, 12.0, 5.3, 0.4)


def _city(asm) -> None:
    """广场外和远处的城市体量，做天际线，不做窗户。"""
    # 南面（广场尽头之外）
    for row in range(3):
        z = 700.0 + row * 46.0
        x = -SITE_HALF_X
        i = 0
        while x < SITE_HALF_X:
            seed = math.sin(x * 0.021 + row * 2.7)
            w = 22.0 + 16.0 * abs(seed)
            h = 9.0 + 16.0 * abs(math.cos(x * 0.017 + row))
            parts.plinth(asm, "city", x, x + w, z, z + 30.0, PARK_Y, h)
            x += w + 10.0 + 6.0 * abs(seed)
            i += 1
    # 东西两侧
    for sx in (-1.0, 1.0):
        x0 = sx * 400.0
        z = -120.0
        while z < 700.0:
            seed = math.sin(z * 0.019 + sx)
            d = 26.0 + 14.0 * abs(seed)
            h = 8.0 + 13.0 * abs(math.cos(z * 0.023))
            parts.plinth(asm, "city", min(x0, x0 + sx * 34.0), max(x0, x0 + sx * 34.0),
                         z, z + d, PARK_Y, h)
            z += d + 14.0


def build_site() -> dict:
    """返回 {材质名: MeshData}，跟城楼那份合并后一起交给渲染器。"""
    from .assembly import Assembly

    asm = Assembly()
    _pavement(asm)
    _river(asm)
    for cx, width in BRIDGES:
        _bridge(asm, cx, width)
    _wing_walls(asm)
    _trees(asm)
    _lamps(asm)
    _flagpole(asm)
    _palace_behind(asm)
    _city(asm)
    return asm.meshes()
