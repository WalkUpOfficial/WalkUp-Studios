import ast
from fractions import Fraction

import level_builder

from PyQt6.QtCore import (
    QEasingCurve,
    QElapsedTimer,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    QTimer,
    Qt,
)
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QGraphicsOpacityEffect, QLabel, QVBoxLayout, QWidget

from glass_base import glass_window_base, make_font
from glass_widgets import caption_label, glass_chip, glass_text_panel, glass_title_label, thin_time_bar

window_width = 900
window_height = 720
question_time_limit = 30.0

number_button_width = 150
number_button_height = 62
number_button_gap = 12
operation_button_width = 88
operation_button_height = 52
operation_button_gap = 10

class expression_error(Exception):
    pass

def evaluate_node(node, used_values):
    if isinstance(node, ast.Constant) and isinstance(node.value, int):
        used_values.append(node.value)
        return Fraction(node.value)
    if isinstance(node, ast.BinOp):
        left_value = evaluate_node(node.left, used_values)
        right_value = evaluate_node(node.right, used_values)
        if isinstance(node.op, ast.Add):
            return left_value + right_value
        if isinstance(node.op, ast.Sub):
            return left_value - right_value
        if isinstance(node.op, ast.Mult):
            return left_value * right_value
        if isinstance(node.op, ast.Div):
            if right_value == 0:
                raise expression_error('除数不能是 0')
            return left_value / right_value
        raise expression_error('不认识这个运算')
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return -evaluate_node(node.operand, used_values)
    raise expression_error('算式看不懂')

def evaluate_expression(expression_text):
    normalized = expression_text.replace('×', '*').replace('÷', '/').replace('−', '-')
    try:
        tree = ast.parse(normalized, mode='eval')
    except SyntaxError:
        raise expression_error('算式还没写完')
    used_values = []
    value = evaluate_node(tree.body, used_values)
    return value, used_values

