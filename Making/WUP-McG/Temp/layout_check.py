import sys
import os
from PyQt6.QtWidgets import *
from PyQt6.QtCore import *
from PyQt6.QtGui import *
import WalkUpTools

# 只复刻加载窗的排版，用来抓图核对文字是否落在图片和进度条的正中
self_directory = os.path.dirname(os.path.abspath(__file__))
project_directory = os.path.dirname(self_directory)
info_icon_path = os.path.join(project_directory, 'assets', 'SystemIcon', 'info_icon.png')

app = QApplication(sys.argv)
window = QWidget()
window.setWindowTitle('正在准备...')
window.resize(500, 300)
loading_text = QLabel('正在准备...', window)
loading_label = QLabel(window)
loading_label.setPixmap(QPixmap(info_icon_path).scaled(
    180, 180,
    Qt.AspectRatioMode.KeepAspectRatio,
    Qt.TransformationMode.SmoothTransformation,
))
loading_label.setFixedHeight(180)   # 图片标签自己不再抢空白，空白才能被上下两段弹性等分
layout = QVBoxLayout(window)
layout.setContentsMargins(30, 30, 30, 30)
layout.addWidget(loading_label, alignment=Qt.AlignmentFlag.AlignCenter)
layout.addStretch(1)
layout.addWidget(loading_text, alignment=Qt.AlignmentFlag.AlignCenter)
layout.addStretch(1)
placeholder_bar = QWidget(window)
placeholder_bar.setFixedHeight(3)
layout.addWidget(placeholder_bar)
window.show()

def capture():
    window.grab().save(os.path.join(self_directory, 'layout_check.png'))
    print('[抓图/ED] 已保存 layout_check.png')
    print('[几何/ED] 窗口高度', window.height())
    print('[几何/ED] 图片 上边', loading_label.geometry().top(), '高', loading_label.geometry().height())
    print('[几何/ED] 文字 上边', loading_text.geometry().top(), '高', loading_text.geometry().height())
    print('[几何/ED] 进度条 上边', placeholder_bar.geometry().top(), '高', placeholder_bar.geometry().height())
    middle_of_gap = (loading_label.geometry().bottom() + placeholder_bar.geometry().top()) / 2
    print('[几何/ED] 图片与进度条间隙正中 y =', middle_of_gap, '  文字中心 y =', loading_text.geometry().center().y())
    app.quit()

QTimer.singleShot(300, capture)
app.exec()
