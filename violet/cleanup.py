"""Glass cleanup dialog shown while deleting local usage traces."""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QElapsedTimer,
    Property,
    QPropertyAnimation,
    QThread,
    QTimer,
    Qt,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QVBoxLayout, QWidget


class CleanupWorker(QThread):
    progress = Signal(int, int, str)
    completed = Signal(int, list)

    def __init__(self, root: Path, parent=None):
        super().__init__(parent)
        self.root = Path(root)

    def run(self) -> None:
        root = self.root.resolve()
        files: list[Path] = []
        if root.exists():
            try:
                files = [path for path in root.rglob("*") if path.is_file()]
            except OSError:
                files = []
        total = max(1, len(files))
        deleted = 0
        errors: list[str] = []
        for index, path in enumerate(files, start=1):
            try:
                resolved = path.resolve()
                if resolved.is_relative_to(root):
                    resolved.unlink(missing_ok=True)
                    deleted += 1
            except OSError as exc:
                errors.append(f"{path.name}: {exc}")
            self.progress.emit(index, total, path.name)
            time.sleep(0.045)
        if not files:
            self.progress.emit(1, 1, "没有需要清理的文件")
            time.sleep(0.55)
        # Remove empty subdirectories, but keep the data root itself.
        if root.exists():
            for folder in sorted(
                (path for path in root.rglob("*") if path.is_dir()),
                key=lambda path: len(path.parts),
                reverse=True,
            ):
                try:
                    folder.rmdir()
                except OSError:
                    pass
        self.completed.emit(deleted, errors)


class GlassProgress(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._value = 0.0
        self._target = 0.0
        self._shimmer = 0.0
        self.setMinimumHeight(18)
        self._anim = QPropertyAnimation(self, b"value", self)
        self._anim.setDuration(320)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._timer = QTimer(self)
        self._timer.setInterval(28)
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self._elapsed = QElapsedTimer()
        self._elapsed.start()

    def get_value(self) -> float:
        return self._value

    def set_value(self, value: float) -> None:
        self._value = max(0.0, min(100.0, float(value)))
        self.update()

    value = Property(float, get_value, set_value)

    def set_progress(self, value: float) -> None:
        self._target = max(0.0, min(100.0, float(value)))
        self._anim.stop()
        self._anim.setStartValue(self._value)
        self._anim.setEndValue(self._target)
        self._anim.start()

    def _tick(self) -> None:
        self._shimmer = (self._shimmer + 0.028) % 1.0
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.rect().adjusted(0, 3, 0, -3)
        track = QPainterPath()
        track.addRoundedRect(rect, 6, 6)
        painter.fillPath(track, QColor(255, 255, 255, 82))
        painter.setPen(QPen(QColor(255, 255, 255, 145), 1))
        painter.drawPath(track)
        if self._value <= 0:
            return
        fill_width = max(2.0, rect.width() * self._value / 100.0)
        fill_rect = rect.adjusted(0, 0, -(rect.width() - fill_width), 0)
        fill = QPainterPath()
        fill.addRoundedRect(fill_rect, 5, 5)
        gradient = QLinearGradient(fill_rect.left(), 0, fill_rect.right(), 0)
        gradient.setColorAt(0.0, QColor(47, 128, 237))
        gradient.setColorAt(0.55, QColor(34, 199, 232))
        gradient.setColorAt(1.0, QColor(67, 216, 185))
        painter.fillPath(fill, gradient)
        # Moving highlight makes the progress feel alive rather than stepped.
        shine_x = fill_rect.left() + (fill_rect.width() + 90) * self._shimmer
        shine = QPainterPath()
        shine.addRoundedRect(fill_rect, 5, 5)
        painter.setClipPath(shine)
        painter.setPen(QPen(QColor(255, 255, 255, 110), 10))
        painter.drawLine(int(shine_x), int(fill_rect.top()), int(shine_x + 18), int(fill_rect.bottom()))


class CleanupDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("正在清除使用痕迹")
        self.setWindowFlags(
            Qt.WindowType.Dialog
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setFixedSize(560, 318)
        self._done = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(34, 28, 34, 26)
        layout.setSpacing(8)

        icon = QLabel("✦")
        icon.setStyleSheet("color:#2F80ED; font-size:22px;")
        layout.addWidget(icon)
        title = QLabel("正在清除使用痕迹…")
        title.setStyleSheet("color:#173B52; font-size:20px; font-weight:700;")
        layout.addWidget(title)
        subtitle = QLabel("关闭前删除本机识屏截图、识题截图、识别历史和运行日志。")
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet("color:#5C7A8E; font-size:11px;")
        layout.addWidget(subtitle)
        layout.addSpacing(8)

        self.bar = GlassProgress()
        layout.addWidget(self.bar)
        self.status = QLabel("准备清理…")
        self.status.setStyleSheet("color:#5C7A8E; font-size:11px;")
        layout.addWidget(self.status)
        self.count = QLabel("已清理 0 项")
        self.count.setStyleSheet("color:#2F6E9A; font-size:12px; font-weight:600;")
        layout.addWidget(self.count)
        layout.addStretch(1)
        note = QLabel("API 配置和本机保存的截图目录不会被删除。完成后自动退出。")
        note.setWordWrap(True)
        note.setStyleSheet("color:#8AA6B8; font-size:10px;")
        layout.addWidget(note)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        parent = self.parentWidget()
        if parent is not None:
            center = parent.geometry().center()
            self.move(center.x() - self.width() // 2, center.y() - self.height() // 2)
        else:
            screen = QApplication.primaryScreen()
            if screen is not None:
                center = screen.availableGeometry().center()
                self.move(center.x() - self.width() // 2, center.y() - self.height() // 2)
            self.raise_()
            self.activateWindow()

    def update_progress(self, done: int, total: int, name: str) -> None:
        percent = 100.0 * done / max(1, total)
        self.bar.set_progress(percent)
        self.status.setText(f"正在清理：{name}" if name else "正在清理…")
        self.count.setText(f"已清理 {done} 项")

    def finish(self, count: int, errors: list) -> None:
        self._done = True
        self.bar.set_progress(100)
        self.count.setText(f"已清理 {count} 项")
        if errors:
            self.status.setText(f"清理完成，{len(errors)} 项被占用")
        else:
            self.status.setText("清理完成，正在退出")
        QTimer.singleShot(620, self.accept)

    def reject(self) -> None:
        if self._done:
            super().reject()

    def closeEvent(self, event) -> None:
        if self._done:
            super().closeEvent(event)
        else:
            event.ignore()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.rect().adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 22, 22)
        glass = QLinearGradient(rect.topLeft(), rect.bottomRight())
        glass.setColorAt(0.0, QColor(255, 255, 255, 250))
        glass.setColorAt(0.55, QColor(246, 252, 255, 245))
        glass.setColorAt(1.0, QColor(224, 241, 255, 242))
        painter.fillPath(path, glass)
        painter.setPen(QPen(QColor(255, 255, 255, 230), 1.2))
        painter.drawPath(path)
        accent = QLinearGradient(rect.left() + 40, 0, rect.right() - 40, 0)
        accent.setColorAt(0.0, QColor(47, 128, 237, 0))
        accent.setColorAt(0.45, QColor(47, 128, 237, 130))
        accent.setColorAt(0.75, QColor(34, 199, 232, 115))
        accent.setColorAt(1.0, QColor(34, 199, 232, 0))
        painter.setPen(QPen(accent, 1.2))
        painter.drawLine(rect.left() + 28, 1, rect.right() - 28, 1)
