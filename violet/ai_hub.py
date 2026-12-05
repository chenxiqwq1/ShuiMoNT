"""One AI识别 page: phone quiz + screen recognition as tabs."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QStackedWidget, QVBoxLayout, QWidget

from .widgets import SegmentedControl


class AIHubPage(QWidget):
    """Wraps the existing AI screen page and quiz page under one entry."""

    def __init__(self, ai_page: QWidget, quiz_page: QWidget, parent: QWidget | None = None):
        super().__init__(parent)
        self.ai_page = ai_page
        self.quiz_page = quiz_page

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        header = QHBoxLayout()
        header.setContentsMargins(24, 10, 24, 0)
        header.setSpacing(12)
        self.tabs = SegmentedControl(["手机答题", "屏幕识别"], 0)
        self.tabs.setFixedSize(292, 38)
        self.tabs.changed.connect(self._switch)
        header.addWidget(self.tabs)
        hint = QLabel("识屏与答题共用同一套 API 配置")
        hint.setObjectName("muted")
        header.addWidget(hint)
        header.addStretch(1)
        layout.addLayout(header)

        self.stack = QStackedWidget()
        self.stack.setStyleSheet("QStackedWidget { background: transparent; }")
        self.stack.addWidget(self.quiz_page)
        self.stack.addWidget(self.ai_page)
        layout.addWidget(self.stack, 1)
        self.stack.setCurrentWidget(self.quiz_page)

    def _switch(self, index: int) -> None:
        page = self.quiz_page if index == 0 else self.ai_page
        self.stack.setCurrentWidget(page)
        if hasattr(page, "on_shown"):
            page.on_shown()

    def show_quiz(self) -> None:
        self.tabs.setCurrent(0, emit=False)
        self.stack.setCurrentWidget(self.quiz_page)
        if hasattr(self.quiz_page, "on_shown"):
            self.quiz_page.on_shown()

    def show_screen(self) -> None:
        self.tabs.setCurrent(1, emit=False)
        self.stack.setCurrentWidget(self.ai_page)
        if hasattr(self.ai_page, "on_shown"):
            self.ai_page.on_shown()

    def current_page(self) -> QWidget:
        return self.stack.currentWidget()

    def on_shown(self) -> None:
        page = self.current_page()
        if hasattr(page, "on_shown"):
            page.on_shown()
