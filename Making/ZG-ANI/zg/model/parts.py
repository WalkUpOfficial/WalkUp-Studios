"""可复用的建筑构件。每个函数只往 Assembly 里塞几何，不关心材质细节。"""

from __future__ import annotations

import math

from .primitives import Vec3


def box(asm, mat: str, center: Vec3, size: Vec3, skip_bottom: bool = True) -> None:
    asm.mb(mat).add_box(center, size, skip_bottom=skip_bottom)


def plinth(asm, mat: str, x0: float, x1: float, z0: float, z1: float, y0: float, height: float) -> None:
    asm.mb(mat).add_box(
        ((x0 + x1) / 2.0, y0 + height / 2.0, (z0 + z1) / 2.0),
        (abs(x1 - x0), height, abs(z1 - z0)),
        skip_bottom=False,
    )


def colonnade(asm, mat: str, xs: list[float], z: float, y: float, height: float, radius: float,
              segments: int = 14) -> None:
    mb = asm.mb(mat)
    for x in xs:
        mb.add_cylinder((x, y + height / 2.0, z), radius, height, segments=segments, top=True)


def railing(asm, mat: str, x0: float, x1: float, z: float, y: float, height: float,
            post_step: float = 3.2) -> None:
    mb = asm.mb(mat)
    length = abs(x1 - x0)
    count = max(2, int(length / post_step) + 1)
    for i in range(count):
        x = x0 + (x1 - x0) * i / (count - 1)
        mb.add_box((x, y + height * 0.32, z), (0.34, height * 0.64, 0.34))
        mb.add_box((x, y + height * 0.70, z), (0.46, 0.18, 0.46))
    # 栏杆扶手
    mb.add_box(((x0 + x1) / 2.0, y + height * 0.62, z), (length, 0.16, 0.22))
    mb.add_box(((x0 + x1) / 2.0, y + height * 0.22, z), (length, 0.12, 0.18))


