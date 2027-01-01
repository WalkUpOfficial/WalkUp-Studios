import os
import sys

sys.path.insert(0, r'E:\WalkUp-Studios\Making\WUP-McG')

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

import game_window
import level_builder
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
    view = game_window.game_window(level, icon_paths)
    view.show()
    globals()['game_view'] = view
    QTimer.singleShot(700, lambda: grab(view, 'game_question.png'))
    QTimer.singleShot(1000, lambda: test_wrong_and_right(view))

def test_wrong_and_right(view):
    question = view.questions[view.current_index]
    view.expression_tokens = ['1']
    view.expression_panel.set_text('1')
    view.submit_answer()
    print('[检查/ED] 故意错答后提示:', view.hint_label.text())
    QTimer.singleShot(200, lambda: answer_correctly(view))

def answer_correctly(view):
    question = view.questions[view.current_index]
    solution_text = question['solution'].replace(' ', '')
    view.expression_tokens = list(solution_text)
    view.expression_panel.set_text(solution_text)
    view.submit_answer()
    print('[检查/ED] 第', view.current_index, '题答案', solution_text, '提示:', view.hint_label.text())
    if view.current_index >= len(view.questions):
        QTimer.singleShot(2600, lambda: grab(view, 'game_score.png'))
    else:
        QTimer.singleShot(700, lambda: answer_correctly(view))

def on_select_transition():
    grab(select_view, 'exit_transition.png')

select_view = select_window.mode_select_window(icon_paths, on_finished)
select_view.show()

QTimer.singleShot(1900, lambda: grab(select_view, 'select_page.png'))
QTimer.singleShot(2100, select_view.start_exit_transition)
QTimer.singleShot(2320, on_select_transition)
QTimer.singleShot(2900, lambda: grab(select_view, 'expand_stage.png'))
QTimer.singleShot(3400, lambda: grab(select_view, 'generating_page.png'))
QTimer.singleShot(20000, app.quit)

app.exec()
print('[检查/ED] 结束')
