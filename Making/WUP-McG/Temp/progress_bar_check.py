import sys

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QApplication, QLabel, QProgressBar, QVBoxLayout, QWidget

# 复刻 24-point.pyw 加载窗的结构，验证 1 像素进度条是否真的能画出来
icon_path = r'E:\WalkUp-Studios\Making\WUP-McG\assets\SystemIcon\info_icon.png'

application = QApplication(sys.argv)

window = QWidget()
window.setWindowTitle('加载中...')
window.resize(600, 400)

label = QLabel(window)
label.setPixmap(QPixmap(icon_path).scaled(
    180, 180,
    Qt.AspectRatioMode.KeepAspectRatio,
    Qt.TransformationMode.SmoothTransformation,
))

layout = QVBoxLayout(window)
layout.setContentsMargins(20, 20, 20, 20)
layout.addStretch(1)
layout.addWidget(label, alignment=Qt.AlignmentFlag.AlignCenter)
layout.addSpacing(40)
layout.addStretch(1)

bar = QProgressBar(window)
bar.setRange(0, 0)
bar.setFixedHeight(1)
bar.setTextVisible(False)
bar.setStyleSheet(
    'QProgressBar{border:none;background:#16243d;} '
    'QProgressBar::chunk{background:#4da3ff;}'
)
layout.addWidget(bar)

window.show()
for _ in range(5):
    application.processEvents()

print('[布局/ED] 窗口 =', window.width(), 'x', window.height())
print('[布局/ED] 进度条几何 =', bar.geometry().getRect())
print('[布局/ED] 图标几何 =', label.geometry().getRect())

image = window.grab().toImage()
target_color = (77, 163, 255)       # #4da3ff 的 RGB
hits = 0
first_row = None
for y in range(image.height()):
    for x in range(image.width()):
        color = image.pixelColor(x, y)
        if (color.red(), color.green(), color.blue()) == target_color:
            hits += 1
            if first_row is None:
                first_row = y
print('[渲染/ED] 命中填充色像素 =', hits, ' 最上一行 y =', first_row)
print('[渲染/ED] 图像尺寸 =', image.width(), 'x', image.height())
