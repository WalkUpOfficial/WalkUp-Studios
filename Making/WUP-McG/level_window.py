from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

def make_font(pixel_size, bold=False):
    font = QFont('Microsoft YaHei UI')
    font.setPixelSize(pixel_size)
    if bold:
        font.setWeight(QFont.Weight.DemiBold)
    return font

class level_window(QWidget):
    # 关卡列表 : 先把生成的十道题摆出来，玩法本身留给你自己写
    def __init__(self, level, icon_paths):
        super().__init__()
        self.setWindowTitle('24 点 - GW')
        self.setWindowIcon(QIcon(QPixmap(icon_paths['title'])))
        self.resize(640, 620)
        self.setStyleSheet('background-color: #f4f7fc;')

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(28, 24, 28, 24)
        outer_layout.setSpacing(14)

        header_label = QLabel('难度：' + level['difficulty'] + '　　运算：' + level['operations'])
        header_label.setFont(make_font(18, True))
        header_label.setStyleSheet('color: #1b2a44; background: transparent;')
        outer_layout.addWidget(header_label)

        hint_label = QLabel('下面是这一关生成的 ' + str(len(level['questions'])) + ' 道题（玩法界面还没写）')
        hint_label.setFont(make_font(13, False))
        hint_label.setStyleSheet('color: #6b7a94; background: transparent;')
        outer_layout.addWidget(hint_label)

        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setStyleSheet(
            'background: transparent;'
            'QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }'
            'QScrollBar::handle:vertical { background: #c8d6ee; border-radius: 5px; min-height: 40px; }'
            'QScrollBar::handle:vertical:hover { background: #a9c0e4; }'
            'QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }'
            'QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }'
        )
        outer_layout.addWidget(scroll_area, 1)

        list_container = QWidget()
        list_container.setStyleSheet('background: transparent;')
        list_layout = QVBoxLayout(list_container)
        list_layout.setContentsMargins(0, 0, 0, 0)
        list_layout.setSpacing(10)

        for index, question in enumerate(level['questions'], start=1):
            list_layout.addWidget(self.build_question_row(index, question))

        list_layout.addStretch(1)
        scroll_area.setWidget(list_container)

    def build_question_row(self, index, question):
        row = QFrame()
        row.setStyleSheet(
            'QFrame { background-color: #ffffff; border: 1px solid #dfe7f5; border-radius: 14px; }'
        )
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(16, 12, 16, 12)
        row_layout.setSpacing(12)

        index_label = QLabel('第 ' + str(index) + ' 题')
        index_label.setFont(make_font(14, True))
        index_label.setStyleSheet('color: #4a8cff; background: transparent; border: none;')
        row_layout.addWidget(index_label)

        numbers_label = QLabel('　'.join(str(value) for value in question['numbers']))
        numbers_label.setFont(make_font(17, True))
        numbers_label.setStyleSheet('color: #1b2a44; background: transparent; border: none;')
        row_layout.addWidget(numbers_label, 1)

        return row
