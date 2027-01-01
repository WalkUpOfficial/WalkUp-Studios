from PyQt6.QtCore import QElapsedTimer, QEasingCurve, QRectF, Qt, QTimer, QVariantAnimation
from PyQt6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PyQt6.QtWidgets import QLabel, QWidget

from glass_base import make_font

chip_radius = 16
text_dark = QColor(22, 33, 51)
accent_light = QColor(74, 140, 255)
accent_deep = QColor(52, 110, 226)

def blend_color(start_color, end_color, progress):
    progress = max(0.0, min(1.0, progress))
    return QColor(
        int(start_color.red() + (end_color.red() - start_color.red()) * progress),
        int(start_color.green() + (end_color.green() - start_color.green()) * progress),
        int(start_color.blue() + (end_color.blue() - start_color.blue()) * progress),
        int(start_color.alpha() + (end_color.alpha() - start_color.alpha()) * progress),
    )

class glass_chip(QWidget):
    # 液态玻璃按钮 : 悬停渐亮，选中的时候是慢慢把颜色渐变过去，不是啪一下换色
    def __init__(self, text, parent=None, pixel_size=16, bold=True):
        super().__init__(parent)
        self.text = text
        self.selected = False
        self.hover_progress = 0.0
        self.selection_progress = 0.0
        self.pressed = False
        self.click_callback = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFont(make_font(pixel_size, bold))

        self.hover_animation = QVariantAnimation(self)
        self.hover_animation.setDuration(180)
        self.hover_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.hover_animation.valueChanged.connect(self.update_hover_progress)

        self.selection_animation = QVariantAnimation(self)
        self.selection_animation.setDuration(240)
        self.selection_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.selection_animation.valueChanged.connect(self.update_selection_progress)

    def set_click_callback(self, callback):
        self.click_callback = callback

    def set_selected(self, selected, animated=True):
        self.selected = selected
        target_value = 1.0 if selected else 0.0
        if not animated:
            self.selection_progress = target_value
            self.update()
            return
        self.selection_animation.stop()
        self.selection_animation.setStartValue(self.selection_progress)
        self.selection_animation.setEndValue(target_value)
        self.selection_animation.start()

    def update_hover_progress(self, value):
        self.hover_progress = float(value)
        self.update()

    def update_selection_progress(self, value):
        self.selection_progress = float(value)
        self.update()

    def enterEvent(self, event):
        self.hover_animation.stop()
        self.hover_animation.setStartValue(self.hover_progress)
        self.hover_animation.setEndValue(1.0)
        self.hover_animation.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.hover_animation.stop()
        self.hover_animation.setStartValue(self.hover_progress)
        self.hover_animation.setEndValue(0.0)
        self.hover_animation.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.pressed:
            self.pressed = False
            self.update()
            if self.rect().contains(event.position().toPoint()) and self.click_callback is not None:
                self.click_callback(self.text)
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        chip_rect = QRectF(self.rect().adjusted(1, 1, -1, -1))
        path = QPainterPath()
        path.addRoundedRect(chip_rect, chip_radius, chip_radius)
        painter.setClipPath(path)

        normal_fill_top = QColor(255, 255, 255, int(150 + 60 * self.hover_progress))
        normal_fill_bottom = QColor(255, 255, 255, int(88 + 70 * self.hover_progress))
        if self.selection_progress < 0.999:
            normal_gradient = QLinearGradient(0.0, chip_rect.top(), 0.0, chip_rect.bottom())
            normal_gradient.setColorAt(0.0, normal_fill_top)
            normal_gradient.setColorAt(1.0, normal_fill_bottom)
            painter.setOpacity(1.0 - self.selection_progress)
            painter.fillPath(path, normal_gradient)
            painter.setOpacity(1.0)

        if self.selection_progress > 0.001:
            selected_gradient = QLinearGradient(0.0, chip_rect.top(), 0.0, chip_rect.bottom())
            selected_gradient.setColorAt(0.0, accent_light)
            selected_gradient.setColorAt(1.0, accent_deep)
            painter.setOpacity(self.selection_progress)
            painter.fillPath(path, selected_gradient)
            glow = QRadialGradient(chip_rect.center().x(), chip_rect.bottom(), chip_rect.width() * 0.9)
            glow.setColorAt(0.0, QColor(120, 178, 255, 80))
            glow.setColorAt(1.0, QColor(120, 178, 255, 0))
            painter.fillPath(path, glow)
            painter.setOpacity(1.0)

        painter.setClipping(False)
        normal_border = QColor(255, 255, 255, int(170 + 60 * self.hover_progress))
        border_color = blend_color(normal_border, QColor(255, 255, 255, 240), self.selection_progress)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(border_color, 1.4))
        painter.drawPath(path)

        highlight_path = QPainterPath()
        highlight_path.addRoundedRect(
            chip_rect.x() + 6.0, chip_rect.y() + 4.0,
            chip_rect.width() - 12.0, chip_rect.height() * 0.42,
            chip_radius * 0.7, chip_radius * 0.7,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, int(60 - 14 * self.selection_progress)))
        painter.drawPath(highlight_path)

        painter.setFont(self.font())
        painter.setPen(blend_color(text_dark, QColor(255, 255, 255), self.selection_progress))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text)

        if self.pressed:
            painter.setBrush(QColor(255, 255, 255, 46))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawPath(path)

