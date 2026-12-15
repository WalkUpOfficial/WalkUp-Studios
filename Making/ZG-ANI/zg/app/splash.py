"""启动时的加载窗口。

起程序到第一帧出来之间要编译着色器、造几何、上传网格，两秒多，这段时间不能是一片白窗口。
这块卡片是纯 QPainter 手绘的：暗色磨砂底、金线、环形进度、逐条换的阶段文字。

    splash = Splash()
    splash.show()
    splash.set_stage("编译着色器", 0.35, "GGX · PCF", repaint=True)
    splash.fade_out()
"""

from __future__ import annotations

import math

from PyQt6 import QtCore, QtGui, QtWidgets

CARD_W, CARD_H = 560, 268
PAD = 26
GOLD = QtGui.QColor(228, 180, 100)
GOLD_LIGHT = QtGui.QColor(255, 238, 205)


def _font(size: float, weight: int = 400, spacing: float = 0.0) -> QtGui.QFont:
    font = QtGui.QFont("Microsoft YaHei UI")
    font.setPixelSize(max(9, int(round(size))))
    font.setWeight(QtGui.QFont.Weight(weight))
    if spacing:
        font.setLetterSpacing(QtGui.QFont.SpacingType.AbsoluteSpacing, spacing)
    return font


class Splash(QtWidgets.QWidget):
    """无边框的半透明卡片，画在屏幕正中。"""

    def __init__(self) -> None:
        super().__init__(
            None,
            QtCore.Qt.WindowType.FramelessWindowHint
            | QtCore.Qt.WindowType.WindowStaysOnTopHint
            | QtCore.Qt.WindowType.Tool,
        )
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("ZG-ANI")
        self.setFixedSize(CARD_W, CARD_H)

        self._stage = "初始化"
        self._hint = ""
        self._target = 0.03
        self._progress = 0.0
        self._angle = -90.0
        self._shimmer = 0.0
        self._closing = False

        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

        self._fade: QtCore.QPropertyAnimation | None = None   # 防止被回收

    # —— 外部接口 ——
    def set_stage(self, text: str, progress: float, hint: str = "", repaint: bool = False) -> None:
        self._stage = text
        self._target = max(self._target, min(1.0, max(0.0, progress)))
        if hint:
            self._hint = hint
        if repaint:
            # 主线程正卡在建场景里，事件循环没在跑；这里手动把动画推进一格再重画
            self._angle += 5.0
            self._shimmer += 0.05
            self._progress += (self._target - self._progress) * 0.55
            self.repaint()

    def stage_callback(self):
        """给 Renderer 用的进度回调：直接更新卡片并立刻重画。"""
        def report(text: str, progress: float, hint: str = "") -> None:
            self.set_stage(text, progress, hint, repaint=True)
        return report

    def fade_out(self, ms: int = 300) -> None:
        if self._closing:
            return
        self._closing = True
        self._timer.stop()
        anim = QtCore.QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(ms)
        anim.setStartValue(self.windowOpacity())
        anim.setEndValue(0.0)
        anim.setEasingCurve(QtCore.QEasingCurve.Type.InOutQuad)
        anim.finished.connect(self.close)
        anim.start()
        self._fade = anim

    # —— 动画 ——
    def _tick(self) -> None:
        self._angle = (self._angle + 3.2) % 360.0
        self._shimmer += 0.014
        self._progress += (self._target - self._progress) * 0.16
        self.update()

    def showEvent(self, event: QtGui.QShowEvent) -> None:
        super().showEvent(event)
        screen = QtGui.QGuiApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            self.move(geo.center() - self.rect().center())

    # —— 绘制 ——
    def paintEvent(self, event: QtGui.QPaintEvent) -> None:  # noqa: N802
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QtGui.QPainter.RenderHint.TextAntialiasing, True)

        card = QtCore.QRectF(10, 8, CARD_W - 20, CARD_H - 20)

        # 外发光 / 投影：几层同心圆角矩形叠出柔和边缘
        for grow, alpha in ((9.0, 16), (6.0, 22), (3.0, 34)):
            p.setPen(QtCore.Qt.PenStyle.NoPen)
            p.setBrush(QtGui.QColor(0, 0, 0, alpha))
            p.drawRoundedRect(card.adjusted(-grow, -grow * 0.6, grow, grow), 20 + grow, 20 + grow)

        # 卡片本体
        body = QtGui.QLinearGradient(card.topLeft(), card.bottomRight())
        body.setColorAt(0.0, QtGui.QColor(26, 33, 46, 250))
        body.setColorAt(0.55, QtGui.QColor(16, 21, 30, 250))
        body.setColorAt(1.0, QtGui.QColor(11, 14, 20, 252))
        p.setBrush(body)
        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 26), 1.0))
        p.drawRoundedRect(card, 20, 20)

        # 顶部一道金色高光，从无到有再到无
        shine = QtGui.QLinearGradient(card.left(), 0, card.right(), 0)
        shine.setColorAt(0.0, QtGui.QColor(228, 180, 100, 0))
        shine.setColorAt(0.5, QtGui.QColor(228, 180, 100, 150))
        shine.setColorAt(1.0, QtGui.QColor(228, 180, 100, 0))
        p.setPen(QtGui.QPen(QtGui.QBrush(shine), 1.2))
        p.drawLine(QtCore.QPointF(card.left() + 26, card.top() + 1.2),
                   QtCore.QPointF(card.right() - 26, card.top() + 1.2))

        ring_c = QtCore.QPointF(card.left() + PAD + 32, card.top() + 104)
        self._paint_ring(p, ring_c)

        text_x = card.left() + PAD + 96
        text_right = card.right() - PAD

        # 小字标题
        p.setFont(_font(10.5, 500, 2.6))
        p.setPen(QtGui.QColor(255, 255, 255, 118))
        p.drawText(QtCore.QPointF(text_x, card.top() + 54), "ZG-ANI · 天安门")

        # 主文案
        p.setFont(_font(24, 600, 1.4))
        p.setPen(QtGui.QColor(246, 248, 251))
        p.drawText(QtCore.QPointF(text_x, card.top() + 98), "正在加载")

        # 阶段说明
        p.setFont(_font(12.0, 400, 0.4))
        p.setPen(QtGui.QColor(255, 255, 255, 146))
        p.drawText(QtCore.QPointF(text_x, card.top() + 128), self._stage)

        # 进度条
        bar = QtCore.QRectF(text_x, card.top() + 146, text_right - text_x - 46, 3.0)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(255, 255, 255, 24))
        p.drawRoundedRect(bar, 1.5, 1.5)

        fill_w = bar.width() * max(0.0, min(1.0, self._progress))
        if fill_w > 0.5:
            fill = QtCore.QRectF(bar.left(), bar.top(), fill_w, bar.height())
            grad = QtGui.QLinearGradient(fill.topLeft(), fill.topRight())
            grad.setColorAt(0.0, QtGui.QColor(188, 134, 58))
            grad.setColorAt(0.55, GOLD)
            grad.setColorAt(1.0, GOLD_LIGHT)
            p.setBrush(grad)
            p.drawRoundedRect(fill, 1.5, 1.5)

            # 沿着已填充部分来回扫的微光，裁在进度条里，别糊出去
            if fill_w > 40:
                k = 0.5 + 0.5 * math.sin(self._shimmer * 2.2)
                gx = fill.left() + fill_w * k
                p.save()
                p.setClipRect(bar.adjusted(0, -2, 0, 2))
                glow = QtGui.QRadialGradient(QtCore.QPointF(gx, fill.center().y()), 20)
                glow.setColorAt(0.0, QtGui.QColor(255, 246, 226, 88))
                glow.setColorAt(1.0, QtGui.QColor(255, 246, 226, 0))
                p.setBrush(glow)
                p.drawRect(QtCore.QRectF(gx - 24, bar.top() - 2, 48, bar.height() + 4))
                p.restore()

        # 进度数字贴在条尾
        p.setFont(_font(10.0, 500, 0.6))
        p.setPen(QtGui.QColor(255, 255, 255, 128))
        p.drawText(QtCore.QRectF(bar.right() + 8, bar.top() - 8, 40, 18),
                   QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter,
                   f"{int(self._progress * 100):d}%")

        # 提示行
        if self._hint:
            p.setFont(_font(9.5, 400, 0.4))
            p.setPen(QtGui.QColor(255, 255, 255, 108))
            p.drawText(QtCore.QPointF(text_x, card.top() + 172), self._hint)

        # 底部分隔线 + 页脚
        line_y = card.bottom() - 48
        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 16), 1.0))
        p.drawLine(QtCore.QPointF(card.left() + PAD, line_y),
                   QtCore.QPointF(card.right() - PAD, line_y))

        p.setFont(_font(9.0, 400, 0.8))
        p.setPen(QtGui.QColor(255, 255, 255, 76))
        p.drawText(QtCore.QPointF(card.left() + PAD, card.bottom() - 24),
                   "硬件 PBR · Cook-Torrance · ACES 色调映射")

        p.setPen(QtGui.QColor(255, 255, 255, 58))
        p.drawText(QtCore.QRectF(card.left(), card.bottom() - 36,
                                 card.width() - PAD, 18),
                   QtCore.Qt.AlignmentFlag.AlignRight | QtCore.Qt.AlignmentFlag.AlignVCenter,
                   "moderngl 5 · OpenGL 3.3")

    def _paint_ring(self, p: QtGui.QPainter, center: QtCore.QPointF) -> None:
        radius = 30.0
        box = QtCore.QRectF(center.x() - radius, center.y() - radius, radius * 2, radius * 2)

        # 底环
        p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
        p.setPen(QtGui.QPen(QtGui.QColor(255, 255, 255, 20), 3.2))
        p.drawEllipse(box)

        # 进度弧：从 12 点方向顺时针，锥形渐变让头尾有色差
        span = -360.0 * max(0.0, min(1.0, self._progress))
        if abs(span) > 1.0:
            cone = QtGui.QConicalGradient(center, 90.0)
            cone.setColorAt(0.0, GOLD_LIGHT)
            cone.setColorAt(0.35, GOLD)
            cone.setColorAt(1.0, QtGui.QColor(196, 138, 56))
            pen = QtGui.QPen(QtGui.QBrush(cone), 3.2, QtCore.Qt.PenStyle.SolidLine,
                             QtCore.Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(box, 90 * 16, int(span * 16))

        # 弧头的小亮点 + 光晕
        head = math.radians(-90.0 + span)
        hx = center.x() + radius * math.cos(head)
        hy = center.y() + radius * math.sin(head)
        glow = QtGui.QRadialGradient(QtCore.QPointF(hx, hy), 12)
        glow.setColorAt(0.0, QtGui.QColor(255, 240, 210, 175))
        glow.setColorAt(1.0, QtGui.QColor(255, 240, 210, 0))
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QtCore.QPointF(hx, hy), 12, 12)

        # 环里写百分比
        p.setFont(_font(13.0, 600, 0.3))
        p.setPen(QtGui.QColor(255, 255, 255, 208))
        p.drawText(box, QtCore.Qt.AlignmentFlag.AlignCenter, f"{int(self._progress * 100)}")
