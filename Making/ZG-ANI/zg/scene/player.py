"""第一人称行走控制器，照《我的世界》的手感来：

- WASD 平移，鼠标转视角，空格跳，Shift 潜行（走路变慢、视角变低）
- 双击 W 或者按住 Ctrl 冲刺
- F 切换飞行（飞行时空格上升、Shift 下降）
- 有重力、有落地、有台阶自动抬脚、撞墙会被挡住

不调用任何物理引擎，全是十几行向量运算。
"""

from __future__ import annotations

import math

import numpy as np

from ..model import site
from ..model.dims import DIMS
from ..model.terrain import ground_height
from .camera import CameraState

WALK_SPEED = 12.5
SPRINT_SPEED = 24.0
SNEAK_SPEED = 4.4
FLY_SPEED = 44.0
FLY_SPRINT_SPEED = 96.0
GRAVITY = 30.0
JUMP_SPEED = 9.6
STEP_HEIGHT = 0.75
PLAYER_RADIUS = 0.32
EYE_HEIGHT = 2.0            # 你要求的两米视高
SNEAK_EYE_HEIGHT = 1.55

# MC 风格固定步长：每秒 20 tick，每 tick 0.05 s，物理与渲染帧率解耦
TICK_RATE = 20
TICK_DT = 1.0 / TICK_RATE


def _boxes(door_open: bool = False) -> list[tuple[float, float, float, float, float, float]]:
    pw, pd, ph = DIMS["podium_width"], DIMS["podium_depth"], DIMS["podium_height"]
    margin, th = DIMS["terrace_margin"], DIMS["terrace_height"]
    hw, hd = DIMS["hall_width"], DIMS["hall_depth"]
    half_w = DIMS["arches"][0]["width"] / 2.0
    hf = th + ph + 0.25 + 0.2 + 0.5          # 大殿一层地面
    f2 = hf + 5.0                            # 二层回廊地面
    h_top = hf + DIMS["hall_column_height"]
    fw = hw / 2.0 - 3.0
    fd = hd / 2.0 - 0.4
    side_w = 4.0
    front_d = 3.0
    walls = [
        # 台基外围台阶层
        (-pw / 2 - margin, pw / 2 + margin, -pd / 2 - margin, pd / 2 + margin, -1.0, th + 0.02),
        # 台基主体：左、右两块实体，中间留出主门走廊通道
        (-pw / 2, -half_w, -pd / 2, pd / 2, th, th + ph),
        (half_w, pw / 2, -pd / 2, pd / 2, th, th + ph),
        # 走廊贯通：尽头墙已移除，主门可一直走到城后
        # —— 大殿一层外墙（内部留空，可进去走动；二层暂不开放） ——
        # 后墙
        (-hw / 2, hw / 2, -hd / 2 + 0.2, -hd / 2 + 0.9, hf, h_top),
        # 左右侧墙
        (-hw / 2 - 0.35, -hw / 2 + 0.35, -hd / 2 + 0.6, hd / 2 - 0.6, hf, h_top),
        (hw / 2 - 0.35, hw / 2 + 0.35, -hd / 2 + 0.6, hd / 2 - 0.6, hf, h_top),
        # 前墙两侧窗段，中央五间门洞放开
        (-hw / 2, -10.0, hd / 2 - 0.9, hd / 2 - 0.2, hf, h_top),
        (10.0, hw / 2, hd / 2 - 0.9, hd / 2 - 0.2, hf, h_top),
        # —— 一层回廊投影围挡：防止一层玩家误踩上二层板（右沿楼梯口留空） ——
        (-fw, fw, -fd, -fd + front_d, hf, f2),
        (-fw, fw, fd - front_d, fd, hf, f2),
        (-fw, -fw + side_w, -(fd - front_d), fd - front_d, hf, f2),
        (fw - side_w, 21.5, -(fd - front_d), fd - front_d, hf, f2),
        (24.5, fw, -(fd - front_d), fd - front_d, hf, f2),
    ]
    if not door_open:
        # 关门时，主门洞正面一块封板挡住
        walls.append((-half_w, half_w, pd / 2 - 0.6, pd / 2, th, th + DIMS["arches"][0]["height"]))
    walls.extend(site.obstacles())      # 河岸栏杆、桥栏杆
    return walls


