"""ShuiMo startup wordmark with a blurred, transparent backdrop.

Animation:
- first "S" rises into place, 620 ms, OutCubic
- then "huiMo" rises from the bottom, 760 ms, OutCubic, after a 480 ms pause
- both fade in over 160 ms; no overshoot
"""

from __future__ import annotations

import sys

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QParallelAnimationGroup,
    QPropertyAnimation,
    QSequentialAnimationGroup,
    QTimer,
    QVariantAnimation,
    Qt,
)
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsDropShadowEffect,
    QLabel,
    QWidget,
)


DEFAULT_WIDTH = 1280
DEFAULT_HEIGHT = 720
ACCENT = "#FC1C61"
TEXT_S = "S"
TEXT_REST = "huiMoNT"

# Slower than the first pass; the window then holds the finished wordmark.
S_MOVE_MS = 900
REST_DELAY_MS = 900
REST_MOVE_MS = 1100
FADE_MS = 220
TOTAL_MS = REST_DELAY_MS + REST_MOVE_MS
HOLD_MS = 1000


def _display_font() -> QFont:
    installed = set(QFontDatabase.families())
    for family in (
        "Bebas Neue",
        "DIN Condensed",
        "Bahnschrift Condensed",
        "Bahnschrift",
        "Arial Narrow",
        "Microsoft YaHei UI",
    ):
        if family in installed:
            break
    else:
        family = "Arial"

    font = QFont(family)
    font.setPixelSize(96)
    font.setWeight(QFont.Weight.Black)
    font.setStretch(80)
    font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 8)
    return font


def _set_alpha(label: QLabel, effect: QGraphicsDropShadowEffect, alpha: float) -> None:
    value = max(0, min(255, int(255 * alpha)))
    label.setStyleSheet(f"color: rgba(252, 28, 97, {value});")
    effect.setColor(QColor(252, 28, 97, value))


class ShuiMoNT(QWidget):
    def __init__(self, frameless: bool = False, fullscreen: bool = False) -> None:
        super().__init__()
        self.setWindowTitle("ShuiMoNT")
        screen = QApplication.primaryScreen()
        self._fullscreen = bool(fullscreen and screen is not None)
        if self._fullscreen:
            geometry = screen.geometry()
            self._width = geometry.width()
            self._height = geometry.height()
            self.setGeometry(geometry)
        else:
            self._width = DEFAULT_WIDTH
            self._height = DEFAULT_HEIGHT
        self.setFixedSize(self._width, self._height)
        if frameless:
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.SplashScreen
                | Qt.WindowType.WindowStaysOnTopHint
            )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        # A captured, gaussian-blurred desktop is used as the translucent
        # backdrop. It gives a real blurred-glass look without depending on
        # undocumented DWM acrylic APIs.
        # Pre-blur the captured desktop and paint it in paintEvent. A QLabel
        # child introduced high-DPI clipping/transparent margins, so the
        # backdrop is painted directly across the full window rectangle.
        self._backdrop: QPixmap | None = None
        if screen is not None:
            shot = screen.grabWindow(0)
            if not shot.isNull():
                small = shot.scaled(
                    max(32, self._width // 10),
                    max(32, self._height // 10),
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self._backdrop = small.scaled(
                    self._width,
                    self._height,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )

        font = _display_font()
        self.s_label = QLabel(TEXT_S, self)
        self.s_label.setFont(font)
        self.s_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.s_label.adjustSize()
        self.rest_label = QLabel(TEXT_REST, self)
        self.rest_label.setFont(font)
        self.rest_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.rest_label.adjustSize()

        self.s_glow = QGraphicsDropShadowEffect(self.s_label)
        self.s_glow.setBlurRadius(36)
        self.s_glow.setOffset(0, 0)
        self.s_label.setGraphicsEffect(self.s_glow)
        self.rest_glow = QGraphicsDropShadowEffect(self.rest_label)
        self.rest_glow.setBlurRadius(36)
        self.rest_glow.setOffset(0, 0)
        self.rest_label.setGraphicsEffect(self.rest_glow)

        total_width = self.s_label.width() + self.rest_label.width()
        x = (self._width - total_width) // 2
        y = (self._height - self.s_label.height()) // 2
        self.s_target = QPoint(x, y)
        self.rest_target = QPoint(x + self.s_label.width(), y)

        # Prepare before show(): S above its target, rest below the screen.
        self.s_label.move(x, y - 180)
        self.rest_label.move(self.rest_target.x(), self._height + 40)
        _set_alpha(self.s_label, self.s_glow, 0.0)
        _set_alpha(self.rest_label, self.rest_glow, 0.0)

        self._started = False
        self._group: QParallelAnimationGroup | None = None

    def showEvent(self, event) -> None:
        super().showEvent(event)
        screen = QApplication.primaryScreen()
        if self._fullscreen and screen is not None:
            self.setGeometry(screen.geometry())
        elif screen is not None:
            available = screen.availableGeometry()
            self.move(available.center() - self.rect().center())
        if not self._started:
            self._started = True
            QTimer.singleShot(0, self.start_animation)

    def start_animation(self) -> None:
        s_move = QPropertyAnimation(self.s_label, b"pos", self)
        s_move.setDuration(S_MOVE_MS)
        s_move.setStartValue(QPoint(self.s_target.x(), self.s_target.y() - 180))
        s_move.setEndValue(self.s_target)
        s_move.setEasingCurve(QEasingCurve.Type.OutCubic)

        rest_move = QPropertyAnimation(self.rest_label, b"pos", self)
        rest_move.setDuration(REST_MOVE_MS)
        rest_move.setStartValue(QPoint(self.rest_target.x(), self._height + 40))
        rest_move.setEndValue(self.rest_target)
        rest_move.setEasingCurve(QEasingCurve.Type.OutCubic)
        rest_sequence = QSequentialAnimationGroup(self)
        rest_sequence.addPause(REST_DELAY_MS)
        rest_sequence.addAnimation(rest_move)

        s_fade = QVariantAnimation(self)
        s_fade.setDuration(FADE_MS)
        s_fade.setStartValue(0.0)
        s_fade.setEndValue(1.0)
        s_fade.setEasingCurve(QEasingCurve.Type.OutQuad)
        s_fade.valueChanged.connect(
            lambda value: _set_alpha(self.s_label, self.s_glow, float(value))
        )

        rest_fade = QVariantAnimation(self)
        rest_fade.setDuration(FADE_MS)
        rest_fade.setStartValue(0.0)
        rest_fade.setEndValue(1.0)
        rest_fade.setEasingCurve(QEasingCurve.Type.OutQuad)
        rest_fade.valueChanged.connect(
            lambda value: _set_alpha(self.rest_label, self.rest_glow, float(value))
        )
        rest_fade_sequence = QSequentialAnimationGroup(self)
        rest_fade_sequence.addPause(REST_DELAY_MS)
        rest_fade_sequence.addAnimation(rest_fade)

        self._group = QParallelAnimationGroup(self)
        self._group.addAnimation(s_move)
        self._group.addAnimation(rest_sequence)
        self._group.addAnimation(s_fade)
        self._group.addAnimation(rest_fade_sequence)
        self._group.start()


    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        if self._backdrop is not None:
            painter.setOpacity(0.80)
            painter.drawPixmap(self.rect(), self._backdrop)
        else:
            painter.fillRect(self.rect(), QColor(5, 6, 15, 210))


def main() -> int:
    app = QApplication(sys.argv)
    window = ShuiMoNT()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