class glass_title_label(QLabel):
    def __init__(self, text, parent=None, pixel_size=26):
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFont(make_font(pixel_size, True))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setFont(self.font())
        painter.setPen(QColor(255, 255, 255, 150))
        painter.drawText(self.rect().translated(0, 1), Qt.AlignmentFlag.AlignCenter, self.text())
        painter.setPen(QColor(26, 42, 74))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text())

class caption_label(QLabel):
    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setFont(make_font(13, True))
        self.setStyleSheet('color: rgba(46, 62, 88, 190); background: transparent;')

class glass_text_panel(QWidget):
    # 一块玻璃底的字：用来显示正在输入的算式
    def __init__(self, parent=None):
        super().__init__(parent)
        self.text = ''
        self.placeholder = '点下面的数字和运算符'
        self.setFont(make_font(26, True))

    def set_text(self, text):
        self.text = text
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        panel_rect = QRectF(self.rect().adjusted(1, 1, -1, -1))
        path = QPainterPath()
        path.addRoundedRect(panel_rect, 18.0, 18.0)
        painter.setClipPath(path)
        gradient = QLinearGradient(0.0, panel_rect.top(), 0.0, panel_rect.bottom())
        gradient.setColorAt(0.0, QColor(255, 255, 255, 120))
        gradient.setColorAt(1.0, QColor(255, 255, 255, 70))
        painter.fillPath(path, gradient)
        painter.setClipping(False)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 190), 1.3))
        painter.drawPath(path)
        painter.setFont(self.font())
        if self.text:
            painter.setPen(QColor(26, 42, 74))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.text)
        else:
            painter.setPen(QColor(90, 108, 136, 170))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.placeholder)

class thin_time_bar(QWidget):
    # 细条形状的倒计时
    def __init__(self, parent=None):
        super().__init__(parent)
        self.remaining_ratio = 1.0

    def set_remaining_ratio(self, ratio):
        self.remaining_ratio = max(0.0, min(1.0, ratio))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        radius = self.height() / 2.0
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(90, 120, 170, 55))
        painter.drawRoundedRect(QRectF(self.rect()), radius, radius)
        width = self.width() * self.remaining_ratio
        if width <= 0.5:
            return
        if self.remaining_ratio > 0.34:
            color = QColor(120, 190, 255)
        else:
            color = QColor(255, 132, 132)
        painter.setBrush(color)
        painter.drawRoundedRect(QRectF(0.0, 0.0, width, float(self.height())), radius, radius)

class sweep_progress_bar(QWidget):
    # 跟内核加载窗一模一样的跑马灯：正常跑两趟，停一秒，再继续
    move_duration = 1200
    pause_duration = 1000
    stages = (('move', move_duration), ('move', move_duration), ('pause', pause_duration))
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(3)
        self.elapsed_clock = QElapsedTimer()
        self.elapsed_clock.start()
        self.elapsed_time = 0.0
        self.cycle_total = float(sum(duration for _, duration in self.stages))
        self.animation_timer = QTimer(self)
        self.animation_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.animation_timer.setInterval(0)
        self.animation_timer.timeout.connect(self.advance)
        self.animation_timer.start()
    def advance(self):
        self.elapsed_time = self.elapsed_clock.elapsed() % self.cycle_total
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
            block_length = self.width() * 0.30
            travel_span = self.width() + block_length
            block_left = -block_length + travel_span * position
            painter.setBrush(QColor(120, 190, 255))
            painter.drawRoundedRect(QRectF(block_left, 0.0, block_length, float(self.height())), radius, radius)
