import level_builder

from PyQt6.QtCore import (
    QEasingCurve,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    QRect,
    QTimer,
    Qt,
)
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QGraphicsOpacityEffect, QLabel, QWidget

from glass_base import glass_window_base, make_font
from glass_widgets import caption_label, glass_chip, glass_title_label, sweep_progress_bar

# ========== 尺寸 ==========
window_width = 820
window_height = 620
expanded_window_width = 980
expanded_window_height = 700

main_chip_height = 52
difficulty_chip_width = 160
main_chip_width = 200
detail_chip_width = 132
detail_chip_height = 44

class mode_select_window(glass_window_base):
    # 液态玻璃模式选择窗 : 整体淡入 → 选项从左往右滑入 → 选了就滑出、压暗、扩窗 → 生成页
    def __init__(self, icon_paths, finished_callback):
        super().__init__('24 点 - 选择模式', QPixmap(icon_paths['title']))
        self.icon_paths = icon_paths
        self.finished_callback = finished_callback
        self.transition_running = False
        self.selected_difficulty = '简单'
        self.selected_operation = '加减'
        self.generated_questions = []
        self.generated_count = 0
        self.animated_items = []

        self.setWindowOpacity(0.0)
        self.resize(window_width, window_height)
        self.build_select_page()
        self.build_generating_page()
        self.center_on_screen()

        self.level_timer = QTimer(self)
        self.level_timer.setInterval(0)
        self.level_timer.timeout.connect(self.build_one_question)

    # ---------- 窗口整体淡入 ----------
    def showEvent(self, event):
        super().showEvent(event)
        self.window_fade_animation = QPropertyAnimation(self, b'windowOpacity', self)
        self.window_fade_animation.setDuration(320)
        self.window_fade_animation.setStartValue(0.0)
        self.window_fade_animation.setEndValue(1.0)
        self.window_fade_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.window_fade_animation.start()
        QTimer.singleShot(140, self.play_appear_animation)

    # ---------- 选择页 ----------
    def build_select_page(self):
        panel_rect = self.panel_rect()
        page_width = panel_rect.width()
        page_height = panel_rect.height()

        self.select_page = QWidget(self)
        self.select_page.setGeometry(panel_rect)
        page = self.select_page

        title = glass_title_label('请选择模式', page, 26)
        title.setGeometry(0, 24, page_width, 46)
        self.add_animated_item(title, QPoint(0, 24))

        close_chip = glass_chip('×', page, 18, False)
        close_chip.setGeometry(page_width - 46, 14, 34, 34)
        close_chip.set_click_callback(lambda _text: self.close())

        difficulty_caption = caption_label('选择难度', page)
        difficulty_caption.setGeometry(56, 88, 200, 22)

        difficulty_names = list(level_builder.difficulty_table.keys())
        difficulty_row_width = len(difficulty_names) * difficulty_chip_width + (len(difficulty_names) - 1) * 16
        difficulty_left = (page_width - difficulty_row_width) // 2
        self.difficulty_chips = []
        for index, name in enumerate(difficulty_names):
            chip = glass_chip(name, page)
            chip.setGeometry(difficulty_left + index * (difficulty_chip_width + 16), 114, difficulty_chip_width, main_chip_height)
            chip.set_click_callback(self.select_difficulty)
            chip.set_selected(name == self.selected_difficulty, animated=False)
            self.difficulty_chips.append(chip)
            self.add_animated_item(chip, chip.pos())

        operation_caption = caption_label('选择运算', page)
        operation_caption.setGeometry(56, 182, 220, 22)

        primary_names = list(level_builder.primary_operation_groups)
        primary_row_width = len(primary_names) * main_chip_width + (len(primary_names) - 1) * 20
        primary_left = (page_width - primary_row_width) // 2
        self.operation_chips = []
        for index, name in enumerate(primary_names):
            chip = glass_chip(name, page)
            chip.setGeometry(primary_left + index * (main_chip_width + 20), 208, main_chip_width, main_chip_height)
            chip.set_click_callback(self.select_operation)
            chip.set_selected(name == self.selected_operation, animated=False)
            self.operation_chips.append(chip)
            self.add_animated_item(chip, chip.pos())

        detail_caption = caption_label('更多组合', page)
        detail_caption.setGeometry(56, 274, 220, 22)

        detail_names = list(level_builder.detail_operation_groups)
        detail_gap = 12
        detail_per_row = 5
        detail_row_width = detail_per_row * detail_chip_width + (detail_per_row - 1) * detail_gap
        detail_left = (page_width - detail_row_width) // 2
        self.detail_chips = []
        for index, name in enumerate(detail_names):
            row_index = index // detail_per_row
            column_index = index % detail_per_row
            chip = glass_chip(name, page, 14, True)
            chip.setGeometry(
                detail_left + column_index * (detail_chip_width + detail_gap),
                300 + row_index * (detail_chip_height + 14),
                detail_chip_width, detail_chip_height,
            )
            chip.set_click_callback(self.select_operation)
            chip.set_selected(name == self.selected_operation, animated=False)
            self.detail_chips.append(chip)
            self.add_animated_item(chip, chip.pos())

        self.start_chip = glass_chip('开始生成', page, 18, True)
        self.start_chip.setGeometry((page_width - 240) // 2, page_height - 92, 240, 56)
        self.start_chip.set_click_callback(lambda _text: self.start_exit_transition())
        self.add_animated_item(self.start_chip, self.start_chip.pos())

    def add_animated_item(self, widget, final_position, duration=440):
        opacity_effect = QGraphicsOpacityEffect(widget)
        opacity_effect.setOpacity(0.0)
        widget.setGraphicsEffect(opacity_effect)
        self.animated_items.append({
            'widget': widget,
            'final_position': QPoint(final_position),
            'duration': duration,
            'effect': opacity_effect,
        })

    def play_appear_animation(self):
        for index, item in enumerate(self.animated_items):
            widget = item['widget']
            final_position = item['final_position']
            widget.move(final_position + QPoint(-90, 0))
            item['effect'].setOpacity(0.0)
            appear_group = QParallelAnimationGroup(self)
            move_animation = QPropertyAnimation(widget, b'pos', self)
            move_animation.setDuration(item['duration'])
            move_animation.setStartValue(final_position + QPoint(-90, 0))
            move_animation.setEndValue(final_position)
            move_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
            fade_animation = QPropertyAnimation(item['effect'], b'opacity', self)
            fade_animation.setDuration(item['duration'])
            fade_animation.setStartValue(0.0)
            fade_animation.setEndValue(1.0)
            appear_group.addAnimation(move_animation)
            appear_group.addAnimation(fade_animation)
            QTimer.singleShot(index * 55, appear_group.start)

    def select_difficulty(self, name):
        if self.transition_running:
            return
        self.selected_difficulty = name
        for chip in self.difficulty_chips:
            chip.set_selected(chip.text == name)

    def select_operation(self, name):
        if self.transition_running:
            return
        self.selected_operation = name
        for chip in self.operation_chips + self.detail_chips:
            chip.set_selected(chip.text == name)

    # ---------- 生成页 ----------
    def build_generating_page(self):
        self.generating_page = QWidget(self)
        self.generating_page.setGeometry(self.panel_rect())
        self.generating_page.hide()

        self.generating_icon = QLabel(self.generating_page)
        icon_pixmap = QPixmap(self.icon_paths['info'])
        self.generating_icon.setPixmap(icon_pixmap.scaled(
            150, 150,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        ))
        self.generating_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.generating_text = QLabel('正在生成关卡', self.generating_page)
        self.generating_text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.generating_text.setFont(make_font(22, True))
        self.generating_text.setStyleSheet('color: rgba(26, 42, 74, 235); background: transparent;')

        self.generating_counter = QLabel('0 / ' + str(level_builder.question_count), self.generating_page)
        self.generating_counter.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.generating_counter.setFont(make_font(14, False))
        self.generating_counter.setStyleSheet('color: rgba(46, 62, 88, 170); background: transparent;')

        self.generating_bar = sweep_progress_bar(self.generating_page)
        self.generating_opacity_effect = QGraphicsOpacityEffect(self.generating_page)
        self.generating_opacity_effect.setOpacity(0.0)
        self.generating_page.setGraphicsEffect(self.generating_opacity_effect)

    def layout_generating_page(self):
        if not hasattr(self, 'generating_page'):
            return
        panel_rect = self.panel_rect()
        page_width = panel_rect.width()
        page_height = panel_rect.height()
        self.generating_icon.setGeometry((page_width - 150) // 2, int(page_height * 0.16), 150, 150)
        self.generating_text.setGeometry(0, int(page_height * 0.44), page_width, 40)
        self.generating_counter.setGeometry(0, int(page_height * 0.44) + 42, page_width, 26)
        self.generating_bar.setGeometry(90, page_height - 108, page_width - 180, 3)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if not hasattr(self, 'select_page'):
            return
        panel_rect = self.panel_rect()
        self.select_page.setGeometry(panel_rect)
        self.generating_page.setGeometry(panel_rect)
        self.layout_generating_page()

    # ---------- 过渡 ----------
    def start_exit_transition(self):
        if self.transition_running:
            return
        self.transition_running = True

        exit_group = QParallelAnimationGroup(self)
        for item in self.animated_items:
            widget = item['widget']
            slide_animation = QPropertyAnimation(widget, b'pos', self)
            slide_animation.setDuration(380)
            slide_animation.setStartValue(widget.pos())
            slide_animation.setEndValue(widget.pos() + QPoint(240, 0))
            slide_animation.setEasingCurve(QEasingCurve.Type.InCubic)
            fade_animation = QPropertyAnimation(item['effect'], b'opacity', self)
            fade_animation.setDuration(380)
            fade_animation.setStartValue(item['effect'].opacity())
            fade_animation.setEndValue(0.0)
            exit_group.addAnimation(slide_animation)
            exit_group.addAnimation(fade_animation)
        exit_group.finished.connect(self.clear_select_page)
        self.exit_group = exit_group
        exit_group.start()

    def clear_select_page(self):
        # 先把旧画面整块收掉，别让它跟着窗口一起变大留下残影
        self.select_page.hide()
        opacity_animation = QPropertyAnimation(self, b'windowOpacity', self)
        opacity_animation.setDuration(200)
        opacity_animation.setStartValue(self.windowOpacity())
        opacity_animation.setEndValue(0.5)
        opacity_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        opacity_animation.finished.connect(self.expand_window)
        self.opacity_animation = opacity_animation
        opacity_animation.start()

    def expand_window(self):
        frame_center = self.frameGeometry().center()
        expanded_rect = QRect(
            frame_center.x() - expanded_window_width // 2,
            frame_center.y() - expanded_window_height // 2,
            expanded_window_width, expanded_window_height,
        )
        expand_animation = QPropertyAnimation(self, b'geometry', self)
        expand_animation.setDuration(440)
        expand_animation.setStartValue(self.geometry())
        expand_animation.setEndValue(expanded_rect)
        expand_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        expand_animation.finished.connect(self.show_generating_page)
        self.expand_animation = expand_animation
        expand_animation.start()

    def show_generating_page(self):
        # 窗口到位之后新画面才出来，旧图早收掉了，不会牵着
        self.layout_generating_page()
        self.generating_page.show()
        self.generating_opacity_effect.setOpacity(0.0)
        page_fade_group = QParallelAnimationGroup(self)
        content_fade = QPropertyAnimation(self.generating_opacity_effect, b'opacity', self)
        content_fade.setDuration(240)
        content_fade.setStartValue(0.0)
        content_fade.setEndValue(1.0)
        window_fade = QPropertyAnimation(self, b'windowOpacity', self)
        window_fade.setDuration(240)
        window_fade.setStartValue(0.5)
        window_fade.setEndValue(1.0)
        window_fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        page_fade_group.addAnimation(content_fade)
        page_fade_group.addAnimation(window_fade)
        page_fade_group.finished.connect(self.start_generation)
        self.page_fade_group = page_fade_group
        page_fade_group.start()

    # ---------- 出题 ----------
    def start_generation(self):
        self.generated_questions = []
        self.generated_count = 0
        self.generating_text.setText('正在生成关卡')
        self.generating_counter.setText('0 / ' + str(level_builder.question_count))
        self.level_timer.start()

    def build_one_question(self):
        try:
            question = level_builder.build_question(self.selected_difficulty, self.selected_operation)
        except RuntimeError as error:
            self.level_timer.stop()
            self.generating_text.setText('生成失败：' + str(error))
            print('[Select/LEVEL|ED] 生成失败:', error)
            return
        self.generated_questions.append(question)
        self.generated_count += 1
        self.generating_counter.setText(str(self.generated_count) + ' / ' + str(level_builder.question_count))
        if self.generated_count >= level_builder.question_count:
            self.level_timer.stop()
            self.generating_text.setText('关卡已生成')
            QTimer.singleShot(360, self.finish_generation)

    def finish_generation(self):
        level = {
            'difficulty': self.selected_difficulty,
            'operations': self.selected_operation,
            'questions': self.generated_questions,
        }
        if self.finished_callback is not None:
            self.finished_callback(level)
        self.close()