def podium_with_gates(asm, mat_wall: str, mat_dark: str, mat_trim: str, x0: float, x1: float,
                      z0: float, z1: float, y0: float, height: float, gates: list[dict],
                      front_z: float, open_gates: set | None = None) -> None:
    """带券门洞的城台。

    不能用一个实心盒子然后在前面画门——那样门永远被墙面挡住。
    这里把前墙按门洞切成若干段，门洞后面留一块暗板当"洞里的黑"，
    门洞外圈再贴一圈汉白玉拱圈，远看就是真正的五个门洞。
    open_gates 里的门洞不贴暗板，留给可进入的内部走廊。
    """
    open_gates = open_gates or set()
    wall_t = 0.6
    body_z1 = front_z - wall_t
    center_y = y0 + height / 2.0

    # 主体：左右两块实体 + 后墙 + 顶盖，中间给主门留出贯通的内部走廊空腔
    corridor_half = gates[0]["width"] / 2.0
    body_zc = (z0 + body_z1) / 2.0
    body_depth = abs(body_z1 - z0)
    # 左实体
    asm.mb(mat_wall).add_box(
        ((x0 - corridor_half) / 2.0, center_y, body_zc),
        (-corridor_half - x0, height, body_depth), skip_bottom=False)
    # 右实体
    asm.mb(mat_wall).add_box(
        ((corridor_half + x1) / 2.0, center_y, body_zc),
        (x1 - corridor_half, height, body_depth), skip_bottom=False)
    # 走廊尽头后墙已去掉：主门贯通城台到城后
    # 顶盖
    asm.mb(mat_wall).add_box(
        (0.0, y0 + height - 0.3, body_zc),
        (abs(x1 - x0), 0.6, body_depth), skip_bottom=True)

    ordered = sorted(gates, key=lambda g: g["x"])
    cursor = x0
    for gate in ordered:
        left = gate["x"] - gate["width"] / 2.0
        right = gate["x"] + gate["width"] / 2.0
        if left > cursor + 1e-4:
            _wall_slab(asm, mat_wall, cursor, left, y0, y0 + height, body_z1, front_z)
        cursor = max(cursor, right)

    if cursor < x1 - 1e-4:
        _wall_slab(asm, mat_wall, cursor, x1, y0, y0 + height, body_z1, front_z)

    # 门洞上方的横墙
    lintel_y = y0 + max(g["height"] for g in ordered)
    _wall_slab(asm, mat_wall, x0, x1, lintel_y, y0 + height, body_z1, front_z, horizontal=True)

    for gate in ordered:
        gw = gate["width"]
        gh = gate["height"]
        gx = gate["x"]
        if gx not in open_gates:
            # 洞里的暗面：直接贴在墙面外侧一点，正面朝 +Z。
            # 贴在墙里侧会被城台主体挡掉，从广场上看门洞会是"白的"（透出后面的天）
            asm.mb(mat_dark).add_quad(
                (gx - gw / 2.0, y0, front_z + 0.03), (gx + gw / 2.0, y0, front_z + 0.03),
                (gx + gw / 2.0, y0 + gh + gw * 0.12, front_z + 0.03),
                (gx - gw / 2.0, y0 + gh + gw * 0.12, front_z + 0.03),
                nrm=(0.0, 0.0, 1.0),
            )
        # 两侧门套：只做到拱起脚（spring）那一截，上面交给拱圈。
        # 以前做到整高，门套的方块会穿进拱圈里，交界处冒黑三角
        mb = asm.mb(mat_trim)
        radius = gw / 2.0
        spring = y0 + gh - radius
        side_h = max(spring - y0 + 0.02, 0.4)
        for sx in (-1.0, 1.0):
            mb.add_box((gx + sx * (gw / 2.0 + 0.45), y0 + side_h / 2.0, front_z + 0.12),
                       (0.9, side_h, 0.4))
        # 半圆拱圈：一整条光滑的汉白玉环带（以前用一串小方块沿弧摆，侧面看全是台阶锯齿）
        segments = 40
        ring_in = radius
        ring_out = radius + 0.90
        zf = front_z + 0.16
        for i in range(segments):
            a0 = math.pi * i / segments
            a1 = math.pi * (i + 1) / segments
            c0, s0 = math.cos(a0), math.sin(a0)
            c1, s1 = math.cos(a1), math.sin(a1)
            inner0 = (gx + ring_in * c0, spring + ring_in * s0, zf)
            inner1 = (gx + ring_in * c1, spring + ring_in * s1, zf)
            outer0 = (gx + ring_out * c0, spring + ring_out * s0, zf)
            outer1 = (gx + ring_out * c1, spring + ring_out * s1, zf)
            # 正面环带
            mb.add_quad(inner0, inner1, outer1, outer0, nrm=(0.0, 0.0, 1.0))
            # 外沿：让拱圈不是一张纸，站起来一截
            mb.add_quad(outer0, outer1,
                        (outer1[0], outer1[1], zf - 0.30),
                        (outer0[0], outer0[1], zf - 0.30),
                        nrm=(c0 + c1, s0 + s1, 0.0))


def _wall_slab(asm, mat: str, xa: float, xb: float, ya: float, yb: float,
               z0: float, z1: float, horizontal: bool = False) -> None:
    asm.mb(mat).add_box(
        ((xa + xb) / 2.0, (ya + yb) / 2.0, (z0 + z1) / 2.0),
        (abs(xb - xa), abs(yb - ya), abs(z1 - z0)),
        skip_bottom=True,
    )
    del horizontal


def arch_recess(asm, mat: str, x: float, y0: float, width: float, height: float,
                z_front: float, depth: float) -> None:
    """券门：一个竖直的矩形洞口 + 上半圆拱，内部推进去一段暗面。"""
    mb = asm.mb(mat)
    half = width / 2.0
    straight = height - half
    z_back = z_front - depth
    # 两侧门洞壁
    mb.add_quad((x - half, y0, z_front), (x - half, y0, z_back),
                (x - half, y0 + straight, z_back), (x - half, y0 + straight, z_front))
    mb.add_quad((x + half, y0, z_back), (x + half, y0, z_front),
                (x + half, y0 + straight, z_front), (x + half, y0 + straight, z_back))
    # 顶部内壁（拱内凹进）
    mb.add_quad((x - half, y0 + straight, z_back), (x - half, y0 + straight, z_front),
                (x + half, y0 + straight, z_front), (x + half, y0 + straight, z_back),
                nrm=(0.0, -1.0, 0.0))
    # 内部背板
    mb.add_quad((x - half, y0, z_back), (x + half, y0, z_back),
                (x + half, y0 + height, z_back), (x - half, y0 + height, z_back))
    # 拱圈：用扇面拼出厚拱边
    segments = 16
    for i in range(segments):
        a0 = math.pi * i / segments
        a1 = math.pi * (i + 1) / segments
        p0 = (x - half * math.cos(a0), y0 + straight + half * math.sin(a0), z_front)
        p1 = (x - half * math.cos(a1), y0 + straight + half * math.sin(a1), z_front)
        q0 = (p0[0], p0[1], z_back)
        q1 = (p1[0], p1[1], z_back)
        mb.add_quad(p0, p1, q1, q0)