class game_window(glass_window_base):
    # 关卡界面 : 一道题九个数字按钮 + 运算符 + 提交, 每题 30 秒, 十题之后出成绩
    def __init__(self, level, icon_paths, finished_callback=None):
        super().__init__('24 点 - GW', QPixmap(icon_paths['title']))
        self.icon_paths = icon_paths
        self.finished_callback = finished_callback
        self.questions = level['questions']
        self.difficulty_name = level['difficulty']
        self.operation_group_name = level['operations']
        self.operation_symbol_list = [
            level_builder.operation_symbols[name] for name in level_builder.operation_groups[self.operation_group_name]
        ]
        self.required_minimum_numbers = level_builder.difficulty_table[self.difficulty_name]['numbers_used_min']
        self.current_index = 0
        self.results = []
        self.expression_tokens = []
        self.animated_items = []
        self.total_clock = QElapsedTimer()
        self.question_clock = QElapsedTimer()

        self.setWindowOpacity(0.0)
        self.resize(window_width, window_height)
        self.build_question_page()
        self.build_score_page()
        self.center_on_screen()

        self.tick_timer = QTimer(self)
        self.tick_timer.setInterval(100)
        self.tick_timer.timeout.connect(self.update_time_display)

    # ---------- 出题页 ----------
    def build_question_page(self):
        panel_rect = self.panel_rect()
        page_width = panel_rect.width()
        page_height = panel_rect.height()

        self.question_page = QWidget(self)
        self.question_page.setGeometry(panel_rect)
        page = self.question_page

        self.index_label = QLabel('第 1 / 10 题', page)
        self.index_label.setFont(make_font(17, True))
        self.index_label.setStyleSheet('color: rgba(26, 42, 74, 240); background: transparent;')
        self.index_label.setGeometry(48, 20, 320, 30)

        self.target_label = QLabel('目标 ' + str(level_builder.target_value), page)
        self.target_label.setFont(make_font(15, False))
        self.target_label.setStyleSheet('color: rgba(46, 62, 88, 190); background: transparent;')
        self.target_label.setGeometry(page_width - 348, 22, 300, 26)
        self.target_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.time_label = QLabel('剩余 30.0 秒', page)
        self.time_label.setFont(make_font(15, True))
        self.time_label.setStyleSheet('color: rgba(52, 110, 226, 230); background: transparent;')
        self.time_label.setGeometry(page_width - 348, 50, 300, 24)
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.time_bar = thin_time_bar(page)
        self.time_bar.setGeometry(48, 82, page_width - 96, 4)

        self.expression_panel = glass_text_panel(page)
        self.expression_panel.setGeometry(48, 100, page_width - 96, 92)
        self.add_animated_item(self.expression_panel)

        self.number_chips = []
        grid_width = 3 * number_button_width + 2 * number_button_gap
        grid_left = (page_width - grid_width) // 2
        for row_index in range(3):
            for column_index in range(3):
                chip = glass_chip('0', page, 22, True)
                chip.setGeometry(
                    grid_left + column_index * (number_button_width + number_button_gap),
                    214 + row_index * (number_button_height + number_button_gap),
                    number_button_width, number_button_height,
                )
                chip.set_click_callback(self.append_number)
                self.number_chips.append(chip)
                self.add_animated_item(chip)

        operation_names = ['(', ')'] + self.operation_symbol_list + ['退格', '清空']
        self.operation_chips = []
        row_count = len(operation_names)
        row_width = row_count * operation_button_width + (row_count - 1) * operation_button_gap
        row_left = (page_width - row_width) // 2
        for column_index, name in enumerate(operation_names):
            chip = glass_chip(name, page, 15, True)
            chip.setGeometry(
                row_left + column_index * (operation_button_width + operation_button_gap),
                438, operation_button_width, operation_button_height,
            )
            chip.set_click_callback(self.append_token_by_text)
            self.operation_chips.append(chip)
            self.add_animated_item(chip)

        self.submit_chip = glass_chip('提交', page, 18, True)
        self.submit_chip.setGeometry((page_width - 240) // 2, 506, 240, 58)
        self.submit_chip.set_selected(True, animated=False)
        self.submit_chip.set_click_callback(lambda _text: self.submit_answer())
        self.add_animated_item(self.submit_chip)

        self.hint_label = QLabel('每题 ' + str(int(question_time_limit)) + ' 秒，超时自动下一题', page)
        self.hint_label.setFont(make_font(13, False))
        self.hint_label.setStyleSheet('color: rgba(70, 88, 116, 180); background: transparent;')
        self.hint_label.setGeometry(0, 578, page_width, 26)
        self.hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

    # ---------- 成绩页 ----------
    def build_score_page(self):
        panel_rect = self.panel_rect()
        page_width = panel_rect.width()
        page_height = panel_rect.height()

        self.score_page = QWidget(self)
        self.score_page.setGeometry(panel_rect)
        self.score_page.hide()
        page = self.score_page

        self.score_title = glass_title_label('本关成绩', page, 26)
        self.score_title.setGeometry(0, 24, page_width, 46)

        self.score_big_label = QLabel('答对 0 / 10', page)
        self.score_big_label.setFont(make_font(34, True))
        self.score_big_label.setStyleSheet('color: rgba(26, 42, 74, 245); background: transparent;')
        self.score_big_label.setGeometry(0, 92, page_width, 56)
        self.score_big_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.score_summary_label = QLabel('总用时 0.0 秒', page)
        self.score_summary_label.setFont(make_font(15, False))
        self.score_summary_label.setStyleSheet('color: rgba(46, 62, 88, 190); background: transparent;')
        self.score_summary_label.setGeometry(0, 150, page_width, 26)
        self.score_summary_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.score_rows_container = QWidget(page)
        self.score_rows_container.setGeometry(88, 192, page_width - 176, 330)
        self.score_rows_layout = QVBoxLayout(self.score_rows_container)
        self.score_rows_layout.setContentsMargins(0, 0, 0, 0)
        self.score_rows_layout.setSpacing(6)

        self.score_close_chip = glass_chip('关闭', page, 18, True)
        self.score_close_chip.setGeometry((page_width - 240) // 2, page_height - 96, 240, 56)
        self.score_close_chip.set_selected(True, animated=False)
        self.score_close_chip.set_click_callback(lambda _text: self.close())

    def add_animated_item(self, widget):
        opacity_effect = QGraphicsOpacityEffect(widget)
        opacity_effect.setOpacity(0.0)
        widget.setGraphicsEffect(opacity_effect)
        self.animated_items.append({
            'widget': widget,
            'final_position': QPoint(widget.pos()),
            'effect': opacity_effect,
        })

    # ---------- 入场动画 ----------
    def showEvent(self, event):
        super().showEvent(event)
        self.window_fade_animation = QPropertyAnimation(self, b'windowOpacity', self)
        self.window_fade_animation.setDuration(300)
        self.window_fade_animation.setStartValue(0.0)
        self.window_fade_animation.setEndValue(1.0)
        self.window_fade_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.window_fade_animation.start()
        QTimer.singleShot(180, self.start_first_question)

    def slide_in_items(self, item_list, base_delay=0, duration=280, stagger=26):
        for index, item in enumerate(item_list):
            widget = item['widget']
            final_position = item['final_position']
            item['effect'].setOpacity(0.0)
            widget.move(final_position + QPoint(-70, 0))
            slide_group = QParallelAnimationGroup(self)
            move_animation = QPropertyAnimation(widget, b'pos', self)
            move_animation.setDuration(duration)
            move_animation.setStartValue(final_position + QPoint(-70, 0))
            move_animation.setEndValue(final_position)
            move_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            fade_animation = QPropertyAnimation(item['effect'], b'opacity', self)
            fade_animation.setDuration(duration)
            fade_animation.setStartValue(0.0)
            fade_animation.setEndValue(1.0)
            slide_group.addAnimation(move_animation)
            slide_group.addAnimation(fade_animation)
            QTimer.singleShot(base_delay + index * stagger, slide_group.start)

    # ---------- 题目流程 ----------
    def start_first_question(self):
        self.total_clock.start()
        self.slide_in_items(self.animated_items, 0, 300, 26)
        QTimer.singleShot(340, self.begin_question)

    def begin_question(self):
        question = self.questions[self.current_index]
        self.expression_tokens = []
        self.expression_panel.set_text('')
        self.index_label.setText('第 ' + str(self.current_index + 1) + ' / ' + str(len(self.questions)) + ' 题')
        for chip, value in zip(self.number_chips, question['numbers']):
            chip.text = str(value)
            chip.update()
        self.question_clock.start()
        self.time_bar.set_remaining_ratio(1.0)
        self.time_label.setText('剩余 ' + ('%.1f' % question_time_limit) + ' 秒')
        self.time_label.setStyleSheet('color: rgba(52, 110, 226, 230); background: transparent;')
        self.hint_label.setText('每题 ' + str(int(question_time_limit)) + ' 秒，超时自动下一题')
        self.hint_label.setStyleSheet('color: rgba(70, 88, 116, 180); background: transparent;')
        self.tick_timer.start()

    def update_time_display(self):
        elapsed_time = self.question_clock.elapsed() / 1000.0
        remaining_time = question_time_limit - elapsed_time
        ratio = remaining_time / question_time_limit
        self.time_bar.set_remaining_ratio(ratio)
        self.time_label.setText('剩余 ' + ('%.1f' % max(0.0, remaining_time)) + ' 秒')
        if ratio <= 0.34:
            self.time_label.setStyleSheet('color: rgba(214, 72, 72, 240); background: transparent;')
        if remaining_time <= 0.0:
            self.finish_question('timeout', '超时')

    # ---------- 输入 ----------
    def append_number(self, text):
        self.expression_tokens.append(text)
        self.expression_panel.set_text(''.join(self.expression_tokens))

    def append_token_by_text(self, text):
        if text == '退格':
            if self.expression_tokens:
                self.expression_tokens.pop()
        elif text == '清空':
            self.expression_tokens = []
        else:
            self.expression_tokens.append(text)
        self.expression_panel.set_text(''.join(self.expression_tokens))

    def submit_answer(self):
        if not self.tick_timer.isActive():
            return
        expression_text = ''.join(self.expression_tokens)
        if not expression_text:
            self.show_hint('先把算式的数字点上去', True)
            return
        question = self.questions[self.current_index]
        available_numbers = list(question['numbers'])
        try:
            value, used_values = evaluate_expression(expression_text)
        except expression_error as error:
            self.show_hint(str(error), True)
            return
        if len(used_values) < self.required_minimum_numbers:
            self.show_hint('这关至少要动用 ' + str(self.required_minimum_numbers) + ' 个数', True)
            return
        remaining_numbers = list(available_numbers)
        for used_value in used_values:
            if used_value in remaining_numbers:
                remaining_numbers.remove(used_value)
            else:
                self.show_hint('数字得用上面给你的那些', True)
                return
        if value != Fraction(level_builder.target_value):
            self.show_hint('结果是 ' + str(value) + '，不是 ' + str(level_builder.target_value), True)
            return
        self.finish_question('right', '答对')

    def show_hint(self, text, is_error):
        self.hint_label.setText(text)
        if is_error:
            self.hint_label.setStyleSheet('color: rgba(214, 72, 72, 230); background: transparent;')
        else:
            self.hint_label.setStyleSheet('color: rgba(47, 158, 111, 230); background: transparent;')

    # ---------- 结算 ----------
    def finish_question(self, status, note):
        self.tick_timer.stop()
        elapsed_time = self.question_clock.elapsed() / 1000.0
        self.results.append({
            'index': self.current_index + 1,
            'status': status,
            'time': elapsed_time,
            'expression': ''.join(self.expression_tokens),
        })
        self.show_hint(note, status != 'right')
        self.current_index += 1
        if self.current_index >= len(self.questions):
            QTimer.singleShot(520, self.show_score_page)
            return
        QTimer.singleShot(520, self.begin_question)

    def show_score_page(self):
        right_count = sum(1 for result in self.results if result['status'] == 'right')
        total_time = self.total_clock.elapsed() / 1000.0
        self.score_big_label.setText('答对 ' + str(right_count) + ' / ' + str(len(self.questions)))
        self.score_summary_label.setText('总用时 ' + ('%.1f' % total_time) + ' 秒')

        while self.score_rows_layout.count():
            layout_item = self.score_rows_layout.takeAt(0)
            row_widget = layout_item.widget()
            if row_widget is not None:
                row_widget.deleteLater()

        for result in self.results:
            self.score_rows_layout.addWidget(self.build_score_row(result))

        self.question_page.hide()
        self.score_page.show()
        self.score_page.setWindowOpacity(1.0)
        self.slide_in_score_page()

    def build_score_row(self, result):
        row = QLabel()
        if result['status'] == 'right':
            status_text = '✔ 答对'
            color = 'rgba(47, 158, 111, 235)'
        elif result['status'] == 'timeout':
            status_text = '⏱ 超时'
            color = 'rgba(214, 140, 72, 235)'
        else:
            status_text = '✘ 答错'
            color = 'rgba(214, 72, 72, 235)'
        row.setText(
            '第 ' + str(result['index']) + ' 题　　' + status_text +
            '　　用时 ' + ('%.1f' % result['time']) + ' 秒' +
            ('　　你的算式：' + result['expression'] if result['expression'] else '')
        )
        row.setFont(make_font(14, True))
        row.setStyleSheet('color: ' + color + '; background: transparent;')
        return row

    def slide_in_score_page(self):
        score_items = []
        for widget in (self.score_title, self.score_big_label, self.score_summary_label, self.score_rows_container, self.score_close_chip):
            effect = QGraphicsOpacityEffect(widget)
            effect.setOpacity(0.0)
            widget.setGraphicsEffect(effect)
            score_items.append({'widget': widget, 'final_position': QPoint(widget.pos()), 'effect': effect})
        self.slide_in_items(score_items, 0, 300, 55)

    def closeEvent(self, event):
        self.tick_timer.stop()
        if self.finished_callback is not None:
            self.finished_callback(self.results)
        super().closeEvent(event)
