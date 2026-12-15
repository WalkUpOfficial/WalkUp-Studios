"""行走逻辑自检（不碰 GL）：撞墙、上台阶、跳跃、冲刺、飞行。

    python tools/test_player.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from zg.log import get_logger  # noqa: E402
from zg.model.dims import DIMS  # noqa: E402
from zg.model.terrain import ground_height  # noqa: E402
from zg.scene.player import PlayerController, TICK_DT  # noqa: E402

log = get_logger("zg.test")


def run(player: PlayerController, keys: dict[str, bool], seconds: float, t0: float = 0.0) -> float:
    t = t0
    end = t0 + seconds
    while t < end:
        player.update(keys, t)
        t += TICK_DT
    return t


def main() -> int:
    fails = 0

    def check(name: str, ok: bool, detail: str) -> None:
        nonlocal fails
        fails += 0 if ok else 1
        log.info("%s %s — %s", "OK  " if ok else "FAIL", name, detail)

    # 1) 站在广场上会落到地面
    p = PlayerController(position=(0.0, 30.0, 200.0))
    run(p, {}, 2.0)
    floor = ground_height(0.0, 200.0)
    check("自由落体落地", p.on_ground and abs(p.position[1] - floor) < 0.02,
          f"y={p.position[1]:.3f} 地面={floor:.3f}")

    # 2) 一直往前走到城台被挡住（城台高 11m，爬不上去）
    p = PlayerController(position=(0.0, 0.0, 220.0), yaw=3.14159)
    run(p, {"forward": True}, 90.0)
    check("撞上城台停住", p.position[2] > -DIMS["podium_depth"] / 2 - 1.0,
          f"走到 z={p.position[2]:.2f}")

    # 3) 台阶自动抬脚：从广场走向 3.5m 高的台阶区
    p = PlayerController(position=(0.0, 0.0, 200.0), yaw=3.14159)
    y0 = p.position[1]
    run(p, {"forward": True}, 60.0)
    check("走上台阶与须弥座", p.position[1] > y0 + 1.0, f"y {y0:.2f} → {p.position[1]:.2f}")

    # 4) 跳一下能离地
    p = PlayerController(position=(0.0, ground_height(0.0, 200.0), 200.0))
    run(p, {}, 0.2)
    peak = p.position[1]
    run(p, {"jump": True}, TICK_DT)
    for _ in range(30):
        p.update({}, 1.0)
        peak = max(peak, p.position[1])
    check("跳跃", peak > ground_height(0.0, 200.0) + 0.5, f"最高离地 {peak - ground_height(0.0, 200.0):.2f} m")

    # 5) 冲刺比走路快
    a = PlayerController(position=(0.0, 0.0, 300.0), yaw=3.14159)
    z0 = a.position[2]
    run(a, {"forward": True}, 3.0)
    walk_dz = abs(a.position[2] - z0)
    b = PlayerController(position=(0.0, 0.0, 300.0), yaw=3.14159)
    run(b, {"forward": True, "sprint": True}, 3.0)
    sprint_dz = abs(b.position[2] - z0)
    check("冲刺更快", sprint_dz > walk_dz * 1.15, f"走路 {walk_dz:.1f} m / 冲刺 {sprint_dz:.1f} m")

    # 6) 飞行能升空
    p = PlayerController(position=(0.0, 0.0, 200.0), yaw=3.14159)
    run(p, {"jump": True}, 0.5)
    run(p, {"jump": True, "fly": True}, 0.1)   # 飞行由窗口按 F 切，这里直接置位
    p.fly = True
    y_before = p.position[1]
    run(p, {"jump": True}, 1.0)
    check("飞行上升", p.position[1] > y_before + 5.0, f"y {y_before:.1f} → {p.position[1]:.1f}")

    log.info("---- %s：%d 项失败 ----", "全部通过" if fails == 0 else "有失败", fails)
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
