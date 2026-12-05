"""The dark-to-home reveal between the wordmark and the main window.

Sequence:
- dark screen + centered circular logo
- logo breathes once, 600 ms
- circular transparent hole grows from the logo to the full screen,
  700 ms, slow then fast
- the main window is already underneath; the dashboard cards float up
  with a 60 ms stagger (driven by MainWindow)
"""

from __future__ import annotations

import math

from PySide6.QtCore import (
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRect,
    QRectF,
    QVariantAnimation,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication, QWidget

from .backend import resource_path


BREATHE_MS = 600
IRIS_MS = 700
FADE_IN_MS = 240
LOGO_SIZE = 168


class StartupReveal(QWidget):
    finished = Signal()

    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        screen = QApplication.primaryScreen()
        self._screen_rect = screen.geometry() if screen else QRect(0, 0, 1280, 720)
        self.setGeometry(self._screen_rect)
        self._progress = 0.0
        self._breathe = 1.0
        self._logo_alpha = 1.0
        self._logo = QPixmap(str(resource_path("assets/logo.png")))
        self._breathe_anim: QVariantAnimation | None = None
        self._iris_anim: QVariantAnimation | None = None
        self._fade_anim: QPropertyAnimation | None = None

    def start(self) -> None:
        self.setWindowOpacity(0.0)
        self.show()
        self.raise_()
        self._fade_anim = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade_anim.setDuration(FADE_IN_MS)
        self._fade_anim.setStartValue(0.0)
        self._fade_anim.setEndValue(1.0)
        self._fade_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade_anim.start()
        self._breathe_anim = QVariantAnimation(self)
        self._breathe_anim.setDuration(BREATHE_MS)
        self._breathe_anim.setStartValue(0.0)
        self._breathe_anim.setEndValue(1.0)
        self._breathe_anim.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._breathe_anim.valueChanged.connect(self._on_breathe)
        self._breathe_anim.finished.connect(self._start_iris)
        self._breathe_anim.start()

    def _on_breathe(self, value) -> None:
        # 1.0 → 1.055 → 1.0, one gentle breath.
        phase = float(value)
        if phase <= 0.5:
            self._breathe = 1.0 + 0.055 * math.sin(phase * math.pi)
        else:
            self._breathe = 1.0 + 0.055 * math.sin((1.0 - phase) * math.pi)
        self.update()

    def _start_iris(self) -> None:
        self._iris_anim = QVariantAnimation(self)
        self._iris_anim.setDuration(IRIS_MS)
        self._iris_anim.setStartValue(0.0)
        self._iris_anim.setEndValue(1.0)
        # Slow at first, then the circle sweeps open.
        self._iris_anim.setEasingCurve(QEasingCurve.Type.InCubic)
        self._iris_anim.valueChanged.connect(self._on_iris)
        self._iris_anim.finished.connect(self.finished.emit)
        self._iris_anim.start()

    def _on_iris(self, value) -> None:
        self._progress = max(0.0, min(1.0, float(value)))
        self._logo_alpha = max(0.0, 1.0 - self._progress * 1.9)
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), QColor(0, 0, 0, 0))
        painter.setCompositionMode(
            QPainter.CompositionMode.CompositionMode_SourceOver
        )

        center = QPointF(self.width() / 2, self.height() / 2)
        logo_r = LOGO_SIZE / 2
        max_r = math.hypot(self.width(), self.height()) / 2 + 60
        iris_r = logo_r + (max_r - logo_r) * self._progress

        # Dark window with a transparent circular hole. The already-visible
        # main window shows through the hole; no white desktop flash.
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.OddEvenFill)
        path.addRect(QRectF(self.rect()))
        path.addEllipse(center, iris_r, iris_r)

        dark = QRadialGradient(center, max_r * 1.15)
        dark.setColorAt(0.0, QColor(13, 21, 34, 255))
        dark.setColorAt(0.55, QColor(7, 12, 22, 255))
        dark.setColorAt(1.0, QColor(3, 6, 12, 255))
        painter.fillPath(path, dark)

        # A faint rim keeps the circular curtain edge readable.
        if 0.01 < self._progress < 0.995:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(120, 200, 255, 55), 1.2))
            painter.drawEllipse(center, iris_r, iris_r)

        if self._logo_alpha > 0.01:
            painter.save()
            painter.setOpacity(self._logo_alpha)
            r = logo_r * self._breathe * (1.0 + 0.28 * self._progress)
            glow = QRadialGradient(center, r * 1.75)
            glow.setColorAt(0.0, QColor(80, 190, 255, 80))
            glow.setColorAt(0.55, QColor(60, 150, 255, 28))
            glow.setColorAt(1.0, QColor(60, 150, 255, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(glow)
            painter.drawEllipse(center, r * 1.75, r * 1.75)

            target = QRectF(center.x() - r, center.y() - r, r * 2, r * 2)
            if not self._logo.isNull():
                clip = QPainterPath()
                clip.addEllipse(target)
                painter.save()
                painter.setClipPath(clip)
                painter.drawPixmap(target, self._logo, QRectF(self._logo.rect()))
                painter.restore()
            else:
                painter.setBrush(QColor(240, 250, 255, 235))
                painter.drawEllipse(target)

            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 190), 1.2))
            painter.drawEllipse(target)

            text_top = center.y() + logo_r + 24
            title_font = QFont("Microsoft YaHei UI", 16)
            title_font.setWeight(QFont.Weight.DemiBold)
            title_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 2.4)
            painter.setFont(title_font)
            painter.setPen(QColor(238, 249, 255, 232))
            painter.drawText(
                QRectF(0, text_top, self.width(), 30),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                "ShuiMoNT",
            )

            quote_font = QFont("Microsoft YaHei UI", 10)
            quote_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.0)
            painter.setFont(quote_font)
            painter.setPen(QColor(174, 208, 232, 192))
            painter.drawText(
                QRectF(0, text_top + 30, self.width(), 26),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop,
                "醉后不知天上水，满船清梦压星河",
            )
            painter.restore()
