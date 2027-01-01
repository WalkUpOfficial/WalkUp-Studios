import ctypes

from PyQt6.QtCore import QPoint, QRectF, Qt, QTimer
from PyQt6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtWidgets import QWidget

# ========== 液态玻璃的公共底子 : 原生模糊 + 玻璃涂装 + 拖动 ==========
panel_margin = 22
panel_radius = 28

def make_font(pixel_size, bold=False):
    font = QFont('Microsoft YaHei UI')
    font.setPixelSize(pixel_size)
    if bold:
        font.setWeight(QFont.Weight.DemiBold)
    return font

def blur_pixmap(source_pixmap, target_width, target_height, shrink_factor=8):
    # 备用的软件模糊：万一系统原生模糊挂不上，才用它兜底
    if source_pixmap is None or source_pixmap.isNull():
        return None
    if target_width < 2 or target_height < 2:
        return None
    small_pixmap = source_pixmap.scaled(
        max(1, int(target_width / shrink_factor)), max(1, int(target_height / shrink_factor)),
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    return small_pixmap.scaled(
        target_width, target_height,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )

class accent_policy(ctypes.Structure):
    _fields_ = [
        ('accent_state', ctypes.c_int),
        ('accent_flags', ctypes.c_int),
        ('gradient_color', ctypes.c_uint),
        ('animation_id', ctypes.c_int),
    ]

class window_composition_attribute_data(ctypes.Structure):
    _fields_ = [
        ('attribute', ctypes.c_uint),
        ('data', ctypes.c_void_p),
        ('size_of_data', ctypes.c_size_t),
    ]

accent_enable_acrylic_blur = 4
accent_enable_blur_behind = 3
window_composition_attribute_accent_policy = 19

def enable_native_blur(window_handle, tint_color=0x8CF4F8FF):
    # 交给 DWM / 显卡合成器去做真正的背景模糊，而不是我们抓屏自己糊
    user32 = ctypes.windll.user32
    set_composition_attribute = getattr(user32, 'SetWindowCompositionAttribute', None)
    if set_composition_attribute is None:
        return False
    set_composition_attribute.argtypes = [ctypes.c_void_p, ctypes.POINTER(window_composition_attribute_data)]
    set_composition_attribute.restype = ctypes.c_int
    for accent_state in (accent_enable_acrylic_blur, accent_enable_blur_behind):
        accent = accent_policy(accent_state, 2, tint_color, 0)
        data = window_composition_attribute_data(
            window_composition_attribute_accent_policy,
            ctypes.cast(ctypes.pointer(accent), ctypes.c_void_p),
            ctypes.sizeof(accent),
        )
        if set_composition_attribute(ctypes.c_void_p(int(window_handle)), ctypes.byref(data)):
            return True
    return False

class glass_window_base(QWidget):
    # 无边框圆角窗 : 上方画玻璃，原生模糊挂在窗口句柄上
    def __init__(self, title_text, icon_pixmap=None):
        super().__init__()
        self.native_blur_active = False
        self.background_snapshot = None
        self.window_drag_offset = None
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowTitle(title_text)
        if icon_pixmap is not None:
            from PyQt6.QtGui import QIcon
            self.setWindowIcon(QIcon(icon_pixmap))

    def panel_rect(self):
        return self.rect().adjusted(panel_margin, panel_margin, -panel_margin, -panel_margin)

    def center_on_screen(self):
        screen = self.screen()
        if screen is None:
            return
        frame = self.frameGeometry()
        frame.moveCenter(screen.availableGeometry().center())
        self.move(frame.topLeft())

    def refresh_background_snapshot(self):
        if self.native_blur_active:
            return
        screen = self.screen()
        if screen is None:
            self.background_snapshot = None
            return
        top_left = self.mapToGlobal(QPoint(0, 0))
        grabbed = screen.grabWindow(0, top_left.x(), top_left.y(), max(1, self.width()), max(1, self.height()))
        self.background_snapshot = None if grabbed.isNull() else grabbed

    def attach_native_blur(self):
        self.native_blur_active = enable_native_blur(int(self.winId()))

    def showEvent(self, event):
        super().showEvent(event)
        QTimer.singleShot(0, self.attach_native_blur)
        QTimer.singleShot(20, self.refresh_background_snapshot)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        panel_rect = QRectF(self.panel_rect())
        glass_path = QPainterPath()
        glass_path.addRoundedRect(panel_rect, panel_radius, panel_radius)

        painter.setPen(Qt.PenStyle.NoPen)
        for layer in range(14):
            spread = 3.0 + layer * 1.8
            layer_alpha = int(30 * (1.0 - layer / 14.0))
            painter.setBrush(QColor(12, 22, 44, layer_alpha))
            shadow_rect = panel_rect.adjusted(-spread, -spread + 5.0, spread, spread + 8.0)
            painter.drawRoundedRect(shadow_rect, panel_radius + spread, panel_radius + spread)

        painter.setClipPath(glass_path)
        if self.native_blur_active:
            # 原生模糊已经在窗后面糊好了，这里只补一层很薄的乳白和方向光
            painter.fillPath(glass_path, QColor(255, 255, 255, 46))
        else:
            blurred = blur_pixmap(self.background_snapshot, int(panel_rect.width()), int(panel_rect.height()), 12)
            if blurred is not None:
                painter.drawPixmap(
                    int(panel_rect.x()), int(panel_rect.y()),
                    int(panel_rect.width()), int(panel_rect.height()),
                    blurred,
                )
            else:
                painter.fillRect(panel_rect, QColor(214, 228, 248))
            painter.fillPath(glass_path, QColor(255, 255, 255, 96))

        sheen = QLinearGradient(panel_rect.left(), panel_rect.top(), panel_rect.right(), panel_rect.bottom())
        sheen.setColorAt(0.0, QColor(255, 255, 255, 122))
        sheen.setColorAt(0.40, QColor(255, 255, 255, 24))
        sheen.setColorAt(1.0, QColor(196, 220, 255, 78))
        painter.fillPath(glass_path, sheen)

        bubble = QRadialGradient(
            panel_rect.left() + panel_rect.width() * 0.2,
            panel_rect.top() + panel_rect.height() * 0.08,
            panel_rect.width() * 0.44,
        )
        bubble.setColorAt(0.0, QColor(255, 255, 255, 76))
        bubble.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillPath(glass_path, bubble)

        painter.setClipping(False)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 210), 1.6))
        painter.drawPath(glass_path)
        inner_path = QPainterPath()
        inner_path.addRoundedRect(panel_rect.adjusted(6.0, 6.0, -6.0, -6.0), panel_radius - 6.0, panel_radius - 6.0)
        painter.setPen(QPen(QColor(255, 255, 255, 100), 1.0))
        painter.drawPath(inner_path)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.window_drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.window_drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.window_drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self.window_drag_offset = None
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
            return
        super().keyPressEvent(event)