def dougong_band(asm, mat: str, x0: float, x1: float, z0: float, z1: float, y: float,
                 height: float, pitch: float = 2.2) -> None:
    """檐下的斗拱带：一圈向外叠出的小方块，远看就是那层繁复的木构阴影。"""
    mb = asm.mb(mat)
    tiers = 3
    for t in range(tiers):
        out = 0.28 * (t + 1)
        h = height / tiers
        yy = y + t * h + h / 2.0
        inset = 0.12 * (tiers - t)
        mb.add_box(((x0 + x1) / 2.0, yy, z1 + out), (abs(x1 - x0) + out * 2, h * 0.7, 0.5))
        mb.add_box(((x0 + x1) / 2.0, yy, z0 - out), (abs(x1 - x0) + out * 2, h * 0.7, 0.5))
        mb.add_box((x0 - out, yy, (z0 + z1) / 2.0), (0.5, h * 0.7, abs(z1 - z0) + out * 2))
        mb.add_box((x1 + out, yy, (z0 + z1) / 2.0), (0.5, h * 0.7, abs(z1 - z0) + out * 2))
        del inset
    # 竖向的小斗
    span = abs(x1 - x0)
    count = max(2, int(span / pitch))
    for i in range(count + 1):
        x = x0 + span * i / count
        mb.add_box((x, y + height * 0.5, z1 + 0.45), (0.34, height, 0.34))
        mb.add_box((x, y + height * 0.5, z0 - 0.45), (0.34, height, 0.34))


def hip_roof(asm, mat: str, cx: float, cz: float, y_eave: float, half_w: float, half_d: float,
             rise: float, rows: int = 16, cols: int = 26, corner_lift: float = 1.1,
             taper: float = 0.55) -> None:
    """庑殿式屋面：前后两坡在正脊相交，两侧自然收成戗脊。

    屋面曲线用 t**1.6 —— 靠近檐口平缓、靠近正脊陡，这是中式屋顶的关键轮廓，
    再叠一个只在角部生效的上翘项，就是那个飞檐。
    """
    mb = asm.mb(mat)
    for side in (1.0, -1.0):
        surface: list[list[Vec3]] = []
        for r in range(rows + 1):
            t = r / rows
            y = y_eave + rise * (t ** 1.6)
            hw = half_w * (1.0 - taper * t)
            hd = half_d * (1.0 - t) ** 1.05
            pts: list[Vec3] = []
            for c in range(cols + 1):
                u = -1.0 + 2.0 * c / cols
                lift = corner_lift * (abs(u) ** 5.0) * ((1.0 - t) ** 3.0)
                pts.append((cx + u * hw, y + lift, cz + side * hd))
            surface.append(pts)
        mb.add_grid_surface(surface, flip=(side < 0))

    # 四条戗脊：沿着屋面那条斜边一段段贴上去，这层线一加，屋顶立刻不像一块帆布
    ridge_mb = asm.mb("roof_ridge")

    def hip_point(sx: float, sz: float, t: float) -> Vec3:
        y = y_eave + rise * (t ** 1.6) + corner_lift * ((1.0 - t) ** 3.0)
        x = cx + sx * half_w * (1.0 - taper * t)
        z = cz + sz * half_d * ((1.0 - t) ** 1.05)
        return (x, y + 0.12, z)

    steps = 8
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            for k in range(steps):
                t0 = 0.2 + 0.8 * k / steps
                t1 = 0.2 + 0.8 * (k + 1) / steps
                ridge_mb.add_segment(hip_point(sx, sz, t0), hip_point(sx, sz, t1), 0.20, 0.22)