class PlayerController:
    def __init__(self, position=(0.0, 0.0, 112.0), yaw: float = math.pi, pitch: float = -0.03) -> None:
        self.position = np.array(position, dtype=np.float64)   # 脚底位置
        self.yaw = yaw
        self.pitch = pitch
        self.velocity_y = 0.0
        self.on_ground = True
        self.fly = False
        self.sprinting = False
        self.sneaking = False
        self.door_open = False
        self._boxes = _boxes(self.door_open)
        self.speed_scale = 1.0      # 窗口里 Ctrl+滚轮 拧的那个倍率
        self._last_forward_press = -10.0
        self._bob = 0.0            # 走路起伏的相位累积

    def set_door(self, open_door: bool) -> None:
        """门开合状态同步，重建碰撞盒：开门放开门洞封板，关门封上。"""
        self.door_open = open_door
        self._boxes = _boxes(self.door_open)

    # —— 视角 ——
    def look(self, dx: float, dy: float, sensitivity: float = 0.0022) -> None:
        self.yaw -= dx * sensitivity
        self.pitch -= dy * sensitivity
        limit = math.radians(89.0)
        self.pitch = max(-limit, min(limit, self.pitch))

    def direction(self) -> np.ndarray:
        cos_p = math.cos(self.pitch)
        return np.array([math.sin(self.yaw) * cos_p, math.sin(self.pitch), math.cos(self.yaw) * cos_p])

    def eye_position(self) -> np.ndarray:
        height = SNEAK_EYE_HEIGHT if self.sneaking else EYE_HEIGHT
        # 走路的轻微上下起伏，站住/飞行时不动
        bob = math.sin(self._bob * 5.2) * 0.045 if not self.fly else 0.0
        return self.position + np.array([0.0, height + bob, 0.0])

    def camera_state(self, fov: float = 72.0, fade: float = 1.0) -> CameraState:
        eye = self.eye_position()
        target = eye + self.direction()
        if self.sprinting and not self.fly:
            fov += 3.5          # 冲刺时视野略微拉开，跟 MC 的疾跑一样
        return CameraState(eye=tuple(eye), target=tuple(target), fov=fov, fade=fade)

    # —— 移动 ——
    def _blocked(self, x: float, y: float, z: float) -> bool:
        r = PLAYER_RADIUS
        head = y + EYE_HEIGHT
        for x0, x1, z0, z1, y0, y1 in self._boxes:
            if x + r > x0 and x - r < x1 and z + r > z0 and z - r < z1 and head > y0 and y + 0.05 < y1:
                return True
        return False

    def _try_move(self, dx: float, dz: float) -> None:
        """分轴尝试，撞墙时还能沿墙滑；过不去就试着抬脚上台阶。"""
        x, y, z = self.position
        for axis in (0, 1):
            step = (dx, 0.0) if axis == 0 else (0.0, dz)
            nx, nz = x + step[0], z + step[1]
            if not self._blocked(nx, y, nz):
                x, z = nx, nz
                continue
            if not self.fly:
                lifted = ground_height(nx, nz)
                if lifted - y <= STEP_HEIGHT and not self._blocked(nx, lifted, nz):
                    y = lifted
                    x, z = nx, nz
        self.position[0] = x
        self.position[1] = y
        self.position[2] = z

    def update(self, keys: dict[str, bool], now: float) -> None:
        # 固定步长物理：每 tick 0.05 s，碰撞逐盒在 CPU 上检测
        dt = TICK_DT
        self.sneaking = bool(keys.get("sneak")) and not self.fly

        forward = (1.0 if keys.get("forward") else 0.0) - (1.0 if keys.get("back") else 0.0)
        strafe = (1.0 if keys.get("right") else 0.0) - (1.0 if keys.get("left") else 0.0)

        if keys.get("forward") and not self._was_forward:
            if now - self._last_forward_press < 0.32:
                self.sprinting = True
            self._last_forward_press = now
        if not keys.get("forward"):
            self.sprinting = False
        self._was_forward = bool(keys.get("forward"))
        if keys.get("sprint") or keys.get("forward") and self.sprinting:
            self.sprinting = True

        if self.fly:
            speed = FLY_SPRINT_SPEED if (self.sprinting or keys.get("sprint")) else FLY_SPEED
        elif self.sneaking:
            speed = SNEAK_SPEED
        elif self.sprinting or keys.get("sprint"):
            speed = SPRINT_SPEED
        else:
            speed = WALK_SPEED

        speed *= self.speed_scale

        if forward or strafe:
            yaw = self.yaw
            fwd = np.array([math.sin(yaw), 0.0, math.cos(yaw)])
            right = np.array([-math.cos(yaw), 0.0, math.sin(yaw)])
            move = fwd * forward + right * strafe
            norm = np.linalg.norm(move)
            if norm > 1e-6:
                move = move / norm * speed * dt
                if not self.fly and self.on_ground:
                    self._bob += speed * dt
                self._try_move(float(move[0]), float(move[2]))

        if self.fly:
            rise = (1.0 if keys.get("jump") else 0.0) - (1.0 if keys.get("sneak") else 0.0)
            self.position[1] += rise * speed * dt
            self.velocity_y = 0.0
            return

        floor = ground_height(float(self.position[0]), float(self.position[2]))
        self.velocity_y -= GRAVITY * dt
        self.position[1] += self.velocity_y * dt

        if keys.get("jump") and self.on_ground:
            self.velocity_y = JUMP_SPEED
            self.on_ground = False

        # 只在往下掉的时候才落地，否则起跳的这一帧会被立刻按回地面
        if self.position[1] <= floor and self.velocity_y <= 0.0:
            self.position[1] = floor
            self.velocity_y = 0.0
            self.on_ground = True
        else:
            self.on_ground = False

    # 纳秒级计时用得上
    _was_forward = False
