"""开场镜头：从高空远处压下来，落到天安门正前方。

路径用二次贝塞尔（不用直线），这样推进的时候会有一点弧线，像真的航拍运镜；
缓动走 easeInOutCubic，起步和收尾都不生硬。动画结束后镜头不会定格，
而是留一个极慢的呼吸式漂移，画面才不像截图。
"""

from __future__ import annotations

import math

from .camera import CameraState

P0 = (-128.0, 92.0, 392.0)     # 起点：高空左后方
P1 = (-34.0, 56.0, 246.0)       # 控制点：往下压，带一点横向弧
P2 = (0.0, 27.0, 112.0)         # 终点：城门正前方

T0 = (0.0, 24.0, 0.0)
T1 = (0.0, 25.0, 0.0)
T2 = (0.0, 25.0, 0.0)

FOV_START = 54.0
FOV_END = 41.0


def ease_in_out_cubic(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 4.0 * t * t * t if t < 0.5 else 1.0 - pow(-2.0 * t + 2.0, 3.0) / 2.0


def _bezier(p0, p1, p2, t: float) -> tuple[float, float, float]:
    u = 1.0 - t
    return (
        u * u * p0[0] + 2.0 * u * t * p1[0] + t * t * p2[0],
        u * u * p0[1] + 2.0 * u * t * p1[1] + t * t * p2[1],
        u * u * p0[2] + 2.0 * u * t * p1[2] + t * t * p2[2],
    )


class OpeningShot:
    def __init__(self, duration: float = 7.5, fade_in: float = 1.2) -> None:
        self.duration = max(duration, 0.1)
        self.fade_in = max(fade_in, 0.0)

    def fade(self, time: float) -> float:
        if self.fade_in <= 0.0:
            return 1.0
        k = max(0.0, min(1.0, time / self.fade_in))
        return k * k * (3.0 - 2.0 * k)

    def sample(self, time: float) -> CameraState:
        raw = time / self.duration
        t = ease_in_out_cubic(min(raw, 1.0))
        eye = _bezier(P0, P1, P2, t)
        target = _bezier(T0, T1, T2, t)
        fov = FOV_START + (FOV_END - FOV_START) * t

        # 收尾之后的手持呼吸感
        idle = max(0.0, time - self.duration)
        sway = 0.35 * math.sin(idle * 0.55) + 0.18 * math.sin(idle * 1.27 + 1.1)
        bob = 0.22 * math.sin(idle * 0.83 + 0.4)
        drift = 1.6 * math.sin(idle * 0.21)
        eye = (eye[0] + sway, eye[1] + bob, eye[2] - drift)
        target = (target[0] + sway * 0.4, target[1] + bob * 0.5, target[2])

        return CameraState(eye=eye, target=target, fov=fov, fade=self.fade(time))