def ridge(asm, mat: str, x0: float, x1: float, y: float, z: float, thickness: float = 0.55,
          height: float = 0.85) -> None:
    mb = asm.mb(mat)
    mb.add_box(((x0 + x1) / 2.0, y + height / 2.0, z), (abs(x1 - x0), height, thickness))
    # 脊两端的小吻兽
    for x in (x0, x1):
        mb.add_box((x, y + height * 0.9, z), (0.7, 1.1, 0.6))


def stairs(asm, mat: str, cx: float, z_front: float, y0: float, width: float, steps: int,
           depth: float, rise: float) -> None:
    mb = asm.mb(mat)
    step_depth = depth / steps
    for i in range(steps):
        h = rise * (steps - i)
        z = z_front + step_depth * i
        mb.add_box((cx, y0 + h / 2.0, z + step_depth / 2.0), (width, h, step_depth), skip_bottom=False)


def door_leaves(asm, mat: str, x_center: float, y0: float, width: float, height: float,
                z: float, leaves: int = 4) -> None:
    mb = asm.mb(mat)
    leaf_w = width / leaves
    for i in range(leaves):
        x = x_center - width / 2.0 + leaf_w * (i + 0.5)
        mb.add_box((x, y0 + height / 2.0, z), (leaf_w * 0.92, height, 0.22))
    # 门钉
    rows, cols = 5, 4
    nail = asm.mb("gold")
    for r in range(rows):
        for c in range(cols):
            x = x_center - width / 2.0 + leaf_w * (c + 0.5)
            y = y0 + height * (0.28 + 0.11 * r)
            nail.add_cylinder((x, y, z + 0.16), 0.11, 0.12, segments=8, top=True)


def lattice_window(asm, mat: str, x_center: float, y0: float, width: float, height: float,
                   z: float) -> None:
    mb = asm.mb(mat)
    mb.add_box((x_center, y0 + height / 2.0, z), (width, height, 0.18))
    bars = asm.mb("gold")
    count = max(3, int(width / 0.9))
    for i in range(count + 1):
        x = x_center - width / 2.0 + width * i / count
        bars.add_box((x, y0 + height / 2.0, z + 0.14), (0.09, height, 0.12))
    rows = max(2, int(height / 1.1))
    for r in range(rows + 1):
        y = y0 + height * r / rows
        bars.add_box((x_center, y, z + 0.14), (width, 0.09, 0.12))


def huabiao(asm, mat: str, x: float, z: float, ground_y: float, height: float) -> None:
    """华表：汉白玉柱 + 云板 + 承露盘。"""
    mb = asm.mb(mat)
    mb.add_box((x, ground_y + 0.5, z), (2.6, 1.0, 2.6), skip_bottom=False)
    mb.add_cylinder((x, ground_y + height / 2.0, z), 0.62, height, segments=18)
    mb.add_cylinder((x, ground_y + height * 0.72, z), 1.35, 0.22, segments=18)
    mb.add_box((x, ground_y + height * 0.60, z), (4.2, 0.42, 0.34))
    mb.add_box((x, ground_y + height * 0.55, z), (0.34, 0.42, 4.2))
    mb.add_box((x, ground_y + height + 0.55, z), (1.5, 0.7, 0.9))


def lion(asm, mat: str, x: float, z: float, ground_y: float) -> None:
    """石狮，两三个盒子块面拼个剪影就够了。"""
    mb = asm.mb(mat)
    mb.add_box((x, ground_y + 0.45, z), (1.7, 0.9, 1.3), skip_bottom=False)
    mb.add_box((x, ground_y + 1.55, z - 0.1), (1.5, 1.3, 1.2))
    mb.add_box((x, ground_y + 2.45, z - 0.35), (1.1, 0.85, 1.0))
    mb.add_box((x, ground_y + 2.55, z + 0.25), (0.9, 0.7, 0.6))


def door_leaf(asm, mat: str, hinge_x: float, y0: float, width: float, height: float,
              hinge_z: float, side: int) -> None:
    """单扇城门板，以铰链为原点建模，开门时绕铰链 Y 轴旋转。

    side=-1 左扇（门板向 +x 展开），side=+1 右扇（向 -x 展开）。
    门板所有部件都归到 mat 批次，开门时整体随铰链转。
    """
    mb = asm.mb(mat)
    cx = -side * width / 2.0
    # 门板主体
    mb.add_box((hinge_x + cx, y0 + height / 2.0, hinge_z), (width, height, 0.18))
    # 上下横档 + 中横档
    for fy in (0.14, height * 0.5, height - 0.14):
        mb.add_box((hinge_x + cx, y0 + fy, hinge_z), (width, 0.24, 0.24))
    # 门钉：两列五行
    for r in range(5):
        for c in range(2):
            nx = hinge_x - side * width * (0.30 + 0.40 * c)
            ny = y0 + height * (0.24 + 0.13 * r)
            mb.add_cylinder((nx, ny, hinge_z + 0.13), 0.12, 0.12, segments=8, top=True)


