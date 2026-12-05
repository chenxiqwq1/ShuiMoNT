"""Simulated-human pacing panel with a restrained liquid-glass surface."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
    QTransform,
)
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QStackedLayout,
    QStyle,
    QStyleOptionButton,
    QVBoxLayout,
    QWidget,
)

from .widgets import Switch


def _font(size: int, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont("SF Pro Display", size)
    if not font.exactMatch():
        font = QFont("Segoe UI Variable", size)
    if not font.exactMatch():
        font = QFont("Microsoft YaHei UI", size)
    font.setWeight(weight)
    return font


class LiquidSlider(QSlider):
    """Thin glass rail with a soft optical knob (no blur, no frosted layer)."""

    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setRange(0, 100)
        self.setFixedHeight(34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _set_from_x(self, x: float) -> None:
        rect = QRectF(self.rect()).adjusted(8, 12, -8, -12)
        if rect.width() <= 1:
            return
        ratio = (x - rect.x()) / rect.width()
        ratio = max(0.0, min(1.0, ratio))
        value = self.minimum() + round(
            (self.maximum() - self.minimum()) * ratio
        )
        if value != self.value():
            self.setValue(int(value))

    def wheelEvent(self, event) -> None:
        # The wheel belongs to the surrounding list: it scrolls the panel,
        # never nudges a value by accident.
        event.ignore()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.setSliderDown(True)
            self._set_from_x(event.position().x())
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self.isSliderDown():
            self._set_from_x(event.position().x())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._set_from_x(event.position().x())
            self.setSliderDown(False)
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(2, 12, -2, -12)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 90))
        painter.drawRoundedRect(rect, rect.height() / 2, rect.height() / 2)
        ratio = 0.0
        if self.maximum() > self.minimum():
            ratio = (self.value() - self.minimum()) / (
                self.maximum() - self.minimum()
            )
        active = QRectF(rect.x(), rect.y(), rect.width() * ratio, rect.height())
        gradient = QLinearGradient(active.topLeft(), active.topRight())
        gradient.setColorAt(0.0, QColor(126, 178, 222, 150))
        gradient.setColorAt(1.0, QColor(168, 205, 230, 180))
        painter.setBrush(gradient)
        painter.drawRoundedRect(active, rect.height() / 2, rect.height() / 2)
        x = rect.x() + rect.width() * ratio
        knob = QRectF(x - 8, rect.center().y() - 8, 16, 16)
        painter.setBrush(QColor(255, 255, 255, 225))
        painter.setPen(QPen(QColor(255, 255, 255, 245), 1))
        painter.drawEllipse(knob)
        painter.setBrush(QColor(255, 255, 255, 150))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(knob.adjusted(3, 3, -3, -3))


class ValueEditor(QWidget):
    """A value that looks like text, but can be clicked and edited in place."""

    valueChanged = Signal(float)

    def __init__(
        self,
        low: float,
        high: float,
        integer: bool,
        value: float,
        parent=None,
    ):
        super().__init__(parent)
        self.low = low
        self.high = high
        self.integer = integer
        self._value = value
        self.setFixedWidth(58)
        self.setFixedHeight(28)
        self._stack = QStackedLayout(self)
        self._stack.setContentsMargins(0, 0, 0, 0)
        self._label = QLabel("")
        self._label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._label.setCursor(Qt.CursorShape.PointingHandCursor)
        self._label.setStyleSheet(
            "QLabel{color:#52616D;background:rgba(255,255,255,52);"
            "border:1px solid rgba(255,255,255,90);border-radius:7px;"
            "font:600 10px 'SF Pro Display';}"
            "QLabel:hover{background:rgba(255,255,255,120);"
            "border-color:rgba(47,128,237,120);}"
        )
        self._label.mousePressEvent = self._begin_edit
        self._stack.addWidget(self._label)
        self._edit = QLineEdit()
        self._edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._edit.setStyleSheet(
            "QLineEdit{color:#244E67;background:rgba(255,255,255,205);"
            "border:1px solid rgba(47,128,237,150);border-radius:7px;"
            "font:600 10px 'SF Pro Display';padding:0 2px;}"
        )
        self._edit.editingFinished.connect(self._commit)
        self._stack.addWidget(self._edit)
        self._stack.setCurrentWidget(self._label)
        self.setToolTip("点击数值可直接输入")
        self._refresh_label()

    def value(self) -> float:
        return self._value

    def _format(self, value: float) -> str:
        return str(int(round(value))) if self.integer else f"{value:.1f}"

    def _refresh_label(self) -> None:
        self._label.setText(self._format(self._value))

    def setValue(self, value: float) -> None:
        self._value = max(self.low, min(self.high, float(value)))
        self._refresh_label()

    def _begin_edit(self, _event) -> None:
        self._edit.setText(self._format(self._value))
        self._stack.setCurrentWidget(self._edit)
        self._edit.setFocus()
        self._edit.selectAll()

    def _commit(self) -> None:
        if self._stack.currentWidget() is not self._edit:
            return
        text = self._edit.text().strip().replace("秒", "").replace("题", "")
        try:
            value = float(text)
        except ValueError:
            value = self._value
        if self.integer:
            value = round(value)
        value = max(self.low, min(self.high, value))
        self._value = value
        self._refresh_label()
        self._stack.setCurrentWidget(self._label)
        self.valueChanged.emit(value)


class LiquidRow(QFrame):
    """A list row: title, small description, and one control."""

    def __init__(self, title: str, subtitle: str, control: QWidget, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self._hover = 0.0
        self._hover_target = 0.0
        self._hover_timer = QTimer(self)
        self._hover_timer.setInterval(16)
        self._hover_timer.timeout.connect(self._hover_tick)
        self.setMinimumHeight(64)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 9, 16, 9)
        layout.setSpacing(12)
        text = QVBoxLayout()
        text.setContentsMargins(0, 0, 0, 0)
        text.setSpacing(3)
        label = QLabel(title)
        label.setFont(_font(13, QFont.Weight.DemiBold))
        label.setStyleSheet("color:#27313A;background:transparent;")
        text.addWidget(label)
        if subtitle:
            note = QLabel(subtitle)
            note.setFont(_font(10))
            note.setStyleSheet("color:#7C8791;background:transparent;")
            note.setWordWrap(True)
            text.addWidget(note)
        layout.addLayout(text, 1)
        layout.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)

    def enterEvent(self, event) -> None:
        self._hover_target = 1.0
        self._hover_timer.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_target = 0.0
        self._hover_timer.start()
        super().leaveEvent(event)

    def _hover_tick(self) -> None:
        self._hover += (self._hover_target - self._hover) * 0.24
        if abs(self._hover_target - self._hover) < 0.002:
            self._hover = self._hover_target
            self._hover_timer.stop()
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        lift = self._hover * 2.0
        rect = QRectF(self.rect()).adjusted(1, 1 - lift, -1, -1 - lift)
        # A faint float shadow; no blur and no effect on child hit testing.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(45, 72, 92, int(10 + 10 * self._hover)))
        painter.drawRoundedRect(rect.adjusted(1, 3 + lift, -1, 5 + lift), 18, 18)
        painter.setPen(
            QPen(
                QColor(255, 255, 255, int(120 + 55 * self._hover)),
                1,
            )
        )
        painter.setBrush(
            QColor(255, 255, 255, int(42 + 22 * self._hover))
        )
        painter.drawRoundedRect(rect, 18, 18)
        # A very thin upper highlight, like a polished glass edge.
        painter.setPen(
            QPen(QColor(255, 255, 255, int(145 + 55 * self._hover)), 1)
        )
        painter.drawLine(
            QPointF(rect.left() + 18, rect.top() + 1),
            QPointF(rect.right() - 18, rect.top() + 1),
        )


class TiltButton(QPushButton):
    """A button that leans toward the cursor and eases back on leave."""

    def __init__(self, text: str, parent=None):
        super().__init__(text, parent)
        self.setMouseTracking(True)
        self._tx = 0.0
        self._ty = 0.0
        self._cx = 0.0
        self._cy = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)

    def enterEvent(self, event) -> None:
        self._timer.start()
        super().enterEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self.width() > 1 and self.height() > 1:
            self._tx = max(
                -1.0,
                min(1.0, (event.position().x() / self.width() - 0.5) * 2.0),
            )
            self._ty = max(
                -1.0,
                min(1.0, (event.position().y() / self.height() - 0.5) * 2.0),
            )
            self._timer.start()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self._tx = 0.0
        self._ty = 0.0
        self._timer.start()
        super().leaveEvent(event)

    def _tick(self) -> None:
        self._cx += (self._tx - self._cx) * 0.24
        self._cy += (self._ty - self._cy) * 0.24
        if (
            abs(self._tx) < 0.001
            and abs(self._ty) < 0.001
            and abs(self._cx) < 0.002
            and abs(self._cy) < 0.002
        ):
            self._cx = self._cy = 0.0
            self._timer.stop()
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        center = QRectF(self.rect()).center()
        transform = QTransform()
        transform.translate(center.x(), center.y())
        # Around five degrees at the edge, plus a shallow optical lean.
        transform.rotate(self._cx * 5.0)
        transform.shear(self._cx * 0.045, -self._cy * 0.045)
        transform.scale(
            1.0 - abs(self._cy) * 0.035,
            1.0 - abs(self._cx) * 0.035,
        )
        transform.translate(-center.x(), -center.y())
        painter.setTransform(transform, True)
        option = QStyleOptionButton()
        self.initStyleOption(option)
        self.style().drawControl(
            QStyle.ControlElement.CE_PushButton,
            option,
            painter,
            self,
        )


class SimHumanDialog(QDialog):
    changed = Signal()

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowFlags(
            Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(False)
        self.resize(560, 720)
        self._backdrop = QImage()
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._advance)
        self._timer.start()
        self._build()

    def prepare_backdrop(self) -> None:
        """Capture and softly blur the parent page before the panel is shown.

        Only the backdrop is blurred; the controls and text stay sharp.
        """
        parent = self.parentWidget()
        source = None
        if parent is not None:
            source = parent.window().grab()
        if source is None or source.isNull():
            screen = QGuiApplication.screenAt(self.geometry().center())
            if screen is None:
                screen = QGuiApplication.primaryScreen()
            if screen is None:
                return
            source = screen.grabWindow(
                0,
                self.x(),
                self.y(),
                self.width(),
                self.height(),
            )
        image = source.toImage()
        if image.isNull():
            return
        # A very cheap optical blur: downscale, then smooth back up. No
        # QGraphicsBlurEffect and no blur applied to any child control.
        small = image.scaled(
            max(1, image.width() // 14),
            max(1, image.height() // 14),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._backdrop = small.scaled(
            self.size(),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 22)
        outer.setSpacing(14)
        title = QLabel("模拟真人")
        title.setFont(_font(24, QFont.Weight.Bold))
        title.setStyleSheet("color:#202932;background:transparent;")
        outer.addWidget(title)
        subtitle = QLabel("节奏、停顿与点击位置 · 只影响操作表现，不改变答案")
        subtitle.setFont(_font(11))
        subtitle.setStyleSheet("color:#75818C;background:transparent;")
        outer.addWidget(subtitle)

        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea{background:transparent;border:none;}")
        body = QWidget()
        body.setStyleSheet("background:transparent;")
        rows = QVBoxLayout(body)
        rows.setContentsMargins(0, 4, 0, 4)
        rows.setSpacing(8)

        self.enabled = Switch()
        self.enabled.setChecked(
            bool(self.settings.value("sim/enabled", False, bool))
        )
        self.enabled.toggled.connect(self._save)
        rows.addWidget(
            LiquidRow(
                "启用模拟真人",
                "用更自然的等待和点击位置代替固定节奏",
                self.enabled,
            )
        )

        self.think = self._slider("sim/think", 3.0, 0.5, 12.0)
        rows.addWidget(
            LiquidRow("思考停顿", "看到题后先停一会再点", self._slider_box(self.think, "秒"))
        )

        self.gap = self._slider("sim/gap", 1.1, 0.2, 5.0)
        rows.addWidget(
            LiquidRow("选项间隔", "多选题两项之间稍微停一下", self._slider_box(self.gap, "秒"))
        )

        self.page = self._slider("sim/page", 2.4, 0.5, 8.0)
        rows.addWidget(
            LiquidRow("翻页停顿", "答案落定后再翻下一题", self._slider_box(self.page, "秒"))
        )

        self.fatigue = self._slider("sim/fatigue", 15.0, 5.0, 60.0)
        rows.addWidget(
            LiquidRow(
                "疲劳停顿",
                "连续做很多题后，偶尔多停一会",
                self._slider_box(self.fatigue, "秒"),
            )
        )
        self._fatigue_chance = self._slider(
            "sim/fatigue_chance", 18, 5, 50
        )
        rows.addWidget(
            LiquidRow(
                "疲劳概率",
                "每题随机触发，不做固定题数",
                self._slider_box(self._fatigue_chance, "%"),
            )
        )

        self.random_tap = Switch()
        self.random_tap.setChecked(
            bool(self.settings.value("quiz/random_tap", False, bool))
        )
        self.random_tap.toggled.connect(self._save_random)
        rows.addWidget(
            LiquidRow(
                "随机误差",
                "只在正确答案选项内随机取点，不改变答案",
                self.random_tap,
            )
        )
        rows.addStretch(1)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.addStretch(1)
        close = TiltButton("完成")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setFixedSize(104, 36)
        close.setStyleSheet(
            "QPushButton{color:#174A6B;font:600 12px 'SF Pro Display';"
            "background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            "stop:0 rgba(255,255,255,248),stop:0.48 rgba(218,242,255,240),"
            "stop:1 rgba(126,198,242,235));"
            "border:1px solid rgba(255,255,255,220);border-radius:18px;}"
            "QPushButton:hover{color:#103E5A;"
            "background:qlineargradient(x1:0,y1:0,x2:1,y2:1,"
            "stop:0 rgba(255,255,255,255),stop:0.48 rgba(205,237,255,248),"
            "stop:1 rgba(96,181,236,245));}"
            "QPushButton:pressed{background:rgba(178,222,246,245);"
            "padding-top:2px;padding-bottom:0px;}"
        )
        close.clicked.connect(self.accept)
        footer.addWidget(close)
        outer.addLayout(footer)
        watermark = QLabel(
            "3301873699@qq.com   ·   Powered by DeepSeek-V4.1-Flash"
        )
        watermark.setFont(_font(9))
        watermark.setStyleSheet("color:rgba(95,112,124,105);background:transparent;")
        watermark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        outer.addWidget(watermark)

    def _slider(self, key: str, default: float, low: float, high: float) -> LiquidSlider:
        slider = LiquidSlider()
        slider.setRange(0, 100)
        value = float(self.settings.value(key, default, float))
        value = max(low, min(high, value))
        slider.setProperty("minimum_value", low)
        slider.setProperty("maximum_value", high)
        slider.setValue(round((value - low) / (high - low) * 100))
        slider.valueChanged.connect(self._save)
        return slider

    def _slider_box(self, slider: LiquidSlider, unit: str) -> QWidget:
        box = QWidget()
        layout = QHBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        slider.setFixedWidth(132)
        low = float(slider.property("minimum_value"))
        high = float(slider.property("maximum_value"))
        integer = key_is_int(slider)
        initial = low + (high - low) * slider.value() / 100
        editor = ValueEditor(low, high, integer, initial)
        layout.addWidget(slider)
        layout.addWidget(editor)
        label = QLabel(unit)
        label.setFont(_font(9))
        label.setStyleSheet("color:#89949D;background:transparent;")
        layout.addWidget(label)

        def slider_to_editor(*_args) -> None:
            low = float(slider.property("minimum_value"))
            high = float(slider.property("maximum_value"))
            number = low + (high - low) * slider.value() / 100
            editor.setValue(number)

        def editor_to_slider(value: float) -> None:
            low = float(slider.property("minimum_value"))
            high = float(slider.property("maximum_value"))
            if high <= low:
                return
            slider.setValue(round((value - low) / (high - low) * 100))

        slider.valueChanged.connect(slider_to_editor)
        editor.valueChanged.connect(editor_to_slider)
        return box

    def _save(self, *_args) -> None:
        for slider, key in (
            (self.think, "sim/think"),
            (self.gap, "sim/gap"),
            (self.page, "sim/page"),
            (self.fatigue, "sim/fatigue"),
            (self._fatigue_chance, "sim/fatigue_chance"),
        ):
            low = float(slider.property("minimum_value"))
            high = float(slider.property("maximum_value"))
            number = low + (high - low) * slider.value() / 100
            if key == "sim/fatigue_chance":
                value = int(round(number))
            else:
                value = round(number, 1)
            self.settings.setValue(key, value)
        self.settings.setValue("sim/enabled", self.enabled.isChecked())
        self.settings.sync()
        self.changed.emit()

    def _save_random(self, checked: bool) -> None:
        self.settings.setValue("quiz/random_tap", bool(checked))
        self.settings.sync()
        self.changed.emit()

    def _advance(self) -> None:
        self._phase = (self._phase + 0.012) % 1.0
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(10, 10, -10, -10)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(40, 56, 68, 30))
        painter.drawRoundedRect(rect.adjusted(0, 4, 0, 6), 32, 32)
        path = QPainterPath()
        path.addRoundedRect(rect, 32, 32)
        if not self._backdrop.isNull():
            painter.save()
            painter.setClipPath(path)
            painter.drawImage(rect, self._backdrop)
            painter.restore()
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(249, 251, 253, 168))
        gradient.setColorAt(0.45, QColor(241, 246, 250, 154))
        gradient.setColorAt(1.0, QColor(229, 236, 242, 170))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor(255, 255, 255, 210), 1))
        painter.drawRoundedRect(rect, 32, 32)
        # Slow, restrained optical caustic; no blur and no texture.
        highlight = QRadialGradient(
            rect.left() + rect.width() * (0.25 + 0.15 * math.sin(self._phase * 2 * math.pi)),
            rect.top() + rect.height() * 0.18,
            rect.width() * 0.6,
        )
        highlight.setColorAt(0.0, QColor(255, 255, 255, 30))
        highlight.setColorAt(0.5, QColor(255, 255, 255, 10))
        highlight.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(highlight)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(rect.adjusted(2, 2, -2, -2), 30, 30)
        # Slight lens dispersion near the top edge.
        dispersion = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.top())
        dispersion.setColorAt(0.0, QColor(110, 165, 210, 0))
        dispersion.setColorAt(0.35, QColor(110, 165, 210, 20))
        dispersion.setColorAt(0.55, QColor(220, 180, 205, 12))
        dispersion.setColorAt(1.0, QColor(110, 165, 210, 0))
        painter.setBrush(dispersion)
        painter.drawRoundedRect(rect.adjusted(3, 3, -3, -3), 29, 29)


def key_is_int(slider: LiquidSlider) -> bool:
    return float(slider.property("maximum_value")) >= 20
