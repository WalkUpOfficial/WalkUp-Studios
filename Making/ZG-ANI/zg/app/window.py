"""Qt 窗口：QOpenGLWidget 里接管 Qt 的 GL 上下文，每帧推进物理 + 渲染。

两种视角：
- 开场镜头（默认，播那一遍推进运镜）
- 行走模式（按 WASD 或点一下画面就切进去，手感和《我的世界》一致）
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import moderngl
from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtOpenGLWidgets import QOpenGLWidget

from ..config import Config
from ..gfx.renderer import Renderer
from ..log import get_logger
from ..model.dims import DIMS
from ..scene.player import PlayerController, TICK_DT
from .splash import Splash

log = get_logger(__name__)

KEYMAP = {
    QtCore.Qt.Key.Key_W: "forward",
    QtCore.Qt.Key.Key_Up: "forward",
    QtCore.Qt.Key.Key_S: "back",
    QtCore.Qt.Key.Key_Down: "back",
    QtCore.Qt.Key.Key_A: "left",
    QtCore.Qt.Key.Key_Left: "left",
    QtCore.Qt.Key.Key_D: "right",
    QtCore.Qt.Key.Key_Right: "right",
    QtCore.Qt.Key.Key_Space: "jump",
    QtCore.Qt.Key.Key_Shift: "sneak",
    QtCore.Qt.Key.Key_Control: "sprint",
}
MOVE_ACTIONS = {"forward", "back", "left", "right", "jump"}


class GLWindow(QOpenGLWidget):
    firstFrame = QtCore.pyqtSignal()

    def __init__(self, config_path: Path, bundle_dir: Path, progress=None) -> None:
        super().__init__()
        self.setWindowTitle("ZG-ANI · 天安门（硬件 PBR 实时渲染）")
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.config = Config(config_path)
        self.bundle_dir = Path(bundle_dir)
        self.renderer: Renderer | None = None
        self._progress = progress          # 加载卡片：text, 0~1, hint

        self._smoke = os.environ.get("ZG_ANI_SMOKE", "")   # "1"=开场帧校验，"2"=行走模式校验
        self._frames = 0
        self._keys: dict[str, bool] = {}
        self._captured = False
        self._walk_mode = False
        self._fov = 55.0            # 垂直 55°，接近人眼/相机长焦，广场不再被拉成广角畸变
        self.speed_scale = 1.0
        self._last_jump_press = -10.0
        self._fps = 0.0
        self._frame_ms = 0.0
        self._tick_acc = 0.0
        self.player = PlayerController()

        self.clock = QtCore.QElapsedTimer()
        self.clock.start()
        self.frame_clock = QtCore.QElapsedTimer()
        self.frame_clock.start()

        self.timer = QtCore.QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.update)
        self.timer.start()

    # —— GL 生命周期 ——
    def initializeGL(self) -> None:
        if self._progress is not None:
            self._progress("请求 OpenGL 上下文", 0.06, "OpenGL 3.3 Core")
        self.ctx = moderngl.create_context(require=330)
        dpr = self.devicePixelRatioF()
        size = (max(1, int(self.width() * dpr)), max(1, int(self.height() * dpr)))
        log.info("创建 GL 上下文，初始尺寸 %dx%d（DPR %.2f）", size[0], size[1], dpr)
        self.renderer = Renderer(self.ctx, size, self.config, self.bundle_dir, progress=self._progress)

    def resizeGL(self, w: int, h: int) -> None:
        if self.renderer is None:
            return
        dpr = self.devicePixelRatioF()
        self.renderer.resize(max(1, int(w * dpr)), max(1, int(h * dpr)))

    def paintGL(self) -> None:
        if self.renderer is None:
            return
        dt = self.frame_clock.restart() / 1000.0
        now = self.clock.elapsed() / 1000.0

        # FPS：指数平滑，不要数字乱跳
        self._frame_ms = self._frame_ms * 0.9 + dt * 1000.0 * 0.1
        instant = 1.0 / max(dt, 1e-4)
        self._fps = instant if self._fps == 0.0 else self._fps * 0.9 + instant * 0.1

        if self._walk_mode:
            self.player.speed_scale = self.speed_scale
            # 固定步长物理：按 0.05 s/tick 补齐，渲染帧率不影响物理速度
            self._tick_acc += dt
            steps = 0
            while self._tick_acc >= TICK_DT and steps < 5:
                self.player.update(self._keys, now)
                self._tick_acc -= TICK_DT
                steps += 1
            if steps == 5:
                self._tick_acc = 0.0      # 掉帧后不追帧，避免螺旋卡死
            state = self.player.camera_state(self._fov, 1.0)
        else:
            self._tick_acc = 0.0
            state = None

        self.renderer.update_door(dt)

        # QOpenGLWidget 永远画在自己那块 FBO 上，ctx.screen（FBO 0）不是它，
        # 得把 Qt 当前绑定的 FBO 包一层交给渲染器。
        target = self.ctx.detect_framebuffer()
        self.renderer.render(now, target=target, state=state)
        self._draw_hud()

        self._frames += 1
        if self._frames == 1:
            # 第一帧真出图了，加载卡片可以退了
            if self._progress is not None:
                self._progress("首帧就绪", 1.0, "")
            self.firstFrame.emit()
        if self._walk_mode and self._frames % 8 == 0:
            p = self.player.position
            mode = "飞行" if self.player.fly else ("潜行" if self.player.sneaking else "行走")
            self.setWindowTitle(f"ZG-ANI · {mode} | X {p[0]:.0f}  Y {p[1]:.0f}  Z {p[2]:.0f}")
        if self._smoke == "2" and self._frames == 2:
            self._enter_walk_mode()
        if self._smoke and ((self._smoke == "1" and self._frames >= 3)
                            or (self._smoke == "2" and self._frames >= 150)):
            self._smoke = False
            self._snapshot()
            QtCore.QTimer.singleShot(120, QtWidgets.QApplication.quit)

    # —— 屏幕左上角的信息条 ——
    def _draw_hud(self) -> None:
        # 冒烟截图默认只留纯画面；设了 ZG_ANI_HUD=1 才把信息条也画进截图里
        if self._smoke and not os.environ.get("ZG_ANI_HUD"):
            return
        lines = [f"FPS {self._fps:5.0f}   {self._frame_ms:4.1f} ms"]
        if self._walk_mode:
            p = self.player.position
            mode = "飞行" if self.player.fly else ("潜行" if self.player.sneaking else "行走")
            lines.append(f"{mode}  X {p[0]:6.1f}  Y {p[1]:5.1f}  Z {p[2]:6.1f}")
            lines.append(f"速度 ×{self.speed_scale:.2f}   FOV {self._fov:.0f}")
        else:
            lines.append("开场镜头 · 点画面进入行走")

        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing, True)
        font = QtGui.QFont("Consolas")
        font.setPixelSize(13)
        font.setWeight(QtGui.QFont.Weight.DemiBold)
        painter.setFont(font)

        metrics = painter.fontMetrics()
        width = max(metrics.horizontalAdvance(line) for line in lines) + 20
        height = metrics.height() * len(lines) + 12
        box = QtCore.QRectF(14, 14, width, height)
        painter.setPen(QtCore.Qt.PenStyle.NoPen)
        painter.setBrush(QtGui.QColor(8, 12, 18, 150))
        painter.drawRoundedRect(box, 7, 7)
        painter.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 26), 1.0))
        painter.drawRoundedRect(box, 7, 7)

        for i, line in enumerate(lines):
            color = QtGui.QColor(236, 240, 246) if i == 0 else QtGui.QColor(198, 208, 220)
            if i == 0:
                color = QtGui.QColor(150, 234, 170) if self._fps > 50 else QtGui.QColor(246, 208, 132)
            painter.setPen(color)
            painter.drawText(QtCore.QPointF(24, 14 + 6 + metrics.ascent() + i * metrics.height()), line)
        painter.end()

    # —— 视角控制 ——
    def _enter_walk_mode(self) -> None:
        if self._walk_mode:
            return
        self._walk_mode = True
        # 从开场镜头的落点开始（高的地方会自然往下掉，Minecraft 那味儿）
        self.player.position[:] = (0.0, 27.0, 112.0)
        self.player.yaw = 3.14159
        self.player.pitch = -0.05
        self.player.velocity_y = 0.0
        log.info("进入行走模式：WASD 移动，空格跳，Shift 潜行，Ctrl/双击W 冲刺，F 飞行，鼠标看四周")
        self._capture_mouse(True)

    def _capture_mouse(self, on: bool) -> None:
        if self._smoke:
            return
        if on == self._captured:
            return
        self._captured = on
        if on:
            self.setCursor(QtCore.Qt.CursorShape.BlankCursor)
            self.grabMouse()
            QtGui.QCursor.setPos(self.mapToGlobal(self.rect().center()))
        else:
            self.releaseMouse()
            self.unsetCursor()
            self.setCursor(QtCore.Qt.CursorShape.CrossCursor)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        self.setFocus()
        self._enter_walk_mode()
        self._capture_mouse(True)
        if event.button() == QtCore.Qt.MouseButton.RightButton:
            self._try_interact_door()

    def _try_interact_door(self) -> None:
        """右键：准星对准主门时切换开合。射线和门洞平面求交，6 m 内才算命中。"""
        if self.renderer is None:
            return
        eye = self.player.eye_position()
        d = self.player.direction()
        if abs(d[2]) < 1e-4:
            return
        gate_z = DIMS["podium_depth"] / 2.0
        t = (gate_z - eye[2]) / d[2]
        if t <= 0.0 or t > 6.0:
            return
        x = eye[0] + d[0] * t
        y = eye[1] + d[1] * t
        half_w = DIMS["arches"][0]["width"] / 2.0
        gh = DIMS["arches"][0]["height"]
        y0 = DIMS["terrace_height"]
        if abs(x) <= half_w + 0.3 and y0 - 0.2 <= y <= y0 + gh + 0.3:
            opened = self.renderer.toggle_door()
            self.player.set_door(opened)
            log.info("主门 %s（右键交互）", "打开" if opened else "关闭")

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        if not self._captured or not self._walk_mode:
            return
        center = self.mapToGlobal(self.rect().center())
        pos = event.globalPosition().toPoint()
        dx = pos.x() - center.x()
        dy = pos.y() - center.y()
        if dx or dy:
            self.player.look(dx, dy)
            QtGui.QCursor.setPos(center)

    def wheelEvent(self, event: QtGui.QWheelEvent) -> None:
        step = event.angleDelta().y() / 120.0
        if event.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier:
            # Ctrl + 滚轮：调移动速度倍率，按住不动慢慢拧
            self.speed_scale = max(0.2, min(12.0, self.speed_scale * (1.12 ** step)))
            log.info("移动速度 ×%.2f", self.speed_scale)
        else:
            self._fov = max(35.0, min(100.0, self._fov - step * 3.0))

    # —— 键盘 ——
    def keyPressEvent(self, event: QtGui.QKeyEvent) -> None:
        key = event.key()
        if key in KEYMAP:
            action = KEYMAP[key]
            self._keys[action] = True
            if action in MOVE_ACTIONS and not event.isAutoRepeat():
                self._enter_walk_mode()
            if action == "jump" and not event.isAutoRepeat():
                # 跟 MC 一样：连按两下空格切飞行。窗口给到 0.55 s，
                # 手没那么快也能吃上；切换时不重置位置、不打断正在走的方向
                now = time.monotonic()
                if now - self._last_jump_press < 0.55:
                    self._last_jump_press = -10.0
                    if not self._walk_mode:
                        self._enter_walk_mode()
                    self.player.fly = not self.player.fly
                    self.player.velocity_y = 0.0
                    log.info("飞行模式（双击空格）：%s", "开" if self.player.fly else "关")
                else:
                    self._last_jump_press = now
                    if not self._walk_mode:
                        self._enter_walk_mode()
            return

        if key == QtCore.Qt.Key.Key_Escape:
            if self._captured:
                self._capture_mouse(False)
                log.info("已释放鼠标；再按 Esc 退回开场镜头")
            elif self._walk_mode:
                self._walk_mode = False
                self.clock.restart()
                self.setWindowTitle("ZG-ANI · 天安门（硬件 PBR 实时渲染）")
                log.info("退回开场镜头")
            else:
                self.close()
        elif key in (QtCore.Qt.Key.Key_R,):
            self._walk_mode = False
            self._capture_mouse(False)
            self.clock.restart()
            log.info("重播开场镜头")
        elif key == QtCore.Qt.Key.Key_F:
            if not event.isAutoRepeat():
                self._enter_walk_mode()
                self.player.fly = not self.player.fly
                log.info("飞行模式：%s", "开" if self.player.fly else "关")
        elif key == QtCore.Qt.Key.Key_F2 or key == QtCore.Qt.Key.Key_P:
            self._snapshot()
        elif key == QtCore.Qt.Key.Key_F11:
            self._toggle_fullscreen()
        else:
            super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QtGui.QKeyEvent) -> None:
        key = event.key()
        if key in KEYMAP:
            self._keys[KEYMAP[key]] = False
            return
        super().keyReleaseEvent(event)

    def _toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _snapshot(self) -> None:
        """F2 拍照：存到 screenshots 里，带时间戳，连拍不会互相覆盖。"""
        image = self.grabFramebuffer()
        folder = self.bundle_dir.parent / "screenshots"
        folder.mkdir(parents=True, exist_ok=True)
        stamp = QtCore.QDateTime.currentDateTime().toString("yyyyMMdd-HHmmss-zzz")
        out = folder / f"zg-{stamp}.png"
        if image.save(str(out)):
            log.info("已拍照: %s（%dx%d）", out, image.width(), image.height())
        else:
            log.error("截图保存失败: %s", out)

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        self._capture_mouse(False)
        super().closeEvent(event)


def run(root: Path) -> int:
    surface = QtGui.QSurfaceFormat()
    surface.setVersion(3, 3)
    surface.setProfile(QtGui.QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    surface.setDepthBufferSize(24)
    surface.setStencilBufferSize(8)
    surface.setSamples(4)
    surface.setSwapInterval(1)
    QtGui.QSurfaceFormat.setDefaultFormat(surface)

    app = QtWidgets.QApplication([])
    smoke = os.environ.get("ZG_ANI_SMOKE", "")

    # 起场景要编译着色器、造几何、上传网格，这期间给一张“正在加载”的卡片，别让人盯着一片白
    splash = None if smoke else Splash()
    started = time.perf_counter()
    if splash is not None:
        splash.show()
        splash.repaint()
        app.processEvents()

    window = GLWindow(root / "ResourceBundle" / "PBR.json", root / "ResourceBundle",
                      progress=None if splash is None else splash.stage_callback())
    window.resize(1600, 900)
    if splash is not None:
        window.setWindowOpacity(0.0)      # 先隐形，第一帧出来再淡入

    holder: dict[str, object] = {}

    def _reveal() -> None:
        """主窗口淡入 + 卡片淡出，只跑一次。"""
        if holder.get("revealed"):
            return
        holder["revealed"] = True
        anim = QtCore.QPropertyAnimation(window, b"windowOpacity", window)
        anim.setDuration(420)
        anim.setStartValue(window.windowOpacity())
        anim.setEndValue(1.0)
        anim.setEasingCurve(QtCore.QEasingCurve.Type.OutCubic)
        anim.start()
        holder["fade"] = anim
        if splash is not None:
            splash.fade_out(320)

    def _reveal_after_min_delay() -> None:
        # 快机器上首帧可能 0.4 秒就出来了，卡片闪一下反而像 bug，至少让它站够 0.9 秒
        remain = 0.9 - (time.perf_counter() - started)
        if remain > 0:
            QtCore.QTimer.singleShot(int(remain * 1000) + 10, _reveal)
        else:
            _reveal()

    if splash is not None:
        # 必须先连信号再 show：Windows 上有时候 show() 里就把第一帧画完了，
        # 信号早于 connect 发出去，窗口就会永远停在 opacity 0。
        window.firstFrame.connect(_reveal_after_min_delay)
        window.destroyed.connect(lambda *_: splash.close())

    window.show()
    window.setFocus()

    if splash is not None and window._frames >= 1:
        QtCore.QTimer.singleShot(0, _reveal_after_min_delay)

    log.info("窗口已打开：WASD 走动，鼠标看四周，空格跳，Shift 潜行，Ctrl 冲刺，F 飞行，F2 拍照，F11 全屏，Esc 释放/退回")
    return app.exec()
