"""Ink-glass widgets: gradient background, glass cards, motion controls and states."""

from __future__ import annotations

import math
from typing import Iterable

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Property,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QFontMetrics,
    QGuiApplication,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
    QTransform,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QLayout,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTextBrowser,
    QSizePolicy,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .backend import (
    Device,
    DeviceInfo,
    find_window_for_pid,
    resource_path,
    window_alive,
    window_minimized,
    window_rect,
)
from .icons import svg_icon

INK = "#12344D"
BLUE = "#2F80ED"
CYAN = "#22C7E8"
MUTED = "#7B98AB"


def qcolor(value: str, alpha: int = 255) -> QColor:
    color = QColor(value)
    color.setAlpha(alpha)
    return color


class LiquidBackground(QWidget):
    """A slowly moving blue wash with a faint 12-column-style grid."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(60)
        self._timer.timeout.connect(self._tick)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)

    def _tick(self) -> None:
        self._phase = (self._phase + 0.014) % (math.pi * 2)
        self.update()

    def showEvent(self, event) -> None:
        self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect())
        width, height = rect.width(), rect.height()

        base = QLinearGradient(rect.topLeft(), rect.bottomRight())
        base.setColorAt(0.0, QColor("#F5FBFF"))
        base.setColorAt(0.40, QColor("#E5F4FF"))
        base.setColorAt(0.72, QColor("#D8ECFF"))
        base.setColorAt(1.0, QColor("#EFF8FF"))
        painter.fillRect(rect, base)

        phase = self._phase
        blobs = [
            (0.16 + math.sin(phase) * 0.025, 0.18 + math.cos(phase * 0.8) * 0.02, 0.46, "#4AA8FF", 72),
            (0.88 + math.cos(phase * 0.7) * 0.02, 0.10 + math.sin(phase * 0.9) * 0.02, 0.36, "#22CFE6", 62),
            (0.68 + math.sin(phase * 0.6 + 1.2) * 0.03, 0.88, 0.50, "#7FB6FF", 54),
            (0.32, 0.78 + math.cos(phase * 0.5) * 0.02, 0.38, "#B8E8FF", 58),
        ]
        for cx, cy, radius, color, alpha in blobs:
            center = QPointF(width * cx, height * cy)
            glow = QRadialGradient(center, width * radius)
            glow.setColorAt(0.0, qcolor(color, alpha))
            glow.setColorAt(0.55, qcolor(color, int(alpha * 0.34)))
            glow.setColorAt(1.0, qcolor(color, 0))
            painter.fillRect(rect, glow)

        # Faint grid gives the composition its 12-column rhythm.
        painter.setPen(QPen(QColor(23, 78, 112, 12), 1))
        step = 38
        x = 0
        while x < width:
            painter.drawLine(QPointF(x, 0), QPointF(x, height))
            x += step
        y = 0
        while y < height:
            painter.drawLine(QPointF(0, y), QPointF(width, y))
            y += step

        # A soft top-left specular light makes the glass feel lit.
        sheen = QRadialGradient(QPointF(width * 0.18, -height * 0.15), width * 0.8)
        sheen.setColorAt(0.0, QColor(255, 255, 255, 210))
        sheen.setColorAt(0.55, QColor(255, 255, 255, 40))
        sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillRect(rect, sheen)


class LogoMark(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(42, 42)
        self._pixmap = QPixmap(str(resource_path("assets/logo.png")))

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.8, 0.8, 40.4, 40.4)
        path = QPainterPath()
        path.addRoundedRect(rect, 13, 13)

        if not self._pixmap.isNull():
            painter.save()
            painter.setClipPath(path)
            scaled = self._pixmap.scaled(
                int(rect.width() * 2),
                int(rect.height() * 2),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawPixmap(rect.toRect(), scaled)
            painter.restore()
        else:
            gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
            gradient.setColorAt(0.0, QColor("#2F80ED"))
            gradient.setColorAt(0.55, QColor("#2D9CFF"))
            gradient.setColorAt(1.0, QColor("#22CFE6"))
            painter.setBrush(gradient)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(rect, 13, 13)
            painter.setPen(QColor("#FFFFFF"))
            font = QFont("Microsoft YaHei UI", 19)
            font.setWeight(QFont.Weight.Bold)
            painter.setFont(font)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "水")

        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(255, 255, 255, 210), 1.2))
        painter.drawRoundedRect(rect, 13, 13)


class GlassChoiceDialog(QDialog):
    """Frameless glass list picker used by API/local-model setup."""

    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        message: str,
        items: list[str],
    ):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint
        )
        self.setObjectName("glassChoice")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet(
            "QDialog#glassChoice { background: transparent; }"
        )
        self.setModal(True)
        self._selected = ""
        self.setMinimumWidth(560)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 20)
        layout.setSpacing(10)
        title_label = QLabel(title)
        title_label.setStyleSheet(
            "color:#12344D;font-size:18px;font-weight:700;"
        )
        layout.addWidget(title_label)
        message_label = QLabel(message)
        message_label.setWordWrap(True)
        message_label.setStyleSheet("color:#527C97;font-size:12px;")
        layout.addWidget(message_label)

        self.list = QListWidget()
        self.list.setObjectName("glassChoiceList")
        self.list.setMinimumHeight(min(320, max(150, len(items) * 46 + 12)))
        self.list.setStyleSheet(
            "QListWidget#glassChoiceList {"
            " background: rgba(255,255,255,0.34);"
            " border: 1px solid rgba(255,255,255,0.9);"
            " border-radius: 14px; padding: 6px; outline: none;"
            "}"
            "QListWidget#glassChoiceList::item {"
            " color:#31566D; padding: 10px 12px; border-radius: 9px;"
            "}"
            "QListWidget#glassChoiceList::item:hover {"
            " background: rgba(47,128,237,0.10);"
            "}"
            "QListWidget#glassChoiceList::item:selected {"
            " background: qlineargradient(x1:0,y1:0,x2:1,y2:0,"
            " stop:0 #2F80ED, stop:1 #22BFE8); color:#FFFFFF;"
            "}"
        )
        for text in items:
            self.list.addItem(QListWidgetItem(text))
        if items:
            self.list.setCurrentRow(0)
        self.list.itemDoubleClicked.connect(lambda _item: self._accept())
        layout.addWidget(self.list, 1)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(8)
        buttons.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setObjectName("compactButton")
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        ok = QPushButton("确定")
        ok.setObjectName("primaryButton")
        ok.setCursor(Qt.CursorShape.PointingHandCursor)
        ok.clicked.connect(self._accept)
        buttons.addWidget(ok)
        layout.addLayout(buttons)

    def _accept(self) -> None:
        item = self.list.currentItem()
        if item is None:
            return
        self._selected = item.text()
        self.accept()

    def selected_text(self) -> str:
        return self._selected

    def showEvent(self, event) -> None:
        super().showEvent(event)
        parent = self.parentWidget()
        if parent is not None:
            center = parent.window().geometry().center()
            self.move(
                center.x() - self.width() // 2,
                center.y() - self.height() // 2,
            )

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(28, 78, 120, 28))
        painter.drawRoundedRect(rect.adjusted(1, 5, -1, 3), 22, 22)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(255, 255, 255, 246))
        gradient.setColorAt(0.6, QColor(245, 252, 255, 242))
        gradient.setColorAt(1.0, QColor(225, 245, 255, 240))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor(255, 255, 255, 248), 1.4))
        painter.drawRoundedRect(rect, 22, 22)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(47, 128, 237, 44), 1.0))
        painter.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), 20, 20)


class GlassCheckListDialog(QDialog):
    """Frameless glass list with independent check marks (multi-select)."""

    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        message: str,
        items: list[tuple[str, str]],
        selected: set[str],
    ):
        super().__init__(parent)
        self.setObjectName("glassCheckList")
        self.setWindowFlags(
            Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setStyleSheet(
            "QDialog#glassCheckList { background: transparent; }"
        )
        self.setModal(True)
        self.resize(560, min(520, 190 + len(items) * 44))
        self._selected = set(selected)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 20)
        layout.setSpacing(10)
        title_label = QLabel(title)
        title_label.setStyleSheet(
            "color:#12344D;font-size:18px;font-weight:700;"
        )
        layout.addWidget(title_label)
        message_label = QLabel(message)
        message_label.setWordWrap(True)
        message_label.setStyleSheet("color:#527C97;font-size:12px;")
        layout.addWidget(message_label)

        self.list = QListWidget()
        self.list.setObjectName("glassCheckListItems")
        self.list.setSelectionMode(QListWidget.SelectionMode.NoSelection)
        self.list.setStyleSheet(
            "QListWidget#glassCheckListItems {"
            " background: rgba(255,255,255,0.34);"
            " border: 1px solid rgba(255,255,255,0.9);"
            " border-radius: 14px; padding: 6px; outline: none;"
            "}"
            "QListWidget#glassCheckListItems::item {"
            " color:#31566D; padding: 10px 12px; border-radius: 9px;"
            "}"
            "QListWidget#glassCheckListItems::item:hover {"
            " background: rgba(47,128,237,0.10);"
            "}"
        )
        for token, label in items:
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, token)
            item.setData(Qt.ItemDataRole.UserRole + 1, label)
            self.list.addItem(item)
            self._refresh(item)
        layout.addWidget(self.list, 1)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setObjectName("compactButton")
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        ok = QPushButton("确定")
        ok.setObjectName("primaryButton")
        ok.setCursor(Qt.CursorShape.PointingHandCursor)
        ok.clicked.connect(self.accept)
        buttons.addWidget(ok)
        layout.addLayout(buttons)
        self.list.itemClicked.connect(self._toggle)

    def _refresh(self, item: QListWidgetItem) -> None:
        token = str(item.data(Qt.ItemDataRole.UserRole))
        label = str(item.data(Qt.ItemDataRole.UserRole + 1))
        checked = token in self._selected
        item.setText(("✓  " if checked else "○  ") + label)
        item.setForeground(
            QColor("#1B6FB5") if checked else QColor("#31566D")
        )

    def _toggle(self, item: QListWidgetItem) -> None:
        token = str(item.data(Qt.ItemDataRole.UserRole))
        if token in self._selected:
            self._selected.discard(token)
        else:
            self._selected.add(token)
        self._refresh(item)

    def selected_tokens(self) -> list[str]:
        return [
            str(self.list.item(i).data(Qt.ItemDataRole.UserRole))
            for i in range(self.list.count())
            if str(self.list.item(i).data(Qt.ItemDataRole.UserRole))
            in self._selected
        ]

    def showEvent(self, event) -> None:
        super().showEvent(event)
        parent = self.parentWidget()
        if parent is not None:
            center = parent.window().geometry().center()
            self.move(
                center.x() - self.width() // 2,
                center.y() - self.height() // 2,
            )

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(28, 78, 120, 28))
        painter.drawRoundedRect(rect.adjusted(1, 5, -1, 3), 22, 22)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(255, 255, 255, 246))
        gradient.setColorAt(0.6, QColor(245, 252, 255, 242))
        gradient.setColorAt(1.0, QColor(225, 245, 255, 240))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor(255, 255, 255, 248), 1.4))
        painter.drawRoundedRect(rect, 22, 22)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(47, 128, 237, 44), 1.0))
        painter.drawRoundedRect(
            rect.adjusted(1.5, 1.5, -1.5, -1.5), 20, 20
        )


class MorphDialog(QDialog):
    """A dialog that grows out of an anchor button and shrinks back to it."""

    closed = Signal()

    def __init__(self, parent: QWidget | None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(False)
        self._anchor_rect = QRect()
        self._natural_size = QSize()
        self._closing = False
        self._geom_anim = QPropertyAnimation(self, b"geometry", self)
        self._geom_anim.setDuration(420)
        self._geom_anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._geom_anim.finished.connect(self._geometry_done)
        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setDuration(240)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def open_from(self, anchor: QWidget) -> None:
        parent = self.parentWidget()
        if self._natural_size.isEmpty():
            self._natural_size = self.size()
        target = QRect(QPoint(0, 0), self._natural_size)
        if parent is not None:
            target.moveCenter(parent.window().geometry().center())
        else:
            screen = QGuiApplication.primaryScreen()
            if screen is not None:
                target.moveCenter(screen.availableGeometry().center())
        self._anchor_rect = QRect(anchor.mapToGlobal(QPoint(0, 0)), anchor.size())
        self.setMinimumSize(0, 0)
        if self.layout() is not None:
            self.layout().setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        self.setWindowOpacity(0.0)
        self.show()
        self.setGeometry(self._anchor_rect)
        self.raise_()
        self._closing = False
        self._fade_anim.stop()
        self._fade_anim.setStartValue(0.0)
        self._fade_anim.setEndValue(1.0)
        self._fade_anim.start()
        self._geom_anim.stop()
        self._geom_anim.setDuration(420)
        self._geom_anim.setStartValue(self._anchor_rect)
        self._geom_anim.setEndValue(target)
        self._geom_anim.start()

    def request_close(self) -> None:
        if self._closing or not self.isVisible():
            return
        self._closing = True
        self._fade_anim.stop()
        self._fade_anim.setStartValue(self.windowOpacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.start()
        self._geom_anim.stop()
        self._geom_anim.setDuration(360)
        self._geom_anim.setStartValue(self.geometry())
        self._geom_anim.setEndValue(self._anchor_rect)
        self._geom_anim.start()

    def _geometry_done(self) -> None:
        if not self._closing:
            return
        self._closing = False
        self.hide()
        self.closed.emit()

    def reject(self) -> None:
        self.request_close()

    def accept(self) -> None:
        self.request_close()

    def closeEvent(self, event) -> None:
        if self._closing:
            event.accept()
            return
        event.ignore()
        self.request_close()


class GlassTextDialog(MorphDialog):
    """Frameless glass dialog for long rich-text content (changelog)."""

    def __init__(self, parent: QWidget | None, title: str, html: str):
        super().__init__(parent)
        self.setObjectName("glassTextDialog")
        self.setStyleSheet(
            "QDialog#glassTextDialog { background: transparent; }"
        )
        self.resize(720, 650)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 18)
        layout.setSpacing(10)
        title_label = QLabel(title)
        title_label.setStyleSheet(
            "color:#12344D;font-size:19px;font-weight:700;"
        )
        layout.addWidget(title_label)
        self.view = QTextBrowser()
        self.view.setObjectName("changelogView")
        self.view.setOpenExternalLinks(False)
        self.view.setFrameShape(QFrame.Shape.NoFrame)
        self.view.setStyleSheet(
            "QTextBrowser#changelogView {"
            " background: transparent; border: none; color: #31566D;"
            " padding: 2px 8px 2px 2px;"
            "}"
            "QScrollBar:vertical { background: transparent; width: 8px; margin: 2px; }"
            "QScrollBar::handle:vertical { background: rgba(47,128,237,.28);"
            " border-radius: 4px; min-height: 34px; }"
            "QScrollBar::handle:vertical:hover { background: rgba(47,128,237,.48); }"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {"
            " height: 0; background: transparent;"
            "}"
        )
        # Heavy rich text (changelog) is laid out after the dialog is shown,
        # so opening the panel doesn't freeze before the morph animation.
        self._pending_html = html
        self._html_loaded = False
        layout.addWidget(self.view, 1)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.addStretch(1)
        close = QPushButton("关闭")
        close.setObjectName("primaryButton")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        layout.addLayout(buttons)

    def _load_html(self) -> None:
        if self._html_loaded or not self._pending_html:
            return
        self._html_loaded = True
        html = self._pending_html
        self._pending_html = ""
        self.view.setHtml(html)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        parent = self.parentWidget()
        if parent is not None:
            center = parent.window().geometry().center()
            self.move(
                center.x() - self.width() // 2,
                center.y() - self.height() // 2,
            )

        QTimer.singleShot(0, self._load_html)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(28, 78, 120, 28))
        painter.drawRoundedRect(rect.adjusted(1, 5, -1, 3), 22, 22)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(255, 255, 255, 246))
        gradient.setColorAt(0.6, QColor(245, 252, 255, 242))
        gradient.setColorAt(1.0, QColor(225, 245, 255, 240))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor(255, 255, 255, 248), 1.4))
        painter.drawRoundedRect(rect, 22, 22)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(47, 128, 237, 44), 1.0))
        painter.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), 20, 20)


class GlassSelectPopup(QWidget):
    selected = Signal(int)

    def __init__(self, items: list[tuple[str, str]], current: int, parent=None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self._items = items
        self._current = current
        self._hover = current
        self._item_h = 36
        self._pad = 7
        self._width = 136
        self._height = self._pad * 2 + self._item_h * len(items)
        self.resize(self._width, self._height)

    def show_below(self, anchor: QWidget) -> None:
        origin = anchor.mapToGlobal(QPoint(0, anchor.height() + 6))
        screen = QGuiApplication.screenAt(origin)
        if screen is not None:
            avail = screen.availableGeometry()
            x = min(max(origin.x(), avail.left()), avail.right() - self.width())
            y = origin.y()
            if y + self.height() > avail.bottom():
                y = anchor.mapToGlobal(QPoint(0, 0)).y() - self.height() - 6
            origin = QPoint(x, y)
        self.move(origin)
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(150)
        self._fade.setStartValue(0.0)
        self._fade.setEndValue(1.0)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade.start()

    def _index_at(self, y: float) -> int:
        index = int((y - self._pad) // self._item_h)
        if 0 <= index < len(self._items):
            return index
        return -1

    def mouseMoveEvent(self, event) -> None:
        index = self._index_at(event.position().y())
        if index != self._hover:
            self._hover = index
            self.update()

    def leaveEvent(self, _event) -> None:
        self._hover = -1
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        index = self._index_at(event.position().y())
        if index >= 0:
            self.selected.emit(index)
        self.close()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        radius = 15.0

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(28, 78, 120, 26))
        painter.drawRoundedRect(rect.adjusted(1, 4, -1, 2), radius, radius)

        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(255, 255, 255, 250))
        gradient.setColorAt(0.6, QColor(245, 252, 255, 244))
        gradient.setColorAt(1.0, QColor(225, 245, 255, 240))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor(255, 255, 255, 250), 1.2))
        painter.drawRoundedRect(rect, radius, radius)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(47, 128, 237, 40), 1.0))
        painter.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), radius - 1, radius - 1)

        font = QFont("Microsoft YaHei UI", 10)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        for index, (label, _value) in enumerate(self._items):
            item_rect = QRectF(
                rect.x() + self._pad,
                rect.y() + self._pad + index * self._item_h,
                rect.width() - self._pad * 2,
                self._item_h,
            )
            if index == self._hover:
                hover = QLinearGradient(item_rect.topLeft(), item_rect.topRight())
                hover.setColorAt(0.0, QColor(47, 128, 237, 34))
                hover.setColorAt(1.0, QColor(34, 199, 232, 26))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(hover)
                painter.drawRoundedRect(item_rect, 10, 10)
            painter.setPen(QColor("#1B6FB5") if index == self._current else QColor("#31566D"))
            painter.drawText(
                item_rect.adjusted(12, 0, -28, 0),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                label,
            )
            if index == self._current:
                painter.setBrush(QColor("#2F80ED"))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.drawEllipse(
                    QPointF(item_rect.right() - 12, item_rect.center().y()),
                    3.2,
                    3.2,
                )


class GlassSelect(QWidget):
    currentIndexChanged = Signal(int)

    def __init__(self, items: list[tuple[str, str]], parent: QWidget | None = None):
        super().__init__(parent)
        self._items = items
        self._index = 0
        self._hover = False
        self._popup: GlassSelectPopup | None = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(30)
        self.setMinimumWidth(76)
        self.setMouseTracking(True)

    def currentIndex(self) -> int:
        return self._index

    def currentData(self):
        if 0 <= self._index < len(self._items):
            return self._items[self._index][1]
        return None

    def currentText(self) -> str:
        if 0 <= self._index < len(self._items):
            return self._items[self._index][0]
        return ""

    def findData(self, data) -> int:
        for index, (_label, value) in enumerate(self._items):
            if value == data:
                return index
        return -1

    def setCurrentIndex(self, index: int) -> None:
        if not (0 <= index < len(self._items)) or index == self._index:
            return
        self._index = index
        self.update()
        self.currentIndexChanged.emit(index)

    def enterEvent(self, _event) -> None:
        self._hover = True
        self.update()

    def leaveEvent(self, _event) -> None:
        self._hover = False
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return
        popup = GlassSelectPopup(self._items, self._index, self)
        popup.selected.connect(self._choose)
        self._popup = popup
        popup.show_below(self)

    def _choose(self, index: int) -> None:
        self.setCurrentIndex(index)
        self._popup = None

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        radius = 13.0
        gradient = QLinearGradient(rect.topLeft(), rect.topRight())
        if self._hover:
            gradient.setColorAt(0.0, QColor(255, 255, 255, 238))
            gradient.setColorAt(1.0, QColor(222, 244, 255, 238))
        else:
            gradient.setColorAt(0.0, QColor(255, 255, 255, 196))
            gradient.setColorAt(1.0, QColor(235, 249, 255, 196))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor(255, 255, 255, 240), 1.2))
        painter.drawRoundedRect(rect, radius, radius)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(47, 128, 237, 50), 1.0))
        painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), radius - 1, radius - 1)

        font = QFont("Microsoft YaHei UI", 10)
        font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(font)
        painter.setPen(QColor("#31566D"))
        painter.drawText(
            rect.adjusted(11, 0, -24, 0),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.currentText(),
        )
        pen = QPen(QColor("#527C97"), 1.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        cx = rect.right() - 12
        cy = rect.center().y()
        painter.drawLine(QPointF(cx - 3.5, cy - 1.8), QPointF(cx, cy + 1.8))
        painter.drawLine(QPointF(cx, cy + 1.8), QPointF(cx + 3.5, cy - 1.8))


class NoticeMorph(QWidget):
    """A glass capsule that fluidly morphs into a notice panel."""

    closed = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.hide()
        self._value = 0.0
        self._from = QRectF()
        self._to = QRectF()
        self._closing = False
        self._auto_close_timer = QTimer(self)
        self._auto_close_timer.setSingleShot(True)
        self._auto_close_timer.timeout.connect(self._auto_close)
        self._anim = QPropertyAnimation(self, b"morph", self)
        self._anim.setDuration(620)
        self._anim.setEasingCurve(QEasingCurve.Type.OutQuint)
        self._anim.finished.connect(self._on_anim_finished)

    def _get_morph(self) -> float:
        return self._value

    def _set_morph(self, value: float) -> None:
        self._value = max(0.0, min(1.0, float(value)))
        rect = QRectF(
            self._from.x() + (self._to.x() - self._from.x()) * self._value,
            self._from.y() + (self._to.y() - self._from.y()) * self._value,
            self._from.width() + (self._to.width() - self._from.width()) * self._value,
            self._from.height()
            + (self._to.height() - self._from.height()) * self._value,
        )
        self.setGeometry(rect.toRect())
        self.update()

    morph = Property(float, _get_morph, _set_morph)

    def open_from(
        self, button: QWidget, auto_close_ms: int = 0
    ) -> None:
        self._auto_close_timer.stop()
        parent = self.parentWidget()
        if parent is None:
            return
        top_left = button.mapTo(parent, QPoint(0, 0))
        self._from = QRectF(top_left, button.size())
        panel_width = min(430, max(320, parent.width() - 56))
        panel_height = 252
        self._to = QRectF(
            parent.width() - panel_width - 28,
            82,
            panel_width,
            panel_height,
        )
        self._closing = False
        self.setGeometry(self._from.toRect())
        self.show()
        self.raise_()
        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()
        if auto_close_ms > 0:
            self._auto_close_timer.start(auto_close_ms)

    def _auto_close(self) -> None:
        if self.isVisible() and not self._closing:
            self.collapse()

    def collapse(self) -> None:
        if not self.isVisible() or self._closing:
            return
        self._auto_close_timer.stop()
        self._closing = True
        self._anim.stop()
        self._anim.setStartValue(self._value)
        self._anim.setEndValue(0.0)
        self._anim.start()

    def _on_anim_finished(self) -> None:
        if self._closing:
            self._closing = False
            self.hide()
            self.closed.emit()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._value > 0.9:
            self.collapse()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        progress = self._value
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        radius = 15.0 + 13.0 * progress

        # Soft glass shadow.
        painter.setPen(Qt.PenStyle.NoPen)
        for offset, alpha in ((7, 10), (4, 18), (2, 24)):
            painter.setBrush(QColor(28, 78, 120, alpha))
            painter.drawRoundedRect(
                rect.adjusted(-1, offset, 1, offset + 2),
                radius + 2,
                radius + 2,
            )

        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(255, 255, 255, 238))
        gradient.setColorAt(0.55, QColor(246, 252, 255, 230))
        gradient.setColorAt(1.0, QColor(225, 245, 255, 224))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor(255, 255, 255, 245), 1.4))
        painter.drawRoundedRect(rect, radius, radius)

        painter.setPen(QPen(QColor(47, 128, 237, 42), 1.0))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), radius - 1, radius - 1)

        fade = max(0.0, min(1.0, (progress - 0.16) / 0.48))
        if fade < 0.995:
            painter.setOpacity(1.0 - fade)
            painter.setPen(QColor("#2F6F9D"))
            font = QFont("Microsoft YaHei UI", 11)
            font.setWeight(QFont.Weight.DemiBold)
            painter.setFont(font)
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "公告")
        painter.setOpacity(fade)
        pad = 26
        title_font = QFont("Microsoft YaHei UI", 15)
        title_font.setWeight(QFont.Weight.Bold)
        painter.setFont(title_font)
        painter.setPen(QColor("#1F4E6B"))
        painter.drawText(
            QRectF(rect.x() + pad, rect.y() + 18, rect.width() - pad * 2, 32),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "公告",
        )

        body_font = QFont("Microsoft YaHei UI", 11)
        painter.setFont(body_font)
        painter.setPen(QColor("#31566D"))
        body_rect = QRectF(
            rect.x() + pad,
            rect.y() + 62,
            rect.width() - pad * 2,
            rect.height() - 112,
        )
        painter.drawText(
            body_rect,
            Qt.AlignmentFlag.AlignLeft
            | Qt.AlignmentFlag.AlignTop
            | Qt.TextFlag.TextWordWrap,
            "目前已经有三套算法，分别对应\n"
            "单选题、多选题、判断题，\n"
            "误判大幅度减少。\n"
            "如若使用本地模型，由于限制，\n"
            "正确率大约在 60%~90% 左右。\n"
            "Bug 反馈：3301873699@qq.com",
        )

        painter.setPen(QColor(112, 143, 163, 210))
        hint_font = QFont("Microsoft YaHei UI", 9)
        painter.setFont(hint_font)
        painter.drawText(
            QRectF(rect.x() + pad, rect.bottom() - 40, rect.width() - pad * 2, 24),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "点击面板收起",
        )


class TopBar(QWidget):
    notice_clicked = Signal()

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setFixedHeight(58)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(28, 8, 14, 6)
        layout.setSpacing(8)

        crumb = QLabel("工作台")
        crumb.setObjectName("breadcrumb")
        sep = QLabel("/")
        sep.setStyleSheet("color:#A5BCCB; font-size:12px;")
        self.page_label = QLabel("USB 投屏")
        self.page_label.setObjectName("breadcrumbStrong")
        for widget in (crumb, sep, self.page_label):
            widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout.addWidget(widget)
        layout.addStretch(1)

        self.notice_btn = QPushButton("公告")
        self.notice_btn.setObjectName("noticePill")
        self.notice_btn.setFixedSize(74, 28)
        self.notice_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.notice_btn.clicked.connect(self.notice_clicked)
        layout.addWidget(self.notice_btn)
        layout.addSpacing(4)

        self.connection = QLabel("正在检测设备")
        self.connection.setStyleSheet(self._chip_style("none"))
        self.connection.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(self.connection)
        layout.addSpacing(6)

        self.min_btn = QPushButton("—")
        self.min_btn.setObjectName("windowButton")
        self.min_btn.setFixedSize(38, 34)
        self.min_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.min_btn.clicked.connect(parent.showMinimized)
        layout.addWidget(self.min_btn)

        self.close_btn = QPushButton("×")
        self.close_btn.setObjectName("closeButton")
        self.close_btn.setFixedSize(38, 34)
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.clicked.connect(parent.close)
        layout.addWidget(self.close_btn)

    @staticmethod
    def _chip_style(tone: str) -> str:
        palette = {
            "ok": ("rgba(29, 151, 116, 0.12)", "#1B8367", "rgba(29, 151, 116, 0.22)"),
            "warn": ("rgba(214, 148, 46, 0.14)", "#A56A16", "rgba(214, 148, 46, 0.26)"),
            "none": ("rgba(255, 255, 255, 0.44)", "#6F8EA2", "rgba(255, 255, 255, 0.66)"),
        }
        bg, fg, border = palette.get(tone, palette["none"])
        return (
            "QLabel { color:%s; background:%s; border:1px solid %s; border-radius:11px; "
            "padding:4px 11px; font-size:11px; }" % (fg, bg, border)
        )

    def set_connection(self, text: str, tone: str = "none") -> None:
        self.connection.setText(text)
        self.connection.setStyleSheet(self._chip_style(tone))

    def set_page(self, text: str) -> None:
        self.page_label.setText(text)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            handle = self.window().windowHandle()
            if handle is not None:
                handle.startSystemMove()
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            window = self.window()
            if window.isMaximized():
                window.showNormal()
            else:
                window.showMaximized()
        super().mouseDoubleClickEvent(event)


class GlassCard(QFrame):
    """Translucent surface with a specular edge and animated hover lift."""

    def __init__(
        self,
        title: str = "",
        subtitle: str = "",
        parent: QWidget | None = None,
        margins: tuple[int, int, int, int] = (22, 19, 22, 20),
    ):
        super().__init__(parent)
        self._hover = 0.0
        self._hover_anim = QPropertyAnimation(self, b"hoverProgress", self)
        self._hover_anim.setDuration(180)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        # Do not attach a QGraphicsEffect to a container with child widgets:
        # on Windows/Qt it can offset their hit-testing from their painting.

        self.vbox = QVBoxLayout(self)
        self.vbox.setContentsMargins(*margins)
        self.vbox.setSpacing(13)
        self.header_extra = QHBoxLayout()
        self.header_extra.setContentsMargins(0, 0, 0, 0)
        self.header_extra.setSpacing(8)
        if title:
            header = QHBoxLayout()
            header.setContentsMargins(0, 0, 0, 0)
            header.setSpacing(10)
            titles = QVBoxLayout()
            titles.setContentsMargins(0, 0, 0, 0)
            titles.setSpacing(2)
            title_label = QLabel(title)
            title_label.setObjectName("cardTitle")
            titles.addWidget(title_label)
            if subtitle:
                sub = QLabel(subtitle)
                sub.setObjectName("cardSubtitle")
                titles.addWidget(sub)
            header.addLayout(titles)
            header.addStretch(1)
            header.addLayout(self.header_extra)
            self.vbox.addLayout(header)

    def add_header_widget(self, widget: QWidget) -> None:
        self.header_extra.addWidget(widget)

    def get_hover_progress(self) -> float:
        return self._hover

    def set_hover_progress(self, value: float) -> None:
        self._hover = value
        self.update()

    hoverProgress = Property(float, get_hover_progress, set_hover_progress)

    def enterEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.8, 0.8, -0.8, -0.8)
        path = QPainterPath()
        path.addRoundedRect(rect, 20, 20)

        hover = self._hover
        glass = QLinearGradient(rect.topLeft(), rect.bottomRight())
        glass.setColorAt(0.0, QColor(255, 255, 255, int(246 + 6 * hover)))
        glass.setColorAt(0.50, QColor(248, 252, 255, int(222 + 12 * hover)))
        glass.setColorAt(1.0, QColor(228, 244, 255, int(200 + 14 * hover)))
        painter.fillPath(path, glass)

        tint = QRadialGradient(rect.right() - rect.width() * 0.15, rect.bottom() + 20, rect.width() * 0.55)
        tint.setColorAt(0.0, QColor(112, 193, 255, int(22 + 14 * hover)))
        tint.setColorAt(1.0, QColor(112, 193, 255, 0))
        painter.fillPath(path, tint)

        painter.setPen(QPen(QColor(255, 255, 255, int(218 + 20 * hover)), 1.1))
        painter.drawPath(path)

        accent = QLinearGradient(rect.left() + 20, 0, rect.right() - 20, 0)
        accent.setColorAt(0.0, QColor(47, 128, 237, 0))
        accent.setColorAt(0.30, QColor(47, 128, 237, int(35 + 100 * hover)))
        accent.setColorAt(0.70, QColor(34, 199, 232, int(35 + 100 * hover)))
        accent.setColorAt(1.0, QColor(34, 199, 232, 0))
        painter.setPen(QPen(accent, 1.4))
        painter.drawLine(QPointF(rect.left() + 20, rect.top() + 1), QPointF(rect.right() - 20, rect.top() + 1))


class HoverLiftCard(GlassCard):
    """GlassCard that physically floats upward on hover."""

    def __init__(
        self,
        title: str = "",
        subtitle: str = "",
        parent: QWidget | None = None,
        margins: tuple[int, int, int, int] = (22, 19, 22, 20),
        lift: int = 6,
    ):
        super().__init__(title, subtitle, parent, margins)
        self._lift = lift
        self._base = QPoint(self.x(), self.y())
        self._lift_anim = QPropertyAnimation(self, b"pos", self)
        self._lift_anim.setDuration(180)
        self._lift_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _animate_lift(self, target_y: int) -> None:
        self._lift_anim.stop()
        self._lift_anim.setStartValue(self.pos())
        self._lift_anim.setEndValue(QPoint(self.x(), target_y))
        self._lift_anim.start()

    def enterEvent(self, event) -> None:
        self._base = QPoint(self.x(), self.y())
        self._animate_lift(self._base.y() - self._lift)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._animate_lift(self._base.y())
        super().leaveEvent(event)


class CreditCard(HoverLiftCard):
    def __init__(self, eyebrow: str, title: str, value: str, detail: str):
        super().__init__(margins=(20, 17, 20, 17))
        self.setMinimumHeight(152)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        tip = QLabel(eyebrow)
        tip.setObjectName("eyebrow")
        self.vbox.addWidget(tip)
        name = QLabel(title)
        name.setStyleSheet("color:#12344D;font-size:17px;font-weight:700;")
        self.vbox.addWidget(name)
        val = QLabel(value)
        val.setStyleSheet("color:#1B6FB5;font-size:13px;font-weight:600;")
        self.vbox.addWidget(val)
        note = QLabel(detail)
        note.setObjectName("muted")
        note.setWordWrap(True)
        self.vbox.addWidget(note)
        self.vbox.addStretch(1)


class CreditsDialog(MorphDialog):
    def __init__(self, parent: QWidget | None):
        super().__init__(parent)
        self.setObjectName("creditsDialog")
        self.setStyleSheet(
            "QDialog#creditsDialog { background: transparent; }"
        )
        self.resize(660, 340)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 20)
        layout.setSpacing(12)
        title = QLabel("创作名单")
        title.setStyleSheet("color:#12344D;font-size:19px;font-weight:700;")
        layout.addWidget(title)
        subtitle = QLabel("感谢参与这个工具的人与模型。")
        subtitle.setObjectName("muted")
        layout.addWidget(subtitle)

        cards = QHBoxLayout()
        cards.setContentsMargins(0, 0, 0, 0)
        cards.setSpacing(14)
        cards.addWidget(
            CreditCard(
                "CONTRIBUTOR · 01",
                "QQ",
                "3301873699",
                "反馈、测试与需求讨论",
            ),
            1,
        )
        cards.addWidget(
            CreditCard(
                "MODEL · 02",
                "DeepSeek-V4.1-Flash",
                "AI 推理模型",
                "识题、解析与代码协作",
            ),
            1,
        )
        layout.addLayout(cards, 1)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.addStretch(1)
        close = QPushButton("关闭")
        close.setObjectName("primaryButton")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        layout.addLayout(buttons)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        parent = self.parentWidget()
        if parent is not None:
            center = parent.window().geometry().center()
            self.move(
                center.x() - self.width() // 2,
                center.y() - self.height() // 2,
            )

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(28, 78, 120, 28))
        painter.drawRoundedRect(rect.adjusted(1, 5, -1, 3), 22, 22)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(255, 255, 255, 246))
        gradient.setColorAt(0.6, QColor(245, 252, 255, 242))
        gradient.setColorAt(1.0, QColor(225, 245, 255, 240))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor(255, 255, 255, 248), 1.4))
        painter.drawRoundedRect(rect, 22, 22)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor(47, 128, 237, 44), 1.0))
        painter.drawRoundedRect(rect.adjusted(1.5, 1.5, -1.5, -1.5), 20, 20)


class GlowButton(QPushButton):
    def __init__(self, text: str, parent: QWidget | None = None, color: QColor | None = None):
        super().__init__(text, parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class GradientLabel(QWidget):
    def __init__(self, text: str, point_size: int = 27, parent: QWidget | None = None):
        super().__init__(parent)
        self._text = text
        self._font = QFont("Microsoft YaHei UI", point_size)
        self._font.setWeight(QFont.Weight.Bold)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        metrics = QFontMetrics(self._font)
        self.setMinimumHeight(metrics.height() + 8)

    def sizeHint(self) -> QSize:
        metrics = QFontMetrics(self._font)
        return QSize(metrics.horizontalAdvance(self._text) + 4, metrics.height() + 8)

    def setText(self, text: str) -> None:
        self._text = text
        self.updateGeometry()
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setFont(self._font)
        gradient = QLinearGradient(0, 0, self.width(), 0)
        gradient.setColorAt(0.0, QColor("#1B5E9B"))
        gradient.setColorAt(0.55, QColor("#247FC4"))
        gradient.setColorAt(1.0, QColor("#1EB9D4"))
        painter.setPen(QPen(gradient, 1))
        painter.drawText(self.rect(), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self._text)


class ActionTile(QAbstractButton):
    def __init__(self, text: str, icon_name: str, parent: QWidget | None = None):
        super().__init__(parent)
        self._text = text
        self._hover = 0.0
        self._pressed = False
        self._icon_normal = svg_icon(icon_name, "#3A6B8A", 23).pixmap(23, 23)
        self._icon_hover = svg_icon(icon_name, "#2F80ED", 23).pixmap(23, 23)
        self._anim = QPropertyAnimation(self, b"hoverProgress", self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(76)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setToolTip(text)

    def get_hover_progress(self) -> float:
        return self._hover

    def set_hover_progress(self, value: float) -> None:
        self._hover = value
        self.update()

    hoverProgress = Property(float, get_hover_progress, set_hover_progress)

    def enterEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(1.0)
        self._anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(0.0)
        self._anim.start()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        self._pressed = True
        self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._pressed = False
        self.update()
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -2)
        hover = self._hover
        path = QPainterPath()
        path.addRoundedRect(rect, 14, 14)

        fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
        fill.setColorAt(0.0, QColor(255, 255, 255, int(62 + 104 * hover)))
        fill.setColorAt(1.0, QColor(235, 248, 255, int(34 + 72 * hover)))
        painter.fillPath(path, fill)
        painter.setPen(QPen(QColor(84, 149, 188, int(48 + 68 * hover)), 1))
        painter.drawPath(path)

        if hover > 0.02:
            glow = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.top())
            glow.setColorAt(0.0, QColor(47, 128, 237, 0))
            glow.setColorAt(0.5, QColor(47, 128, 237, int(110 * hover)))
            glow.setColorAt(1.0, QColor(34, 199, 232, 0))
            painter.setPen(QPen(glow, 1.2))
            painter.drawLine(QPointF(rect.left() + 14, rect.top() + 1), QPointF(rect.right() - 14, rect.top() + 1))

        offset = 1 if self._pressed else 0
        icon = self._icon_hover if hover > 0.5 else self._icon_normal
        icon_rect = QRectF((self.width() - 23) / 2, 12 + offset, 23, 23)
        painter.drawPixmap(icon_rect.toRect(), icon)
        painter.setPen(QColor("#2D5A75") if hover < 0.5 else QColor("#1B6FB5"))
        font = QFont("Microsoft YaHei UI", 10)
        font.setWeight(QFont.Weight.Medium)
        painter.setFont(font)
        painter.drawText(
            QRectF(4, 42 + offset, self.width() - 8, 24),
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
            self._text,
        )


class SegmentedControl(QWidget):
    changed = Signal(int)

    def __init__(self, labels: Iterable[str], index: int = 0, parent: QWidget | None = None):
        super().__init__(parent)
        self._labels = list(labels)
        self._index = max(0, min(index, len(self._labels) - 1))
        self._indicator = float(self._index)
        self._hover = -1
        self._anim = QPropertyAnimation(self, b"indicator", self)
        self._anim.setDuration(230)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.setMinimumHeight(38)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    def get_indicator(self) -> float:
        return self._indicator

    def set_indicator(self, value: float) -> None:
        self._indicator = value
        self.update()

    indicator = Property(float, get_indicator, set_indicator)

    def currentIndex(self) -> int:
        return self._index

    def setCurrent(self, index: int, emit: bool = False) -> None:
        if not self._labels:
            return
        index = max(0, min(index, len(self._labels) - 1))
        changed = index != self._index
        self._index = index
        self._anim.stop()
        self._anim.setStartValue(self._indicator)
        self._anim.setEndValue(float(index))
        self._anim.start()
        if changed and emit:
            self.changed.emit(index)

    def _index_at(self, x: float) -> int:
        if not self._labels:
            return 0
        width = max(1.0, (self.width() - 8) / len(self._labels))
        return max(0, min(len(self._labels) - 1, int((x - 4) / width)))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            index = self._index_at(event.position().x())
            self.setCurrent(index, emit=True)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        index = self._index_at(event.position().x())
        if index != self._hover:
            self._hover = index
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = -1
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, _event) -> None:
        if not self._labels:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        track = QPainterPath()
        track.addRoundedRect(rect, 12, 12)
        painter.fillPath(track, QColor(255, 255, 255, 78))
        painter.setPen(QPen(QColor(255, 255, 255, 170), 1))
        painter.drawPath(track)

        segment = (rect.width() - 8) / len(self._labels)
        if self._hover >= 0:
            hover_rect = QRectF(4 + self._hover * segment + 2, 3, segment - 4, rect.height() - 6)
            hover_path = QPainterPath()
            hover_path.addRoundedRect(hover_rect, 9, 9)
            painter.fillPath(hover_path, QColor(255, 255, 255, 52))

        x = 4 + self._indicator * segment
        pill = QRectF(x + 2, 3, segment - 4, rect.height() - 6)
        glow = QRectF(pill).adjusted(-2, -2, 2, 2)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(47, 128, 237, 30))
        painter.drawRoundedRect(glow, 11, 11)
        gradient = QLinearGradient(pill.topLeft(), pill.bottomRight())
        gradient.setColorAt(0.0, QColor("#2F80ED"))
        gradient.setColorAt(1.0, QColor("#22C7E8"))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor(255, 255, 255, 180), 1))
        painter.drawRoundedRect(pill, 9, 9)

        font = QFont("Microsoft YaHei UI", 9)
        font.setWeight(QFont.Weight.Medium)
        painter.setFont(font)
        for i, label in enumerate(self._labels):
            seg = QRectF(4 + i * segment, 0, segment, rect.height())
            painter.setPen(QColor("#FFFFFF") if i == self._index else QColor("#4F7188"))
            painter.drawText(seg, Qt.AlignmentFlag.AlignCenter, label)


class Switch(QAbstractButton):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(46, 26)
        self._position = 0.0
        self._anim = QPropertyAnimation(self, b"position", self)
        self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._animate)

    def get_position(self) -> float:
        return self._position

    def set_position(self, value: float) -> None:
        self._position = value
        self.update()

    position = Property(float, get_position, set_position)

    def _animate(self, checked: bool) -> None:
        self._anim.stop()
        self._anim.setStartValue(self._position)
        self._anim.setEndValue(1.0 if checked else 0.0)
        self._anim.start()

    def setChecked(self, checked: bool) -> None:  # type: ignore[override]
        super().setChecked(checked)
        self._position = 1.0 if checked else 0.0
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(0.5, 3, 45, 20)
        if self.isChecked():
            gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
            gradient.setColorAt(0.0, QColor("#2F80ED"))
            gradient.setColorAt(1.0, QColor("#22C7E8"))
            painter.setBrush(gradient)
            painter.setPen(QPen(QColor(255, 255, 255, 120), 1))
        else:
            painter.setBrush(QColor(114, 157, 184, 55))
            painter.setPen(QPen(QColor(255, 255, 255, 130), 1))
        painter.drawRoundedRect(rect, 10, 10)
        knob_x = 3 + self._position * 22
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(20, 70, 110, 28))
        painter.drawEllipse(QPointF(knob_x + 11, 15.5), 9.5, 9.5)
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(QPointF(knob_x + 10, 14), 8.5, 8.5)


class SwitchRow(QWidget):
    toggled = Signal(bool)

    def __init__(self, text: str, checked: bool = False, tooltip: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self._hover = False
        self.setFixedHeight(28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(7, 0, 7, 0)
        layout.setSpacing(8)
        label = QLabel(text)
        label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        label.setStyleSheet("color:#315A74; font-size:12px;")
        layout.addWidget(label)
        layout.addStretch(1)
        self.switch = Switch(self)
        self.switch.setChecked(checked)
        self.switch.toggled.connect(self.toggled)
        layout.addWidget(self.switch)
        if tooltip:
            self.setToolTip(tooltip)

    def isChecked(self) -> bool:
        return self.switch.isChecked()

    def setChecked(self, checked: bool) -> None:
        self.switch.setChecked(checked)

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.switch.toggle()
        super().mousePressEvent(event)

    def paintEvent(self, _event) -> None:
        if not self._hover:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 55))
        painter.drawRoundedRect(QRectF(0, 1, self.width(), self.height() - 2), 8, 8)


class SkeletonPanel(QWidget):
    def __init__(self, variant: str = "device", parent: QWidget | None = None):
        super().__init__(parent)
        self.variant = variant
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(36)
        self._timer.timeout.connect(self._tick)
        self.setMinimumHeight(120)

    def _tick(self) -> None:
        self._phase = (self._phase + 0.022) % 1.0
        self.update()

    def showEvent(self, event) -> None:
        self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def _block(self, painter: QPainter, rect: QRectF, radius: float = 8) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(186, 213, 231, 155))
        painter.drawRoundedRect(rect, radius, radius)
        width = max(40.0, rect.width())
        sweep = QLinearGradient(rect.left() - width + self._phase * width * 2.2, 0,
                                rect.left() + self._phase * width * 2.2, 0)
        sweep.setColorAt(0.0, QColor(255, 255, 255, 0))
        sweep.setColorAt(0.45, QColor(255, 255, 255, 190))
        sweep.setColorAt(0.55, QColor(255, 255, 255, 225))
        sweep.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.setBrush(sweep)
        painter.drawRoundedRect(rect, radius, radius)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        width = self.width()
        if self.variant == "log":
            heights = [10, 10, 10, 10, 10]
            widths = [0.92, 0.74, 0.86, 0.62, 0.78]
            y = 8
            for height, ratio in zip(heights, widths):
                self._block(painter, QRectF(0, y, (width - 24) * ratio, height), 5)
                y += 24
        else:
            painter.setBrush(QColor(186, 213, 231, 155))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(32, 30), 22, 22)
            self._block(painter, QRectF(66, 14, max(100, width * 0.44), 13), 6)
            self._block(painter, QRectF(66, 34, max(70, width * 0.30), 9), 4)
            self._block(painter, QRectF(0, 70, width * 0.72, 9), 4)
            self._block(painter, QRectF(0, 90, width * 0.52, 9), 4)
            self._block(painter, QRectF(0, 112, 108, 26), 13)


class EmptyState(QWidget):
    action = Signal()

    def __init__(
        self,
        title: str,
        body: str,
        icon_name: str = "phone",
        button_text: str = "",
        parent: QWidget | None = None,
        compact: bool = False,
    ):
        super().__init__(parent)
        self._compact = compact
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 4, 8, 4)
        layout.setSpacing(4 if compact else 6)
        layout.addStretch(1)

        icon_size = 50 if compact else 66
        self.icon = QLabel()
        self.icon.setFixedSize(icon_size, icon_size)
        self.icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.icon.setStyleSheet(
            "background: rgba(255,255,255,0.46); border:1px solid rgba(255,255,255,0.72); "
            "border-radius:%dpx;" % (icon_size // 2)
        )
        layout.addWidget(self.icon, 0, Qt.AlignmentFlag.AlignHCenter)
        self.title = QLabel(title)
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title.setStyleSheet("color:#244D68; font-size:%dpx; font-weight:bold;" % (12 if compact else 14))
        layout.addWidget(self.title)
        self.body = QLabel(body)
        self.body.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.body.setWordWrap(True)
        self.body.setMaximumWidth(300 if compact else 330)
        self.body.setMinimumHeight(40 if compact else 46)
        self.body.setStyleSheet("color:#627F94; font-size:%dpx;" % (11 if compact else 12))
        layout.addWidget(self.body, 0, Qt.AlignmentFlag.AlignHCenter)
        self.button = QPushButton(button_text)
        self.button.setObjectName("compactButton" if compact else "secondaryButton")
        self.button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.button.setFixedHeight(26 if compact else 32)
        self.button.setVisible(bool(button_text))
        self.button.clicked.connect(self.action)
        layout.addWidget(self.button, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addStretch(1)
        self.set_icon(icon_name, "#3A86B5")

    def set_icon(self, name: str, color: str = "#3A86B5") -> None:
        size = 22 if self._compact else 27
        self.icon.setPixmap(svg_icon(name, color, size).pixmap(size, size))

    def set_content(self, title: str, body: str, icon_name: str = "phone", button_text: str = "") -> None:
        self.title.setText(title)
        self.body.setText(body)
        self.set_icon(icon_name, "#3A86B5")
        self.button.setText(button_text)
        self.button.setVisible(bool(button_text))


class PhoneOrb(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFixedSize(82, 82)
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(50)
        self._timer.timeout.connect(self._tick)

    def _tick(self) -> None:
        self._phase = (self._phase + 0.05) % (math.pi * 2)
        self.update()

    def showEvent(self, event) -> None:
        self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        center = QPointF(41, 41)
        pulse = 0.5 + 0.5 * math.sin(self._phase)
        for radius, alpha in ((38, 18), (31, 32), (25, 48)):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(47, 128, 237, int(alpha * (0.7 + 0.3 * pulse))))
            painter.drawEllipse(center, radius, radius)
        gradient = QRadialGradient(center, 40)
        gradient.setColorAt(0.0, QColor("#34A4FF"))
        gradient.setColorAt(0.7, QColor("#2F80ED"))
        gradient.setColorAt(1.0, QColor("#1B6FB5"))
        painter.setBrush(gradient)
        painter.setPen(QPen(QColor(255, 255, 255, 190), 1.2))
        painter.drawEllipse(center, 23, 23)
        icon = svg_icon("phone", "#FFFFFF", 25).pixmap(25, 25)
        painter.drawPixmap(int(center.x() - 12.5), int(center.y() - 12.5), icon)


class DevicePanel(QFrame):
    rescan = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("devicePanel")
        self.setStyleSheet(
            "QFrame#devicePanel { background: rgba(255,255,255,0.36); "
            "border:1px solid rgba(255,255,255,0.70); border-radius:18px; }"
        )
        self.setMinimumWidth(330)
        self.setMinimumHeight(188)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("QStackedWidget { background: transparent; }")
        layout.addWidget(self.stack)

        self.skeleton = SkeletonPanel("device")
        self.stack.addWidget(self.skeleton)

        self.empty = EmptyState(
            "未检测到设备",
            "用数据线连接手机，并在手机上允许 USB 调试。",
            icon_name="phone",
            button_text="重新扫描",
            compact=True,
        )
        self.empty.action.connect(self.rescan)
        self.stack.addWidget(self.empty)

        self.connected = QWidget()
        c_layout = QHBoxLayout(self.connected)
        c_layout.setContentsMargins(4, 0, 4, 0)
        c_layout.setSpacing(14)
        self.orb = PhoneOrb()
        c_layout.addWidget(self.orb, 0, Qt.AlignmentFlag.AlignVCenter)
        info = QVBoxLayout()
        info.setContentsMargins(0, 0, 0, 0)
        info.setSpacing(4)
        self.model = QLabel("—")
        self.model.setStyleSheet("color:#12344D; font-size:18px; font-weight:bold;")
        self.serial = QLabel("—")
        self.serial.setObjectName("mono")
        info.addWidget(self.model)
        info.addWidget(self.serial)
        tags = QHBoxLayout()
        tags.setContentsMargins(0, 6, 0, 0)
        tags.setSpacing(6)
        self.tag_usb = QLabel("USB 调试")
        self.tag_android = QLabel("Android")
        for tag in (self.tag_usb, self.tag_android):
            tag.setObjectName("tag")
            tags.addWidget(tag)
        tags.addStretch(1)
        info.addLayout(tags)
        c_layout.addLayout(info, 1)
        self.stack.addWidget(self.connected)

        self.show_skeleton()

    def show_skeleton(self) -> None:
        self.stack.setCurrentWidget(self.skeleton)

    def show_empty(self, title: str, body: str, warning: bool = False) -> None:
        self.empty.set_content(
            title,
            body,
            icon_name="info" if warning else "phone",
            button_text="重新扫描",
        )
        if warning:
            self.empty.set_icon("info", "#C68A2E")
        self.stack.setCurrentWidget(self.empty)

    def show_device(self, device: Device, info: DeviceInfo | None = None) -> None:
        self.model.setText(device.display_name)
        self.serial.setText(device.serial)
        self.tag_usb.setText("USB 调试 · 已授权" if device.online else device.state_text)
        self.tag_android.setText(f"Android {info.android}" if info and info.android else "Android")
        self.stack.setCurrentWidget(self.connected)


class LogCard(GlassCard):
    def __init__(self, parent: QWidget | None = None):
        super().__init__("实时日志", "scrcpy 实时输出", parent)
        self.setMinimumHeight(250)
        self.live = QLabel("● LIVE")
        self.live.setStyleSheet("color:#8AA6B8; font-size:10px; font-weight:bold; letter-spacing:1px;")
        self.add_header_widget(self.live)
        clear = QPushButton()
        clear.setObjectName("iconButton")
        clear.setFixedSize(28, 28)
        clear.setIcon(svg_icon("trash", "#6B8CA3", 15))
        clear.setIconSize(QSize(15, 15))
        clear.setToolTip("清空日志")
        clear.setCursor(Qt.CursorShape.PointingHandCursor)
        clear.clicked.connect(self.clear)
        self.add_header_widget(clear)

        self.stack = QStackedWidget()
        self.empty = EmptyState(
            "暂无日志",
            "开始投屏后，实时输出会显示在这里。",
            icon_name="log",
            compact=True,
        )
        self.skeleton = SkeletonPanel("log")
        self.text = QTextEdit()
        self.text.setObjectName("logView")
        self.text.setReadOnly(True)
        self.text.setAcceptRichText(True)
        self.text.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.text.document().setMaximumBlockCount(6000)
        self.stack.addWidget(self.empty)
        self.stack.addWidget(self.skeleton)
        self.stack.addWidget(self.text)
        self.vbox.addWidget(self.stack, 1)
        self.show_empty()

    def show_empty(self) -> None:
        self.live.setText("○ IDLE")
        self.live.setStyleSheet("color:#9AAFBC; font-size:10px; font-weight:bold; letter-spacing:1px;")
        self.stack.setCurrentWidget(self.empty)

    def show_skeleton(self) -> None:
        self.live.setText("● CONNECTING")
        self.live.setStyleSheet("color:#2F80ED; font-size:10px; font-weight:bold; letter-spacing:1px;")
        self.stack.setCurrentWidget(self.skeleton)

    def append_html(self, html: str) -> None:
        self.live.setText("● LIVE")
        self.live.setStyleSheet("color:#1B9A7A; font-size:10px; font-weight:bold; letter-spacing:1px;")
        self.stack.setCurrentWidget(self.text)
        self.text.append(html)
        bar = self.text.verticalScrollBar()
        bar.setValue(bar.maximum())

    def clear(self) -> None:
        self.text.clear()
        self.show_empty()


class NavButton(QPushButton):
    """Frosted sidebar item with cursor spotlight and a subtle 3D tilt."""

    def __init__(
        self,
        text: str,
        icon_name: str,
        checkable: bool = False,
        parent: QWidget | None = None,
    ):
        super().__init__(text, parent)
        self.setObjectName("navItem")
        self.setCheckable(checkable)
        self.setFixedHeight(42)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(QSize(18, 18))
        self.setMouseTracking(True)
        self._icon_name = icon_name
        self._hover = 0.0
        self._mx = 0.0
        self._my = 0.0
        self._hover_anim = QPropertyAnimation(self, b"navHover", self)
        self._hover_anim.setDuration(200)
        self._hover_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._refresh_icon()
        if checkable:
            self.toggled.connect(self._refresh_icon)

    def _refresh_icon(self, *_args) -> None:
        color = "#1B6FB5" if self.isChecked() else "#446A82"
        self.setIcon(svg_icon(self._icon_name, color, 18))

    def get_nav_hover(self) -> float:
        return self._hover

    def set_nav_hover(self, value: float) -> None:
        self._hover = max(0.0, min(1.0, float(value)))
        self.update()

    navHover = Property(float, get_nav_hover, set_nav_hover)

    def enterEvent(self, event) -> None:
        self._mx = event.position().x()
        self._my = event.position().y()
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(1.0)
        self._hover_anim.start()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover_anim.stop()
        self._hover_anim.setStartValue(self._hover)
        self._hover_anim.setEndValue(0.0)
        self._hover_anim.start()
        super().leaveEvent(event)

    def mouseMoveEvent(self, event) -> None:
        self._mx = event.position().x()
        self._my = event.position().y()
        self.update()
        super().mouseMoveEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        hover = self._hover
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        radius = 12.0

        # Cursor-relative tilt, clamped to a gentle 3.2 degrees.
        nx = 0.0
        ny = 0.0
        if self.width() > 1:
            nx = max(-1.0, min(1.0, (self._mx - self.width() / 2) / (self.width() / 2)))
        if self.height() > 1:
            ny = max(-1.0, min(1.0, (self._my - self.height() / 2) / (self.height() / 2)))
        angle = max(-3.2, min(3.2, (nx * 2.4 - ny * 1.0) * hover))

        painter.save()
        center = rect.center()
        transform = QTransform()
        transform.translate(center.x(), center.y())
        transform.rotate(angle)
        transform.translate(-center.x(), -center.y())
        painter.setTransform(transform, True)

        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)

        # Frosted card surface was rolled back. Keep the original transparent
        # / selected-tint states; only the cursor effects remain.
        if self.isChecked():
            glass = QLinearGradient(rect.topLeft(), rect.bottomRight())
            glass.setColorAt(0.0, QColor(47, 128, 237, int(46 + 18 * hover)))
            glass.setColorAt(1.0, QColor(34, 199, 232, int(31 + 18 * hover)))
            painter.fillPath(path, glass)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 158), 1.0))
            painter.drawPath(path)

        # Cursor spotlight follows the pointer over the transparent item.
        if hover > 0.01:
            spot = QRadialGradient(QPointF(self._mx, self._my), max(70.0, rect.width() * 0.75))
            spot.setColorAt(0.0, QColor(116, 208, 255, int(64 * hover)))
            spot.setColorAt(0.45, QColor(120, 200, 255, int(26 * hover)))
            spot.setColorAt(1.0, QColor(120, 200, 255, 0))
            painter.save()
            painter.setClipPath(path)
            painter.fillRect(self.rect(), spot)
            painter.restore()

            border = QRadialGradient(QPointF(self._mx, self._my), max(80.0, rect.width()))
            border.setColorAt(0.0, QColor(255, 255, 255, 245))
            border.setColorAt(0.35, QColor(255, 255, 255, 150))
            border.setColorAt(1.0, QColor(255, 255, 255, 20))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QBrush(border), 1.5))
            painter.drawPath(path)

        if self.isChecked():
            accent = QLinearGradient(rect.left() + 8, 0, rect.left() + 8, rect.bottom())
            accent.setColorAt(0.0, QColor(47, 128, 237, 220))
            accent.setColorAt(1.0, QColor(34, 199, 232, 160))
            painter.setPen(QPen(QBrush(accent), 2.4))
            painter.drawLine(
                QPointF(rect.left() + 5, rect.top() + 9),
                QPointF(rect.left() + 5, rect.bottom() - 9),
            )

        # Icon + label are painted inside the same transform; the button's
        # hit rectangle stays full-size (no child widgets / graphics effects).
        icon = self.icon()
        if not icon.isNull():
            icon_size = self.iconSize()
            icon.paint(
                painter,
                QRect(
                    15,
                    int((self.height() - icon_size.height()) / 2),
                    icon_size.width(),
                    icon_size.height(),
                ),
            )
        font = QFont("Microsoft YaHei UI", 10)
        if self.isChecked():
            font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        if not self.isEnabled():
            color = QColor(150, 174, 190, 190)
        elif self.isChecked():
            color = QColor("#1A659F")
        elif hover > 0.05:
            color = QColor("#1F5F8A")
        else:
            color = QColor("#3F627A")
        painter.setPen(color)
        text_rect = QRectF(
            42,
            0,
            self.width() - 54,
            self.height(),
        )
        painter.drawText(
            text_rect,
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            self.text(),
        )
        painter.restore()


class VirtualKeyBar(QWidget):
    """Floating glass navigation strip that follows the scrcpy window."""

    key_pressed = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(184, 58)
        self._pid = 0
        self._hwnd = 0

        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)
        frame = QFrame()
        frame.setObjectName("vkeyFrame")
        frame.setStyleSheet(
            "QFrame#vkeyFrame { background: rgba(255,255,255,0.90); "
            "border:1px solid rgba(255,255,255,0.96); border-radius:22px; }"
            "QPushButton { background: transparent; border: none; border-radius: 13px; }"
            "QPushButton:hover { background: rgba(47,128,237,0.12); }"
            "QPushButton:pressed { background: rgba(47,128,237,0.22); }"
        )
        # Keep this overlay free of QGraphicsEffect so its buttons stay clickable.
        outer.addWidget(frame)

        row = QHBoxLayout(frame)
        row.setContentsMargins(10, 4, 10, 4)
        row.setSpacing(3)
        for key, name, tip in (
            ("back", "back", "返回"),
            ("home", "circle", "主页"),
            ("tasks", "tasks", "多任务"),
        ):
            button = QPushButton()
            button.setFixedSize(40, 34)
            button.setIcon(svg_icon(name, "#235B7D", 19))
            button.setIconSize(QSize(19, 19))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setToolTip(tip)
            button.clicked.connect(lambda _=False, k=key: self.key_pressed.emit(k))
            row.addWidget(button)

        self._timer = QTimer(self)
        self._timer.setInterval(280)
        self._timer.timeout.connect(self._follow)
        self.hide()

    def attach(self, pid: int) -> None:
        self._pid = pid
        self._hwnd = 0
        self._timer.start()

    def detach(self) -> None:
        self._timer.stop()
        self._pid = 0
        self._hwnd = 0
        self.hide()

    def _follow(self) -> None:
        if not self._pid:
            self.hide()
            return
        if not self._hwnd or not window_alive(self._hwnd):
            self._hwnd = find_window_for_pid(self._pid)
        if not self._hwnd or window_minimized(self._hwnd):
            self.hide()
            return
        rect = window_rect(self._hwnd)
        if not rect:
            self.hide()
            return
        x, y, width, height = rect
        screen = QGuiApplication.screenAt(QPoint(int(x + width / 2), int(y + height / 2)))
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        dpr = screen.devicePixelRatio() if screen else 1.0
        logical_x = int(x / dpr + (width / dpr - self.width()) / 2)
        logical_y = int(y / dpr + height / dpr - self.height() - 8)
        self.move(logical_x, logical_y)
        if not self.isVisible():
            self.show()
        self.raise_()
