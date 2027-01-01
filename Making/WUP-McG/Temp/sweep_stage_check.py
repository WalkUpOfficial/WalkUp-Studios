import sys

from PyQt6.QtCore import QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter
from PyQt6.QtWidgets import QApplication, QWidget


class sweep_progress_bar(QWidget):
    stages = (('move', 320), ('move', 320), ('pause', 1000))

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(3)
        self.elapsed_time = 0.0
        self.cycle_total = float(sum(duration for _, duration in self.stages))
        self.animation_timer = QTimer(self)
        self.animation_timer.setInterval(16)
        self.animation_timer.timeout.connect(self.advance)
        self.animation_timer.start()

    def advance(self):
        self.elapsed_time = (self.elapsed_time + self.animation_timer.interval()) % self.cycle_total
        self.update()

    def current_state(self):
        remaining_time = self.elapsed_time
        for stage_kind, duration in self.stages:
            if remaining_time < duration:
                if stage_kind == 'pause':
                    return 0.0, False
                return remaining_time / duration, True
            remaining_time -= duration
        return 0.0, False

    def paintEvent(self, event):
        position, visible = self.current_state()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        radius = self.height() / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(90, 120, 170, 55))
        painter.drawRoundedRect(QRectF(self.rect()), radius, radius)
        if visible:
            bar_length = self.width() * 0.26
            bar_left = (self.width() - bar_length) * position
            painter.setBrush(QColor(120, 190, 255))
            painter.drawRoundedRect(QRectF(bar_left, 0.0, bar_length, float(self.height())), radius, radius)


application = QApplication(sys.argv)
bar = sweep_progress_bar()
bar.resize(560, 3)
print('[时间轴/ED] 两趟各 320 连着走 → 停 1000，循环总长', int(bar.cycle_total), 'ms')
for moment in (0, 100, 200, 319, 320, 379, 380, 480, 700, 699, 700, 1000, 1600, 1699):
    bar.elapsed_time = float(moment)
    position, visible = bar.current_state()
    state_text = f'绘制 位置={position:.2f}' if visible else '空档（不画光带）'
    print(f'[时间轴/ED] t = {moment:>5} ms  {state_text}')
