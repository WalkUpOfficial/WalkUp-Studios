import math
import sys

from PyQt6.QtCore import QRectF, Qt, QTimer
from PyQt6.QtGui import QBrush, QColor, QLinearGradient, QPainter
from PyQt6.QtWidgets import QApplication, QWidget


class sweep_progress_bar(QWidget):
    rhythm = (420, 420, 1500)
    fade_ratio = 0.12

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(3)
        self.elapsed_time = 0.0
        self.cycle_total = float(sum(self.rhythm))
        self.animation_timer = QTimer(self)
        self.animation_timer.setInterval(16)
        self.animation_timer.timeout.connect(self.advance)
        self.animation_timer.start()

    def advance(self):
        self.elapsed_time = (self.elapsed_time + self.animation_timer.interval()) % self.cycle_total
        self.update()

    def current_state(self):
        remaining_time = self.elapsed_time
        for duration in self.rhythm:
            if remaining_time < duration:
                local = remaining_time / duration
                position = 0.5 - 0.5 * math.cos(math.pi * local)
                opacity = min(1.0, local / self.fade_ratio, (1.0 - local) / self.fade_ratio)
                return position, max(0.0, opacity)
            remaining_time -= duration
        return 0.0, 0.0

    def paintEvent(self, event):
        position, opacity = self.current_state()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        radius = self.height() / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(90, 120, 170, 55))
        painter.drawRoundedRect(QRectF(self.rect()), radius, radius)
        bar_length = self.width() * 0.26
        bar_left = (self.width() - bar_length) * position
        gradient = QLinearGradient(bar_left, 0.0, bar_left + bar_length, 0.0)
        gradient.setColorAt(0.00, QColor(120, 190, 255, int(0 * opacity)))
        gradient.setColorAt(0.50, QColor(150, 205, 255, int(255 * opacity)))
        gradient.setColorAt(1.00, QColor(120, 190, 255, int(0 * opacity)))
        painter.setBrush(QBrush(gradient))
        painter.drawRoundedRect(QRectF(bar_left, 0.0, bar_length, float(self.height())), radius, radius)


application = QApplication(sys.argv)
bar = sweep_progress_bar()
bar.resize(560, 3)

# 纯算相位，不抓图：检查节奏是不是两快一慢
def report(time_ms):
    bar.elapsed_time = time_ms
    position, opacity = bar.current_state()
    print(f'[节奏/ED] t = {time_ms:>5} ms  进度 = {position:.3f}  透明度 = {opacity:.3f}')

print('[节奏/ED] 一趟快 = 420ms，一趟快 = 420ms，一趟慢 = 1500ms，合计 2340ms')
for moment in (0, 100, 200, 300, 419, 420, 520, 620, 720, 839, 840, 1040, 1240, 1540, 1840, 2140, 2339):
    report(moment)