def hall_interior(asm, floor_y: float, hall_w: float, hall_d: float) -> None:
    """大殿一层内部陈设：御座台基、宝座、屏风、匾额、香炉、礼器与两侧案几。

    floor_y 是殿内地面标高；大殿中心在 (0, 0)，正门朝 +Z，后墙在 -Z。
    """
    hw, hd = hall_w / 2.0, hall_d / 2.0

    # —— 御座台基（两层汉白玉须弥座）——
    parts = asm.mb("marble")
    parts.add_box((0.0, floor_y + 0.27, -hd + 4.2), (7.4, 0.54, 3.8))
    parts.add_box((0.0, floor_y + 0.62, -hd + 4.0), (5.6, 0.34, 2.8))
    # 台前两步踏步
    parts.add_box((0.0, floor_y + 0.14, -hd + 6.6), (3.4, 0.28, 0.8))
    parts.add_box((0.0, floor_y + 0.30, -hd + 6.1), (2.6, 0.30, 0.7))

    # —— 宝座：木座 + 靠背 + 金扶手 ——
    wood = asm.mb("wood_dark")
    wood.add_box((0.0, floor_y + 1.15, -hd + 3.6), (2.3, 0.62, 1.5))
    wood.add_box((0.0, floor_y + 2.05, -hd + 4.25), (2.3, 1.7, 0.35))
    wood.add_box((0.0, floor_y + 2.95, -hd + 4.25), (1.7, 0.35, 0.4))
    gold = asm.mb("gold")
    for sx in (-1.0, 1.0):
        gold.add_box((sx * 1.15, floor_y + 1.55, -hd + 3.6), (0.18, 0.35, 1.5))
        gold.add_box((sx * 1.15, floor_y + 1.25, -hd + 4.3), (0.18, 0.95, 0.18))
    gold.add_box((0.0, floor_y + 1.50, -hd + 3.6), (1.8, 0.12, 1.1))

    # —— 屏风：宝座后七扇，红木框 + 金面 ——
    screen_z = -hd + 1.4
    wood.add_box((0.0, floor_y + 2.4, screen_z), (7.0, 4.2, 0.22))
    for i in range(8):
        x = -3.5 + 7.0 * i / 7.0
        gold.add_box((x, floor_y + 2.4, screen_z + 0.13), (0.12, 4.2, 0.06))
    for ry in (0.8, 2.4, 4.0):
        gold.add_box((0.0, floor_y + ry, screen_z + 0.13), (7.0, 0.12, 0.06))

    # —— 匾额：梁下横匾 ——
    gold.add_box((0.0, floor_y + 6.6, screen_z + 0.15), (4.6, 1.1, 0.16))
    wood.add_box((0.0, floor_y + 6.6, screen_z + 0.06), (4.2, 0.8, 0.12))

    # —— 香炉：御座两侧铜鼎 ——
    bronze = asm.mb("bronze")
    for sx in (-1.0, 1.0):
        cx = sx * 5.6
        cz = -hd + 3.2
        bronze.add_cylinder((cx, floor_y + 0.95, cz), 0.72, 1.1, segments=12, top=True)
        bronze.add_cylinder((cx, floor_y + 1.62, cz), 0.55, 0.28, segments=12, top=True)
        for k in range(3):
            a = 2.0 * math.pi * k / 3.0
            bronze.add_segment((cx + 0.45 * math.cos(a), floor_y + 0.1, cz + 0.45 * math.sin(a)),
                               (cx, floor_y + 0.55, cz), 0.10, 0.10)
        for sx2 in (-1.0, 1.0):
            bronze.add_segment((cx + sx2 * 0.72, floor_y + 1.45, cz),
                               (cx + sx2 * 1.0, floor_y + 1.75, cz), 0.07, 0.07)

    # —— 两侧礼器铜柱 + 靠墙案几 ——
    for sx in (-1.0, 1.0):
        bx = sx * (hw - 4.0)
        bronze.add_cylinder((bx, floor_y + 1.3, -hd + 5.0), 0.42, 2.6, segments=12, top=True)
        bronze.add_cylinder((bx, floor_y + 2.7, -hd + 5.0), 0.62, 0.25, segments=12, top=True)
        wood.add_box((bx, floor_y + 0.55, 0.0), (1.6, 0.4, 3.2))
        for leg in (-1.0, 1.0):
            wood.add_box((bx + leg * 0.65, floor_y + 0.25, 0.0), (0.16, 0.5, 0.16))


