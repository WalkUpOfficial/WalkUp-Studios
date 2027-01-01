import os
import sys

sys.path.insert(0, r'E:\WalkUp-Studios\Making\WUP-McG')

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

import level_window
import select_window

temp_directory = r'E:\WalkUp-Studios\Making\WUP-McG\Temp'
icon_paths = {
    'title': r'E:\WalkUp-Studios\Making\WUP-McG\assets\24-point\title_icon.png',
    'info': r'E:\WalkUp-Studios\Making\WUP-McG\assets\SystemIcon\info_icon.png',
}

app = QApplication(sys.argv)

def grab(widget, file_name):
    pixmap = widget.grab()
    save_path = os.path.join(temp_directory, file_name)
    pixmap.save(save_path)
    print('[检查/ED] 截图', file_name, pixmap.width(), 'x', pixmap.height())

def on_finished(level):
    print('[检查/ED] 生成完成:', level['difficulty'], level['operations'], len(level['questions']), '题')
    for question in level['questions'][:3]:
        print('[检查/ED]    ', question['numbers'], '=>', question['solution'])
    view = level_window.level_window(level, icon_paths)
    view.show()
    globals()['level_view'] = view
    QTimer.singleShot(500, lambda: grab(view, 'level_window.png'))

select_view = select_window.mode_select_window(icon_paths, on_finished)
select_view.show()

QTimer.singleShot(1000, lambda: grab(select_view, 'select_page.png'))
QTimer.singleShot(1200, select_view.start_exit_transition)
QTimer.singleShot(1500, lambda: grab(select_view, 'exit_transition.png'))
QTimer.singleShot(2400, lambda: grab(select_view, 'generating_page.png'))
QTimer.singleShot(7000, app.quit)

app.exec()
print('[检查/ED] 结束')
