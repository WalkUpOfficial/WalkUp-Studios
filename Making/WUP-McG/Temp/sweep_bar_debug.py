import math
import sys

from PyQt6.QtCore import QEventLoop, QRectF, Qt, QTimer
from PyQt6.QtGui import QBrush, QColor, QLinearGradient, QPainter
from PyQt6.QtWidgets import QApplication, QWidget


class sweep_progress_bar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(3)
        self.elapsed_time = 0.0
        self.period = 1800.0
        self.phase = 0.0
        self.animation_timer = QTimer(self)
        self.animation_timer.setInterval(16)
        self.animation_timer.timeout.connect(self.advance)
        self.animation_timer.start()

    def advance(self):
        self.elapsed_time = (self.elapsed_time + self.animation_timer.interval()) % self.period
        self.phase = 0.5 - 0.5 * math.cos(2.0 * math.pi * self.elapsed_time / self.period)
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        radius = self.height() / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(90, 120, 170, 60))
        painter.drawRoundedRect(QRectF(self.rect()), radius, radius)
        bar_length = self.width() * 0.26
        bar_left = (self.width() - bar_length) * self.phase
        gradient = QLinearGradient(bar_left, 0.0, bar_left + bar_length, 0.0)
        gradient.setColorAt(0.00, QColor(120, 190, 255, 0))
        gradient.setColorAt(0.50, QColor(150, 205, 255, 255))
        gradient.setColorAt(1.00, QColor(120, 190, 255, 0))
        painter.setBrush(QBrush(gradient))
        painter.drawRoundedRect(QRectF(bar_left, 0.0, bar_length, float(self.height())), radius, radius)


application = QApplication(sys.argv)
bar = sweep_progress_bar()
bar.resize(560, 3)
bar.show()

for step in range(3):
    wait_loop = QEventLoop()
    QTimer.singleShot(400, wait_loop.quit)
    wait_loop.exec()
    image = bar.grab().toImage()
    print(f'[相位/ED] 第 {step + 1} 次抓图 phase = {bar.phase:.3f}  图像 = {image.width()}x{image.height()}  格式 = {image.format()}')
    row = []
    for x in range(0, 560, 40):
        color = image.pixelColor(x, 1)
        row.append(f'{x}:a{color.alpha()}/g{color.green()}')
    print('   ' + '  '.join(row))