def gate_corridor(asm, mat_wall: str, mat_floor: str, x_half: float, z_back: float,
                   front_z: float, y0: float, height: float) -> None:
    """主门洞进去的一段城台内部走廊：两侧墙、地面、顶盖、尽头墙。"""
    depth = front_z - z_back
    zc = (z_back + front_z) / 2.0
    for sx in (-1.0, 1.0):
        asm.mb(mat_wall).add_box((sx * x_half, y0 + height / 2.0, zc),
                                 (0.4, height, depth))
    asm.mb(mat_floor).add_box((0.0, y0 + 0.1, zc), (x_half * 2.0, 0.2, depth))
    asm.mb(mat_floor).add_box((0.0, y0 + height - 0.1, zc), (x_half * 2.0, 0.2, depth))
    # 尽头墙已去掉：主门走廊贯通城台，可一直走到城后


def gallery(asm, floor2_y: float, hw: float, hd: float) -> None:
    """二层回廊：大殿四周内圈楼板，中央留天井俯瞰一层。

    floor2_y 是二层楼板地面标高。
    """
    fw = hw / 2.0 - 3.0
    fd = hd / 2.0 - 0.4   # 贴到侧/后墙
    t = 0.25
    side_w = 4.0          # 左右沿板宽（接楼梯）
    front_d = 3.0         # 前后沿板深
    slab = asm.mb("wood_dark")
    # 前后沿
    slab.add_box((0.0, floor2_y - t / 2.0, fd - front_d / 2.0), (fw * 2.0, t, front_d))
    slab.add_box((0.0, floor2_y - t / 2.0, -fd + front_d / 2.0), (fw * 2.0, t, front_d))
    # 左右沿（楼梯侧加宽到 4 m）
    slab.add_box((fw - side_w / 2.0, floor2_y - t / 2.0, 0.0), (side_w, t, (fd - front_d) * 2.0))
    slab.add_box((-fw + side_w / 2.0, floor2_y - t / 2.0, 0.0), (side_w, t, (fd - front_d) * 2.0))

    # 天井四周木栏杆
    rail = asm.mb("wood_beam")
    rh = 1.0
    ix = fw - side_w
    iz = fd - front_d
    for z in (iz, -iz):
        rail.add_box((0.0, floor2_y + rh * 0.5, z), (ix * 2.0, rh * 0.14, 0.16))
        rail.add_box((0.0, floor2_y + rh * 0.85, z), (ix * 2.0, 0.12, 0.16))
    for x in (ix, -ix):
        rail.add_box((x, floor2_y + rh * 0.5, 0.0), (0.16, rh * 0.14, iz * 2.0))
        rail.add_box((x, floor2_y + rh * 0.85, 0.0), (0.16, 0.12, iz * 2.0))


def interior_stair(asm, x_center: float, z_start: float, z_end: float,
                   y0: float, y1: float, width: float, steps: int) -> None:
    """殿内直跑楼梯：从一层 y0 沿 z 方向逐级上到二层 y1。"""
    mb = asm.mb("wood_dark")
    dz = (z_end - z_start) / steps
    rise = (y1 - y0) / steps
    for i in range(steps):
        z = z_start + dz * (i + 0.5)
        h = rise * (i + 1)
        mb.add_box((x_center, y0 + h / 2.0, z), (width, h, abs(dz)))
    # 两侧扶手梁
    for sx in (-1.0, 1.0):
        mb.add_segment((x_center + sx * width / 2.0, y0 + 0.9, z_start),
                       (x_center + sx * width / 2.0, y1 + 0.9, z_end), 0.09, 0.09)
