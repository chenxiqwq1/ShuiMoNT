"""AI screen reader page: provider cards, capture, vision analysis and search."""

from __future__ import annotations

import hashlib
import html
import json
import math
import re
import threading
import time
import urllib.parse
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (
    QBuffer,
    QIODevice,
    QObject,
    QPointF,
    QPropertyAnimation,
    QRectF,
    QVariantAnimation,
    QSettings,
    QSize,
    Qt,
    QThread,
    QTimer,
    QUrl,
    Property,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QFont,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QApplication,
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .ai_client import AIError, AIConfig, analyze_image, complete_text, list_models
from .ai_discovery import (
    FoundConfig,
    discover,
    find_local_vision_model,
    is_local_url,
    is_vision_model,
    scan_local_services,
)
from .backend import Device, data_dir, run_adb
from .icons import svg_icon
from .theme import QSS
from .widgets import (
    EmptyState,
    GlassCard,
    GlassChoiceDialog,
    GradientLabel,
    SegmentedControl,
    SkeletonPanel,
)


DEFAULT_PROMPT = """请识别这张手机截图：
1. 当前是什么 App / 页面，正在做什么；
2. 提取屏幕上的关键文字、数字、按钮与状态；
3. 用简洁中文总结页面内容。

最后单独输出一行：检索关键词：关键词1 关键词2 关键词3"""

OCR_PROMPT = """请逐字提取这张手机截图里的所有可见文字，按屏幕从上到下排列；
保留按钮名、数字、时间、提示语和链接，不要翻译，不要省略。

最后单独输出一行：检索关键词：关键词1 关键词2 关键词3"""

EXPLAIN_PROMPT = """请解释这张手机截图：
- 当前界面属于什么 App / 功能；
- 页面上的每个主要区域和按钮是做什么的；
- 如果用户想完成当前页面上的操作，下一步应该点哪里。

最后单独输出一行：检索关键词：关键词1 关键词2 关键词3"""

VISION_PROMPT = """你是一个手机屏幕视觉识别器。请完整读取这张截图：
1. 当前应用/页面名称与用途；
2. 页面布局、主要按钮、状态栏信息；
3. 逐字提取可见的关键文字、数字、链接、提示；
4. 如果有图片、图表或商品，描述其内容。
输出结构化中文，尽量保留原文，不要自行省略关键文字。"""

LIVE_PROMPT = """这是手机实时画面的一帧。请用 2–4 句话说明：
1. 当前在什么 App / 页面；
2. 相比普通页面，这一帧最值得注意的内容或变化；
3. 提取关键文字/数字。

最后单独输出一行：检索关键词：关键词1 关键词2 关键词3"""


@dataclass
class ProviderConfig:
    key: str
    name: str
    short: str
    letter: str
    description: str
    base_url: str
    model: str
    api_key: str
    supports_vision: bool
    accent: str

    @property
    def ready(self) -> bool:
        if not self.base_url.strip() or not self.model.strip():
            return False
        return bool(self.api_key.strip()) or is_local_url(self.base_url)

    def ai_config(self) -> AIConfig:
        return AIConfig(self.base_url, self.api_key, self.model)


def choose_model(provider_key: str, models: list[str]) -> str:
    if not models:
        return ""
    if provider_key == "doubao":
        preferred = [model for model in models if is_vision_model(model)]
        return preferred[0] if preferred else models[0]
    if provider_key == "qwen":
        preferred = [
            model
            for model in models
            if "qwen" in model.lower() and "vl" in model.lower()
        ]
        return preferred[0] if preferred else models[0]
    preferred = [model for model in models if "deepseek" in model.lower()]
    return preferred[0] if preferred else models[0]


CONSOLE_URLS = {
    "deepseek": "https://platform.deepseek.com/api_keys",
    "doubao": "https://console.volcengine.com/ark",
    "qwen": "https://bailian.console.aliyun.com/",
}

_MODEL_SUGGESTIONS = {
    "qwen": ["qwen2.5vl:7b", "qwen2.5-vl-7b-instruct", "qwen-vl-max", "qwen-vl-plus"],
    "doubao": [
        "doubao-1.5-vision-pro-32k-250115",
        "doubao-1.5-vision-lite-250315",
    ],
    "deepseek": ["deepseek-chat", "deepseek-reasoner", "deepseek-r1:7b"],
}


def pick_provider_model(
    parent: QWidget,
    provider_key: str,
) -> tuple[str, str, bool, bool] | None:
    """Glass list of local + suggested models.

    Returns (base_url_or_empty, model, is_local, supports_vision).
    """
    items: list[str] = []
    mapping: dict[str, tuple[str, str, bool, bool]] = {}
    seen: set[str] = set()
    for service in scan_local_services():
        for model in service.models:
            if model in seen:
                continue
            seen.add(model)
            capability = "视觉" if is_vision_model(model) else "文本"
            label = f"{service.label} · {model}  ·  本机{capability}"
            items.append(label)
            mapping[label] = (
                service.base_url,
                model,
                True,
                is_vision_model(model),
            )
    for model in _MODEL_SUGGESTIONS.get(provider_key, []):
        if model in seen:
            continue
        seen.add(model)
        capability = "视觉" if is_vision_model(model) else "文本"
        label = f"{model}  ·  云端{capability}"
        items.append(label)
        mapping[label] = ("", model, False, is_vision_model(model))
    if not items:
        return None
    dialog = GlassChoiceDialog(
        parent,
        "选择模型",
        "选择本机模型或云端模型；本机模型会自动切换 Base URL 并清空 Key。",
        items,
    )
    if dialog.exec() != QDialog.DialogCode.Accepted:
        return None
    return mapping.get(dialog.selected_text())


PROVIDERS = {
    "doubao": ProviderConfig(
        key="doubao",
        name="豆包",
        short="豆包",
        letter="豆",
        description="多模态 · 直接识屏",
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        model="doubao-1.5-vision-pro-32k-250115",
        api_key="",
        supports_vision=True,
        accent="#18B486",
    ),
    "deepseek": ProviderConfig(
        key="deepseek",
        name="DeepSeek",
        short="DeepSeek",
        letter="DS",
        description="文本 · 豆包识屏后深读",
        base_url="https://api.deepseek.com",
        model="deepseek-flash",
        api_key="",
        supports_vision=False,
        accent="#4D6BFE",
    ),
    "qwen": ProviderConfig(
        key="qwen",
        name="千问",
        short="千问",
        letter="Q",
        description="Qwen 视觉 · 本机 / 云端",
        base_url="http://127.0.0.1:11434/v1",
        model="qwen2.5vl:7b",
        api_key="",
        supports_vision=True,
        accent="#7C5CFF",
    ),
}


class ProviderCard(QAbstractButton):
    """Frosted glass model selector card."""

    def __init__(self, provider: ProviderConfig, parent: QWidget | None = None):
        super().__init__(parent)
        self.provider = provider
        self._configured = False
        self._hover = 0.0
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(184, 92)
        self._anim = QPropertyAnimation(self, b"hoverProgress", self)
        self._anim.setDuration(160)
        self.toggled.connect(lambda _: self.update())

    def get_hover_progress(self) -> float:
        return self._hover

    def set_hover_progress(self, value: float) -> None:
        self._hover = value
        self.update()

    hoverProgress = Property(float, get_hover_progress, set_hover_progress)

    def setConfigured(self, configured: bool) -> None:
        self._configured = configured
        self.update()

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

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 17, 17)
        selected = self.isChecked()
        hover = self._hover

        fill = QLinearGradient(rect.topLeft(), rect.bottomRight())
        if selected:
            fill.setColorAt(0.0, QColor(255, 255, 255, 238))
            fill.setColorAt(0.6, QColor(235, 248, 255, 220))
            fill.setColorAt(1.0, QColor(218, 240, 255, 210))
        else:
            fill.setColorAt(0.0, QColor(255, 255, 255, int(178 + 30 * hover)))
            fill.setColorAt(1.0, QColor(240, 250, 255, int(130 + 35 * hover)))
        painter.fillPath(path, fill)

        border = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
        if selected:
            border.setColorAt(0.0, QColor(self.provider.accent))
            border.setColorAt(1.0, QColor("#22C7E8"))
        else:
            border.setColorAt(0.0, QColor(255, 255, 255, 190))
            border.setColorAt(1.0, QColor(107, 165, 198, 90))
        painter.setPen(QPen(border, 1.5 if selected else 1.0))
        painter.drawPath(path)

        accent = QColor(self.provider.accent)
        badge = QRectF(12, 13, 32, 32)
        gradient = QLinearGradient(badge.topLeft(), badge.bottomRight())
        gradient.setColorAt(0.0, accent)
        gradient.setColorAt(1.0, accent.lighter(135))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(gradient)
        painter.drawEllipse(badge)
        painter.setPen(QColor("#FFFFFF"))
        font = QFont("Microsoft YaHei UI", 10)
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, self.provider.letter)

        painter.setPen(QColor("#173F59"))
        font = QFont("Microsoft YaHei UI", 10)
        font.setWeight(QFont.Weight.Bold)
        painter.setFont(font)
        painter.drawText(QRectF(53, 12, 108, 22), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.provider.name)
        painter.setPen(QColor("#68879B"))
        font = QFont("Microsoft YaHei UI", 8)
        painter.setFont(font)
        painter.drawText(QRectF(53, 36, 122, 18), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.provider.description)
        painter.setPen(QColor("#1B8F78") if self._configured else QColor("#A07A48"))
        painter.drawText(
            QRectF(53, 57, 122, 18),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "● 已配置" if self._configured else "○ 未配置",
        )

        check_rect = QRectF(160, 12, 14, 14)
        if selected:
            painter.setBrush(QColor("#2F80ED"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(check_rect)
            painter.setPen(QPen(QColor("#FFFFFF"), 1.7))
            painter.drawLine(QPointF(163.5, 19), QPointF(166.5, 22))
            painter.drawLine(QPointF(166.5, 22), QPointF(171, 16.8))
        else:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255, 255, 255, 210), 1))
            painter.drawEllipse(check_rect)

        if hover > 0.02 and not selected:
            glow = QLinearGradient(rect.left(), 0, rect.right(), 0)
            glow.setColorAt(0.0, QColor(47, 128, 237, 0))
            glow.setColorAt(0.5, QColor(47, 128, 237, int(85 * hover)))
            glow.setColorAt(1.0, QColor(34, 199, 232, 0))
            painter.setPen(QPen(glow, 1))
            painter.drawLine(QPointF(rect.left() + 16, 1), QPointF(rect.right() - 16, 1))


class ImagePreview(QWidget):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._pixmap: QPixmap | None = None
        self.setMinimumHeight(250)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_image(self, pixmap: QPixmap) -> None:
        self._pixmap = pixmap
        self.update()

    def clear(self) -> None:
        self._pixmap = None
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, 16, 16)
        bg = QLinearGradient(rect.topLeft(), rect.bottomRight())
        bg.setColorAt(0.0, QColor("#163F5A"))
        bg.setColorAt(1.0, QColor("#0E2C43"))
        painter.fillPath(path, bg)

        if self._pixmap and not self._pixmap.isNull():
            # Blurred, dimmed cover image fills the card; the actual screenshot
            # stays sharp and centered so a tall phone screen doesn't look tiny.
            cover = self._pixmap.scaled(
                int(rect.width()),
                int(rect.height()),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.save()
            painter.setClipPath(path)
            painter.setOpacity(0.20)
            painter.drawPixmap(
                int(rect.center().x() - cover.width() / 2),
                int(rect.center().y() - cover.height() / 2),
                cover,
            )
            painter.restore()
            overlay = QLinearGradient(rect.topLeft(), rect.bottomRight())
            overlay.setColorAt(0.0, QColor(12, 35, 55, 150))
            overlay.setColorAt(1.0, QColor(8, 28, 45, 215))
            painter.fillPath(path, overlay)

            available = rect.adjusted(14, 12, -14, -12)
            scaled = self._pixmap.scaled(
                int(available.width()),
                int(available.height()),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            x = available.x() + (available.width() - scaled.width()) / 2
            y = available.y() + (available.height() - scaled.height()) / 2
            image_rect = QRectF(x, y, scaled.width(), scaled.height())
            clip = QPainterPath()
            clip.addRoundedRect(image_rect, 9, 9)
            painter.save()
            painter.setClipPath(clip)
            painter.drawPixmap(image_rect.toRect(), scaled)
            painter.restore()
            painter.setPen(QPen(QColor(255, 255, 255, 70), 1))
            painter.drawPath(clip)
        else:
            icon = svg_icon("phone", "#9CC6DE", 34).pixmap(34, 34)
            painter.drawPixmap(int(rect.center().x() - 17), int(rect.center().y() - 28), icon)
            painter.setPen(QColor("#A9C9DB"))
            painter.setFont(QFont("Microsoft YaHei UI", 10))
            painter.drawText(
                QRectF(rect.left(), rect.center().y() + 12, rect.width(), 24),
                Qt.AlignmentFlag.AlignCenter,
                "等待屏幕画面",
            )


class SettingsDialog(QDialog):
    def __init__(self, provider: ProviderConfig, parent: QWidget | None = None):
        super().__init__(parent)
        self.provider = provider
        self.setWindowTitle(f"AI 接口设置 · {provider.name}")
        self.setModal(True)
        self.setMinimumWidth(560)
        self.setStyleSheet(QSS)
        self.saved: ProviderConfig | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 22, 26, 22)
        layout.setSpacing(14)

        title = QLabel(f"{provider.name} · API 设置")
        title.setObjectName("cardTitle")
        layout.addWidget(title)
        if provider.key == "doubao":
            description_text = (
                "豆包：Base URL 默认火山方舟，模型可填 Model ID 或推理接入点 ID（ep-...）。"
            )
        elif provider.key == "qwen":
            description_text = (
                "千问：默认连接本机 Ollama 的 qwen2.5vl:7b；也可以改成"
                " DashScope 兼容地址并填 API Key。"
            )
        else:
            description_text = (
                "DeepSeek：官方 deepseek-flash 是文本模型。不勾选「支持图片」时，"
                "会先用豆包/千问识屏，再由 DeepSeek 分析。"
            )
        description = QLabel(description_text)
        description.setWordWrap(True)
        description.setObjectName("muted")
        layout.addWidget(description)

        form = QFormLayout()
        form.setContentsMargins(0, 4, 0, 0)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(10)
        self.base_edit = QLineEdit(provider.base_url)
        self.base_edit.setPlaceholderText("https://...")
        self.key_edit = QLineEdit(provider.api_key)
        self.key_edit.setPlaceholderText("sk-... / API Key")
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.model_edit = QLineEdit(provider.model)
        self.model_edit.setPlaceholderText("model id / ep-...")
        for edit in (self.base_edit, self.key_edit, self.model_edit):
            edit.setMinimumWidth(370)
        form.addRow("Base URL", self.base_edit)
        key_row = QWidget()
        key_layout = QHBoxLayout(key_row)
        key_layout.setContentsMargins(0, 0, 0, 0)
        key_layout.setSpacing(6)
        key_layout.addWidget(self.key_edit, 1)
        self.paste_btn = QPushButton("粘贴 Key")
        self.paste_btn.setObjectName("compactButton")
        self.paste_btn.setFixedHeight(30)
        self.paste_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.paste_btn.setToolTip("从剪贴板填入 Key，并立即验证 / 获取模型")
        self.paste_btn.clicked.connect(self._paste_key)
        key_layout.addWidget(self.paste_btn)
        self.console_btn = QPushButton("登录控制台")
        self.console_btn.setObjectName("compactButton")
        self.console_btn.setFixedHeight(30)
        self.console_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.console_btn.setToolTip("在浏览器打开官方控制台；登录后创建 API Key，复制回来点「粘贴 Key」")
        self.console_btn.clicked.connect(self._open_console)
        key_layout.addWidget(self.console_btn)
        form.addRow("API Key", key_row)
        model_row = QWidget()
        model_layout = QHBoxLayout(model_row)
        model_layout.setContentsMargins(0, 0, 0, 0)
        model_layout.setSpacing(6)
        model_layout.addWidget(self.model_edit, 1)
        self.fetch_btn = QPushButton("自动获取")
        self.fetch_btn.setObjectName("compactButton")
        self.fetch_btn.setFixedHeight(30)
        self.fetch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.fetch_btn.setToolTip("调用当前 Base URL 的 /models；云端 API 需要有效 Key")
        self.fetch_btn.clicked.connect(self._fetch_models)
        model_layout.addWidget(self.fetch_btn)
        self.pick_btn = QPushButton("选模型")
        self.pick_btn.setObjectName("compactButton")
        self.pick_btn.setFixedHeight(30)
        self.pick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pick_btn.setToolTip("用毛玻璃列表选择本机或云端模型")
        self.pick_btn.clicked.connect(self._pick_model)
        model_layout.addWidget(self.pick_btn)
        self.local_btn = QPushButton("本机")
        self.local_btn.setObjectName("compactButton")
        self.local_btn.setFixedHeight(30)
        self.local_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.local_btn.setToolTip("扫描 Ollama / LM Studio / vLLM 等本机 OpenAI 兼容服务，不需要 API Key")
        self.local_btn.clicked.connect(self._detect_local)
        model_layout.addWidget(self.local_btn)
        form.addRow("模型", model_row)
        layout.addLayout(form)

        self.model_status = QLabel("云端 Key 需在官方控制台创建；本机模型可用「本机」导入，无需 Key。")
        self.model_status.setObjectName("muted")
        self.model_status.setWordWrap(True)
        layout.addWidget(self.model_status)

        show_key = QCheckBox("显示 API Key")
        show_key.toggled.connect(
            lambda checked: self.key_edit.setEchoMode(
                QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
            )
        )
        layout.addWidget(show_key)

        self.vision_check = QCheckBox("该接口支持图片输入（视觉模型）")
        self.vision_check.setChecked(provider.supports_vision)
        layout.addWidget(self.vision_check)

        note = QLabel("API Key 只保存在本机 QSettings 中（明文），不会写入运行日志。")
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 4, 0, 0)
        reset = QPushButton("填入默认")
        reset.setObjectName("linkButton")
        reset.clicked.connect(self._reset)
        buttons.addWidget(reset)
        buttons.addStretch(1)
        cancel = QPushButton("取消")
        cancel.setObjectName("secondaryButton")
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        save = QPushButton("保存")
        save.setObjectName("primaryButton")
        save.clicked.connect(self._save)
        buttons.addWidget(save)
        layout.addLayout(buttons)

    def _open_console(self) -> None:
        url = CONSOLE_URLS.get(self.provider.key, "")
        if not url:
            return
        QDesktopServices.openUrl(QUrl(url))
        self.model_status.setText(
            "已打开官方控制台：登录后创建/复制 API Key，回到这里点「粘贴 Key」。"
            "官方接口不支持第三方账号 OAuth，工具不能代登录或代取 Key。"
        )
        self.model_status.setStyleSheet("color:#7B98AB; font-size:11px;")

    def _paste_key(self) -> None:
        text = QApplication.clipboard().text().strip()
        if text.lower().startswith("bearer "):
            text = text[7:].strip()
        if not text:
            self.model_status.setText("剪贴板是空的；先复制控制台里的 API Key。")
            self.model_status.setStyleSheet("color:#C45353; font-size:11px;")
            return
        if len(text) < 16 or " " in text or "http" in text.lower():
            self.model_status.setText("剪贴板不像 API Key；请只复制 Key 本身。")
            self.model_status.setStyleSheet("color:#C45353; font-size:11px;")
            return
        self.key_edit.setText(text)
        self.model_status.setText("已从剪贴板填入 Key，正在验证并获取模型…")
        self.model_status.setStyleSheet("color:#7B98AB; font-size:11px;")
        self._fetch_models()

    def _fetch_models(self) -> None:
        base = self.base_edit.text().strip().rstrip("/")
        if not base:
            self.model_status.setText("先填 Base URL")
            self.model_status.setStyleSheet("color:#C45353; font-size:11px;")
            return
        self.fetch_btn.setEnabled(False)
        self.model_status.setStyleSheet("color:#7B98AB; font-size:11px;")
        self.model_status.setText("正在调用 /models ...")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        QApplication.processEvents()
        try:
            models = list_models(
                AIConfig(base, self.key_edit.text().strip(), self.model_edit.text().strip()),
                timeout=8,
            )
        except Exception as exc:  # noqa: BLE001
            models = []
            message = str(exc)
            if "401" in message or "Authentication" in message or "未授权" in message or "无效" in message:
                message = (
                    "401：API Key 缺失或无效。自动获取模型不能代替 Key；"
                    "如果要用本机模型，点「本机」，Base URL 用 http://127.0.0.1:11434/v1，Key 留空。"
                )
            self.model_status.setText(f"获取失败：{message}")
            self.model_status.setStyleSheet("color:#C45353; font-size:11px;")
        finally:
            QApplication.restoreOverrideCursor()
            self.fetch_btn.setEnabled(True)
        if models:
            preferred = choose_model(self.provider.key, models)
            self.model_edit.setText(preferred)
            self.model_status.setText(f"发现 {len(models)} 个模型，已选择 {preferred}")
            self.model_status.setToolTip("\n".join(models[:60]))
            self.model_status.setStyleSheet("color:#1B8F78; font-size:11px;")

    def _pick_model(self) -> None:
        picked = pick_provider_model(self, self.provider.key)
        if picked is None:
            return
        base, model, is_local, vision = picked
        if is_local:
            self.base_edit.setText(base)
            self.key_edit.clear()
        self.model_edit.setText(model)
        self.vision_check.setChecked(vision)
        if is_local:
            self.model_status.setText(
                f"已选本机模型 {model}；Base URL={base}，Key 留空，点保存。"
            )
            self.model_status.setStyleSheet("color:#1B8F78; font-size:11px;")
        else:
            self.model_status.setText(
                f"已选云端模型 {model}；Base URL 保持当前值，Key 按服务商填写。"
            )
            self.model_status.setStyleSheet("color:#7B98AB; font-size:11px;")

    def _detect_local(self) -> None:
        self.local_btn.setEnabled(False)
        self.model_status.setStyleSheet("color:#7B98AB; font-size:11px;")
        self.model_status.setText("正在扫描本机 Ollama / LM Studio / vLLM ...")
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        QApplication.processEvents()
        try:
            services = scan_local_services()
        finally:
            QApplication.restoreOverrideCursor()
            self.local_btn.setEnabled(True)
        if not services:
            self.model_status.setText(
                "没有发现本机模型服务。先启动 Ollama（11434）或 LM Studio（1234），"
                "再点「本机」；云端 401 不是本机服务。"
            )
            self.model_status.setStyleSheet("color:#C45353; font-size:11px;")
            return
        items: list[str] = []
        mapping: dict[str, tuple[str, str, str]] = {}
        for service in services:
            vision_models = [
                model for model in service.models if is_vision_model(model)
            ]
            preferred = (
                vision_models[0]
                if vision_models
                else choose_model(self.provider.key, service.models)
            )
            ordered = [preferred] + [model for model in service.models if model != preferred]
            for model in ordered:
                capability = "视觉" if is_vision_model(model) else "文本"
                label = f"{service.label} · {model}  ·  {capability}"
                items.append(label)
                mapping[label] = (service.label, service.base_url, model)
        dialog = GlassChoiceDialog(
            self,
            "本机模型",
            "选择本机 OpenAI 兼容服务与模型（不需要 API Key）：",
            items,
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        choice = dialog.selected_text()
        if choice not in mapping:
            return
        label, base, model = mapping[choice]
        self.base_edit.setText(base)
        self.model_edit.setText(model)
        self.key_edit.clear()
        self.vision_check.setChecked(is_vision_model(model))
        if is_vision_model(model):
            self.model_status.setText(
                f"已从本机 {label} 导入视觉模型 {model}。Base URL={base}，"
                "API Key 留空，点保存即可。"
            )
            self.model_status.setStyleSheet("color:#1B8F78; font-size:11px;")
        else:
            self.model_status.setText(
                f"已导入 {model}，但它是纯文本模型，不能识屏。"
                "实时识题请改选 qwen2.5vl:7b 等视觉模型。"
            )
            self.model_status.setStyleSheet("color:#C47A18; font-size:11px;")
        self.model_status.setToolTip("本机 OpenAI 兼容接口不需要云端 Key；模型能力请按模型本身判断。")

    def _reset(self) -> None:
        default = PROVIDERS[self.provider.key]
        self.base_edit.setText(default.base_url)
        self.model_edit.setText(default.model)
        self.vision_check.setChecked(default.supports_vision)

    def _save(self) -> None:
        base = self.base_edit.text().strip().rstrip("/")
        model = self.model_edit.text().strip()
        if not base or not model:
            self.base_edit.setFocus()
            return
        self.saved = ProviderConfig(
            key=self.provider.key,
            name=self.provider.name,
            short=self.provider.short,
            letter=self.provider.letter,
            description=self.provider.description,
            base_url=base,
            model=model,
            api_key=self.key_edit.text().strip(),
            supports_vision=self.vision_check.isChecked(),
            accent=self.provider.accent,
        )
        self.accept()


class CaptureWorker(QThread):
    done = Signal(bytes)
    failed = Signal(str)

    def __init__(self, serial: str, parent: QObject | None = None):
        super().__init__(parent)
        self.serial = serial

    def run(self) -> None:
        try:
            data = run_adb(
                ["exec-out", "screencap", "-p"],
                serial=self.serial,
                timeout=20,
                binary=True,
            )
            if not data.startswith(b"\x89PNG"):
                raise AIError("截屏数据不是有效 PNG")
            self.done.emit(data)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class AnalyzeWorker(QThread):
    stage = Signal(str)
    done = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        image_bytes: bytes,
        mime: str,
        prompt: str,
        selected: ProviderConfig,
        vision: ProviderConfig | None,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.image_bytes = image_bytes
        self.mime = mime
        self.prompt = prompt
        self.selected = selected
        self.vision = vision

    def run(self) -> None:
        try:
            if self.vision is not None:
                self.stage.emit(f"{self.vision.short} 正在识屏...")
                description = analyze_image(
                    self.image_bytes,
                    VISION_PROMPT,
                    self.vision.ai_config(),
                    mime=self.mime,
                    max_tokens=1800,
                )
                self.stage.emit(f"{self.selected.short} 正在分析...")
                prompt = (
                    f"用户要求：\n{self.prompt}\n\n"
                    f"豆包对手机截图的识别结果：\n{description}\n\n"
                    "请基于以上屏幕内容完成用户要求。"
                    "最后单独输出一行：检索关键词：关键词1 关键词2 关键词3"
                )
                result = complete_text(prompt, self.selected.ai_config(), max_tokens=1600)
            else:
                self.stage.emit(f"{self.selected.short} 正在识屏...")
                result = analyze_image(
                    self.image_bytes,
                    self.prompt,
                    self.selected.ai_config(),
                    mime=self.mime,
                    max_tokens=1600,
                )
            self.done.emit(result)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class DiscoveryWorker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def run(self) -> None:
        try:
            self.done.emit(discover())
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


def _compress_for_api(png_bytes: bytes) -> tuple[bytes, str]:
    image = QImage.fromData(png_bytes)
    if image.isNull():
        return png_bytes, "image/png"
    scaled = image
    if image.width() > 1280 or image.height() > 1280:
        scaled = image.scaled(
            1280,
            1280,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if scaled.save(buffer, "JPEG", 84):
        data = bytes(buffer.data())
        buffer.close()
        return data, "image/jpeg"
    buffer.close()
    return png_bytes, "image/png"


class ModelFetchWorker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, providers: list[tuple[str, ProviderConfig]], parent: QObject | None = None):
        super().__init__(parent)
        self.providers = providers

    def run(self) -> None:
        found: dict[str, str] = {}
        errors: list[str] = []
        for key, provider in self.providers:
            try:
                models = list_models(provider.ai_config(), timeout=8)
                chosen = choose_model(key, models)
                if chosen:
                    found[key] = chosen
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{provider.name}: {exc}")
        if found:
            self.done.emit(found)
        elif errors:
            self.failed.emit("；".join(errors))
        else:
            self.done.emit({})


class LiveWorker(QThread):
    """Continuously captures changed frames and sends them to the AI."""

    frame = Signal(bytes, bytes, str)
    stage = Signal(str)
    result = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        serial: str,
        selected: ProviderConfig,
        vision: ProviderConfig | None,
        interval: float,
        parent: QObject | None = None,
    ):
        super().__init__(parent)
        self.serial = serial
        self.selected = selected
        self.vision = vision
        self.interval = max(1.0, interval)
        self._stop = threading.Event()
        self.count = 0

    def request_stop(self) -> None:
        self._stop.set()

    def stop(self) -> None:
        self._stop.set()
        if not self.wait(1600):
            self.terminate()
            self.wait(600)

    def run(self) -> None:
        last_hash = ""
        while not self._stop.is_set():
            try:
                png = run_adb(
                    ["exec-out", "screencap", "-p"],
                    serial=self.serial,
                    timeout=18,
                    binary=True,
                )
                if not png.startswith(b"\x89PNG"):
                    raise AIError("实时截屏数据不是有效 PNG")
                digest = hashlib.sha1(png).hexdigest()
                if digest != last_hash:
                    last_hash = digest
                    api_bytes, mime = _compress_for_api(png)
                    self.frame.emit(png, api_bytes, mime)
                    self.stage.emit("AI 识屏中...")
                    if self.vision is not None:
                        description = analyze_image(
                            api_bytes,
                            VISION_PROMPT,
                            self.vision.ai_config(),
                            mime=mime,
                            max_tokens=1200,
                        )
                        prompt = (
                            f"{LIVE_PROMPT}\n\n豆包对当前帧的识别：\n{description}\n\n"
                            "请只基于当前帧回答，不要复述整段说明。"
                        )
                        result = complete_text(
                            prompt,
                            self.selected.ai_config(),
                            max_tokens=900,
                        )
                    else:
                        result = analyze_image(
                            api_bytes,
                            LIVE_PROMPT,
                            self.selected.ai_config(),
                            mime=mime,
                            max_tokens=900,
                        )
                    self.count += 1
                    self.result.emit(result)
                    self.stage.emit(f"已识别 {self.count} 帧 · 监听中")
                elif self.count == 0:
                    self.stage.emit("监听中 · 等待画面变化")
            except Exception as exc:  # noqa: BLE001
                self.failed.emit(str(exc))
                self.stage.emit("识别失败 · 继续监听")
            self._stop.wait(self.interval)


class MorphCapsule(QWidget):
    """A capsule that fluidly unfolds into a live-recognition panel."""

    toggle_live = Signal()
    mode_changed = Signal(str)
    interval_changed = Signal(float)

    COLLAPSED_W = 184
    COLLAPSED_H = 48
    EXPANDED_W = 564
    EXPANDED_H = 528

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._progress = 0.0
        self._target = 0
        self._live = False
        self._expanded = False
        self._radius = 24.0
        self._paint_live = False
        # No QGraphicsEffect on the capsule: it would shift child hit-testing.

        self._collapsed_label = QLabel("✦  实时识屏", self)
        self._collapsed_label.setObjectName("capsuleLabel")
        self._collapsed_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._collapsed_label.setStyleSheet("color:#1B5F8A; font-size:12px; font-weight:bold;")
        self._collapsed_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self._content = QWidget(self)
        self._content.setObjectName("capsuleContent")
        self._content.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self._content.setStyleSheet("QWidget#capsuleContent { background: transparent; }")
        self._build_content()
        self._content.hide()
        self._content_effect: QGraphicsOpacityEffect | None = None
        self._label_effect: QGraphicsOpacityEffect | None = None

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(900)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.valueChanged.connect(self._animate_value)
        self._anim.finished.connect(self._anim_finished)
        self.resize(self.COLLAPSED_W, self.COLLAPSED_H)
        self._layout(0.0)

    def _build_content(self) -> None:
        layout = QVBoxLayout(self._content)
        layout.setContentsMargins(6, 2, 6, 4)
        layout.setSpacing(8)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        title = QLabel("实时识屏")
        title.setObjectName("cardTitle")
        header.addWidget(title)
        live_tag = QLabel("LIVE FRAME")
        live_tag.setStyleSheet("color:#2F80ED; font-size:9px; font-weight:bold; letter-spacing:1px;")
        header.addWidget(live_tag)
        header.addStretch(1)
        close = QPushButton("×")
        close.setObjectName("iconButton")
        close.setFixedSize(28, 28)
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self.collapse)
        header.addWidget(close)
        layout.addLayout(header)

        subtitle = QLabel("每 2 秒读取一帧，只把发生变化的画面发给 AI。")
        subtitle.setObjectName("muted")
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)

        modes = QHBoxLayout()
        modes.setContentsMargins(0, 0, 0, 0)
        modes.setSpacing(5)
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.mode_buttons: dict[str, QPushButton] = {}
        for key, text in (
            ("doubao", "豆包视觉"),
            ("deepseek", "DeepSeek 深读"),
            ("qwen", "千问视觉"),
        ):
            button = QPushButton(text)
            button.setObjectName("chip")
            button.setCheckable(True)
            button.setFixedHeight(26)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, k=key: self._choose_mode(k))
            self.mode_group.addButton(button)
            self.mode_buttons[key] = button
            modes.addWidget(button)
        modes.addStretch(1)
        self.status = QLabel("已暂停")
        self.status.setObjectName("muted")
        modes.addWidget(self.status)
        layout.addLayout(modes)

        interval_row = QHBoxLayout()
        interval_row.setContentsMargins(0, 0, 0, 0)
        interval_row.setSpacing(6)
        label = QLabel("采样")
        label.setObjectName("muted")
        interval_row.addWidget(label)
        self.interval = SegmentedControl(["1 秒", "2 秒", "3 秒"], 1)
        self.interval.setFixedHeight(34)
        self.interval.changed.connect(self._interval_changed)
        interval_row.addWidget(self.interval, 1)
        layout.addLayout(interval_row)

        self.live_view = QTextBrowser()
        self.live_view.setObjectName("liveView")
        self.live_view.setOpenExternalLinks(True)
        self.live_view.setMinimumHeight(210)
        self.live_view.setHtml(
            '<p style="color:#8AA6B8;font-size:11px;">等待第一帧……<br>'
            '开始后只把发生变化的画面发给 AI。</p>'
        )
        layout.addWidget(self.live_view, 1)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        self.hint = QLabel("只发送变化的帧，减少 API 消耗。")
        self.hint.setObjectName("muted")
        footer.addWidget(self.hint)
        footer.addStretch(1)
        self.toggle_btn = QPushButton("开始实时")
        self.toggle_btn.setObjectName("primaryButton")
        self.toggle_btn.setFixedHeight(34)
        self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_btn.clicked.connect(self.toggle_live)
        footer.addWidget(self.toggle_btn)
        layout.addLayout(footer)

    def set_mode(self, key: str) -> None:
        for name, button in self.mode_buttons.items():
            button.setChecked(name == key)

    def set_interval(self, seconds: float) -> None:
        index = 0 if seconds <= 1.2 else 2 if seconds >= 2.8 else 1
        self.interval.setCurrent(index, emit=False)

    def set_live(self, active: bool, count: int = 0) -> None:
        self._live = active
        self._paint_live = active
        self._collapsed_label.setText("●  实时中" if active else "✦  实时识屏")
        self._collapsed_label.setStyleSheet(
            "color:#176F59; font-size:12px; font-weight:bold;" if active
            else "color:#1B5F8A; font-size:12px; font-weight:bold;"
        )
        self.toggle_btn.setText("暂停实时" if active else "开始实时")
        self.toggle_btn.setObjectName("dangerButton" if active else "primaryButton")
        self.toggle_btn.style().unpolish(self.toggle_btn)
        self.toggle_btn.style().polish(self.toggle_btn)
        self.status.setText(f"运行中 · {count} 帧" if active else "已暂停")
        self.update()

    def set_status(self, text: str) -> None:
        self.status.setText(text)

    def append_result(self, text: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        escaped = html.escape(text)
        if not getattr(self, "_has_live_result", False):
            self.live_view.clear()
            self._has_live_result = True
        self.live_view.append(
            f'<p style="color:#8AA6B8;font-size:10px;margin:8px 0 2px 0;">[{stamp}]</p>'
            f'<p style="color:#31566D;font-size:11px;margin:0 0 6px 0;">{escaped}</p>'
        )
        bar = self.live_view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def clear_results(self) -> None:
        self._has_live_result = False
        self.live_view.setHtml(
            '<p style="color:#8AA6B8;font-size:11px;">等待第一帧……<br>'
            '开始后只把发生变化的画面发给 AI。</p>'
        )

    def _choose_mode(self, key: str) -> None:
        self.mode_changed.emit(key)

    def _interval_changed(self, index: int) -> None:
        self.interval_changed.emit(float(index + 1))

    def toggle(self) -> None:
        if self._expanded:
            self.collapse()
        else:
            self.expand()

    def expand(self) -> None:
        if self._expanded:
            return
        self._expanded = True
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self._content.show()
        self._start_animation(1)

    def collapse(self) -> None:
        if not self._expanded:
            return
        self._expanded = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._start_animation(0)

    def _start_animation(self, target: int) -> None:
        self._target = target
        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()

    @staticmethod
    def _spring(t: float) -> float:
        if t <= 0:
            return 0.0
        if t >= 1:
            return 1.0
        # Critically damped step response, normalized to land exactly at 1.
        # No snap and no visible bounce — the panel arrives and settles.
        k = 5.2
        raw = 1.0 - math.exp(-k * t) * (1.0 + k * t)
        end = 1.0 - math.exp(-k) * (1.0 + k)
        return max(0.0, min(1.0, raw / end))

    def _animate_value(self, value) -> None:
        t = float(value)
        p = self._spring(t) if self._target == 1 else 1.0 - self._spring(t)
        self._layout(p)

    @staticmethod
    def _smooth(value: float) -> float:
        value = max(0.0, min(1.0, value))
        return value * value * (3.0 - 2.0 * value)

    def _apply_opacity(self, widget: QWidget, alpha: float) -> None:
        effect = widget.graphicsEffect()
        if not isinstance(effect, QGraphicsOpacityEffect):
            effect = QGraphicsOpacityEffect(widget)
            widget.setGraphicsEffect(effect)
        effect.setOpacity(max(0.0, min(1.0, alpha)))
        if widget is self._content:
            self._content_effect = effect
        else:
            self._label_effect = effect

    def _layout(self, p: float) -> None:
        self._progress = p
        parent = self.parentWidget()
        if parent is None:
            return
        margin = 24
        width = self.COLLAPSED_W + (self.EXPANDED_W - self.COLLAPSED_W) * p
        height = self.COLLAPSED_H + (self.EXPANDED_H - self.COLLAPSED_H) * p
        x = parent.width() - width - margin
        y = parent.height() - height - margin
        self.setGeometry(round(x), round(y), round(width), round(height))
        self._radius = 24.0 + (20.0 - 24.0) * p
        inner = 12 + 2 * p
        rise = (1.0 - p) * 8.0
        self._content.setGeometry(
            round(inner),
            round(inner + rise),
            max(10, round(width - inner * 2)),
            max(10, round(height - inner * 2 - rise)),
        )
        self._collapsed_label.setGeometry(0, 0, round(width), round(height))

        if self._target == 1:
            content_alpha = self._smooth((p - 0.45) / 0.45)
            label_alpha = self._smooth(1.0 - p / 0.45)
        else:
            content_alpha = self._smooth(p / 0.55)
            label_alpha = self._smooth((1.0 - p) / 0.35)

        if content_alpha > 0.01:
            self._content.show()
            self._apply_opacity(self._content, content_alpha)
        else:
            self._content.hide()
        if label_alpha > 0.01:
            self._collapsed_label.show()
            self._apply_opacity(self._collapsed_label, label_alpha)
        else:
            self._collapsed_label.hide()
        if p >= 0.45:
            self._collapsed_label.hide()
        else:
            self._collapsed_label.show()
        self.update()

    def _anim_finished(self) -> None:
        if self._target == 0:
            self._content.hide()
            self._content.setGraphicsEffect(None)
            self._content_effect = None
            self._collapsed_label.show()
            self._collapsed_label.setGraphicsEffect(None)
            self._label_effect = None
        else:
            self._collapsed_label.hide()
            self._collapsed_label.setGraphicsEffect(None)
            self._label_effect = None
            self._content.show()
            self._content.setGraphicsEffect(None)
            self._content_effect = None

    def reposition(self) -> None:
        self._layout(self._progress)

    def mousePressEvent(self, event) -> None:
        if not self._expanded and event.button() == Qt.MouseButton.LeftButton:
            self.expand()
        super().mousePressEvent(event)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)
        glass = QLinearGradient(rect.topLeft(), rect.bottomRight())
        glass.setColorAt(0.0, QColor(255, 255, 255, 248))
        glass.setColorAt(0.6, QColor(245, 251, 255, 242))
        glass.setColorAt(1.0, QColor(224, 241, 255, 238))
        painter.fillPath(path, glass)
        painter.setPen(QPen(QColor(255, 255, 255, 235), 1.2))
        painter.drawPath(path)
        accent = QLinearGradient(rect.left() + 18, 0, rect.right() - 18, 0)
        if self._paint_live:
            accent.setColorAt(0.0, QColor(27, 154, 122, 0))
            accent.setColorAt(0.4, QColor(27, 180, 140, 180))
            accent.setColorAt(0.7, QColor(47, 128, 237, 140))
            accent.setColorAt(1.0, QColor(47, 128, 237, 0))
        else:
            accent.setColorAt(0.0, QColor(47, 128, 237, 0))
            accent.setColorAt(0.45, QColor(47, 128, 237, 115))
            accent.setColorAt(0.75, QColor(34, 199, 232, 100))
            accent.setColorAt(1.0, QColor(34, 199, 232, 0))
        painter.setPen(QPen(accent, 1.2))
        painter.drawLine(QPointF(rect.left() + 18, 1), QPointF(rect.right() - 18, 1))


class AIPage(QWidget):
    log = Signal(str, str)

    def __init__(self, device_provider, parent: QWidget | None = None):
        super().__init__(parent)
        self.device_provider = device_provider
        self.settings = QSettings("InkToolbox", "InkToolbox")
        self.providers = self._load_providers()
        self.selected_key = str(self.settings.value("ai/provider", "doubao"))
        if self.selected_key not in self.providers:
            self.selected_key = "doubao"
        self._fallback_vision: ProviderConfig | None = None
        self._fallback_vision_checked = False

        self._image_bytes = b""
        self._api_image_bytes = b""
        self._image_mime = "image/jpeg"
        self._preview_pixmap: QPixmap | None = None
        self._busy = False
        self._capture_worker: CaptureWorker | None = None
        self._analyze_worker: AnalyzeWorker | None = None
        self._live_worker: LiveWorker | None = None
        self._live_active = False
        self._live_count = 0
        self._live_interval = 2.0
        self._live_last_result = ""
        self._live_last_keywords = ""
        self._discovery_worker: DiscoveryWorker | None = None
        self._model_worker: ModelFetchWorker | None = None
        self._discovering = False
        self._pending_discover = False
        self._history: list[dict] = []
        self._history_path = data_dir() / "ai_history.jsonl"
        self._shots_dir = data_dir() / "ai_shots"
        self._shots_dir.mkdir(parents=True, exist_ok=True)

        self._build_ui()
        self._load_history()
        self._sync_provider_cards()
        self._update_provider_status()
        self.set_device(None)

        self.capsule = MorphCapsule(self)
        self.capsule.set_mode(self.selected_key)
        self.capsule.set_interval(self._live_interval)
        self.capsule.toggle_live.connect(self._toggle_live)
        self.capsule.mode_changed.connect(self._capsule_mode)
        self.capsule.interval_changed.connect(self._capsule_interval)
        self.capsule.show()
        self.capsule.raise_()
        QTimer.singleShot(80, self.capsule.reposition)
        QTimer.singleShot(900, self._auto_discover)

    # ------------------------------------------------------------------ settings
    def _load_providers(self) -> dict[str, ProviderConfig]:
        result: dict[str, ProviderConfig] = {}
        for key, default in PROVIDERS.items():
            base = str(self.settings.value(f"ai/{key}/base", default.base_url))
            model = str(self.settings.value(f"ai/{key}/model", default.model))
            vision = bool(
                self.settings.value(f"ai/{key}/vision", default.supports_vision, bool)
            )
            # Old local configs could leave vision=true on a text-only model
            # (for example deepseek-r1:7b). Trust the actual model name for
            # local endpoints so we do not send an image and get a 500.
            if is_local_url(base):
                vision = is_vision_model(model)
            result[key] = ProviderConfig(
                key=key,
                name=default.name,
                short=default.short,
                letter=default.letter,
                description=default.description,
                base_url=base,
                model=model,
                api_key=str(self.settings.value(f"ai/{key}/key", default.api_key)),
                supports_vision=vision,
                accent=default.accent,
            )
        return result

    def _save_provider(self, provider: ProviderConfig) -> None:
        self.settings.setValue(f"ai/{provider.key}/base", provider.base_url)
        self.settings.setValue(f"ai/{provider.key}/model", provider.model)
        self.settings.setValue(f"ai/{provider.key}/key", provider.api_key)
        self.settings.setValue(f"ai/{provider.key}/vision", provider.supports_vision)
        self.settings.setValue("ai/provider", self.selected_key)
        self.settings.sync()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        scroll.viewport().setAutoFillBackground(False)
        scroll.viewport().setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        outer.addWidget(scroll)

        content = QWidget()
        content.setObjectName("content")
        content.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        content.setStyleSheet("QWidget#content { background: transparent; }")
        content.setMinimumWidth(980)
        scroll.setWidget(content)

        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 18, 24, 22)
        layout.setSpacing(0)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(16)
        for column in range(12):
            grid.setColumnStretch(column, 1)

        hero = self._build_hero()
        screen = self._build_screen_card()
        result = self._build_result_card()
        search = self._build_search_card()
        history = self._build_history_card()
        grid.addWidget(hero, 0, 0, 1, 12)
        grid.addWidget(screen, 1, 0, 1, 7)
        grid.addWidget(result, 1, 7, 1, 5)
        grid.addWidget(search, 2, 0, 1, 5)
        grid.addWidget(history, 2, 5, 1, 7)
        grid.setRowMinimumHeight(0, 168)
        grid.setRowMinimumHeight(1, 420)
        grid.setRowMinimumHeight(2, 208)
        layout.addLayout(grid)

    def _build_hero(self) -> GlassCard:
        card = GlassCard(margins=(26, 18, 26, 18))
        card.setMinimumHeight(168)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(20)

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(4)
        eyebrow = QLabel("MULTIMODAL · SCREEN INTELLIGENCE")
        eyebrow.setObjectName("eyebrow")
        left.addWidget(eyebrow)
        left.addWidget(GradientLabel("屏幕识别", 23))
        subtitle = QLabel("实时帧识别 / 单帧识屏 / 检索。")
        subtitle.setObjectName("heroSubtitle")
        left.addWidget(subtitle)
        privacy = QLabel("截图只会发送到你选择的 API，本工具不上传其他数据。")
        privacy.setObjectName("aiPrivacy")
        left.addWidget(privacy)
        left.addStretch(1)
        row.addLayout(left, 1)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(7)
        cards = QHBoxLayout()
        cards.setContentsMargins(0, 0, 0, 0)
        cards.setSpacing(9)
        self.provider_group = QButtonGroup(self)
        self.provider_group.setExclusive(True)
        self.provider_cards: dict[str, ProviderCard] = {}
        for key in ("doubao", "deepseek"):
            provider = self.providers[key]
            provider_card = ProviderCard(provider)
            provider_card.setChecked(key == self.selected_key)
            provider_card.toggled.connect(
                lambda checked, k=key: self._on_provider_toggled(k, checked)
            )
            self.provider_group.addButton(provider_card)
            self.provider_cards[key] = provider_card
            cards.addWidget(provider_card)
        right.addLayout(cards)

        status_row = QHBoxLayout()
        status_row.setContentsMargins(0, 0, 0, 0)
        status_row.setSpacing(7)
        self.provider_status = QLabel("")
        self.provider_status.setObjectName("muted")
        self.provider_status.setMaximumWidth(150)
        status_row.addWidget(self.provider_status)
        status_row.addStretch(1)
        self.detect_btn = QPushButton("自动检测")
        self.detect_btn.setObjectName("compactButton")
        self.detect_btn.setIcon(svg_icon("refresh", "#2F80ED", 13))
        self.detect_btn.setIconSize(QSize(13, 13))
        self.detect_btn.setFixedHeight(30)
        self.detect_btn.setMinimumWidth(96)
        self.detect_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.detect_btn.setToolTip("扫描本机环境变量、配置文件和本地 AI 服务")
        self.detect_btn.clicked.connect(self._auto_discover)
        status_row.addWidget(self.detect_btn)

        self.settings_btn = QPushButton("API 设置")
        self.settings_btn.setObjectName("compactButton")
        self.settings_btn.setIcon(svg_icon("gear", "#2F80ED", 14))
        self.settings_btn.setIconSize(QSize(14, 14))
        self.settings_btn.setFixedHeight(30)
        self.settings_btn.setMinimumWidth(96)
        self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.settings_btn.setToolTip("配置当前选中的模型；切换卡片后可配置另一个")
        self.settings_btn.clicked.connect(self._open_settings)
        status_row.addWidget(self.settings_btn)
        right.addLayout(status_row)
        row.addLayout(right, 0)
        card.vbox.addLayout(row)
        return card

    def _build_screen_card(self) -> GlassCard:
        card = GlassCard("屏幕画面", "来自当前 USB 设备")
        card.setMinimumHeight(420)
        self.shot_tag = QLabel("未截取")
        self.shot_tag.setObjectName("muted")
        card.add_header_widget(self.shot_tag)

        self.preview_stack = QStackedWidget()
        self.preview = ImagePreview()
        self.preview_empty = EmptyState(
            "还没有截取屏幕",
            "点下方按钮截取当前手机画面。",
            icon_name="crop",
            compact=True,
        )
        self.preview_skeleton = SkeletonPanel("device")
        self.preview_stack.addWidget(self.preview_empty)
        self.preview_stack.addWidget(self.preview_skeleton)
        self.preview_stack.addWidget(self.preview)
        self.preview_stack.setCurrentWidget(self.preview_empty)
        card.vbox.addWidget(self.preview_stack, 1)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(8)
        self.capture_btn = QPushButton("截取屏幕")
        self.capture_btn.setObjectName("secondaryButton")
        self.capture_btn.setIcon(svg_icon("crop", "#2F80ED", 15))
        self.capture_btn.setIconSize(QSize(15, 15))
        self.capture_btn.setFixedHeight(36)
        self.capture_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.capture_btn.clicked.connect(self.capture)
        footer.addWidget(self.capture_btn)

        self.analyze_btn = QPushButton("单帧识别")
        self.analyze_btn.setObjectName("primaryButton")
        self.analyze_btn.setIcon(svg_icon("sparkle", "#FFFFFF", 15))
        self.analyze_btn.setIconSize(QSize(15, 15))
        self.analyze_btn.setFixedHeight(36)
        self.analyze_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.analyze_btn.clicked.connect(self.analyze)
        footer.addWidget(self.analyze_btn)
        footer.addStretch(1)
        self.shot_info = QLabel("")
        self.shot_info.setObjectName("muted")
        footer.addWidget(self.shot_info)
        card.vbox.addLayout(footer)
        return card

    def _build_result_card(self) -> GlassCard:
        card = GlassCard("识屏结果", "多模态模型输出")
        card.setMinimumHeight(420)
        self.result_tag = QLabel("等待")
        self.result_tag.setObjectName("muted")
        card.add_header_widget(self.result_tag)

        self.prompt_edit = QPlainTextEdit()
        self.prompt_edit.setObjectName("promptEdit")
        self.prompt_edit.setPlainText(DEFAULT_PROMPT)
        self.prompt_edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self.prompt_edit.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.prompt_edit.setFixedHeight(72)
        card.vbox.addWidget(self.prompt_edit)

        presets = QHBoxLayout()
        presets.setContentsMargins(0, 0, 0, 0)
        presets.setSpacing(5)
        for text, prompt in (
            ("识屏", DEFAULT_PROMPT),
            ("提取文字", OCR_PROMPT),
            ("解释界面", EXPLAIN_PROMPT),
        ):
            chip = QPushButton(text)
            chip.setObjectName("chip")
            chip.setFixedHeight(24)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.clicked.connect(lambda _=False, p=prompt: self.prompt_edit.setPlainText(p))
            presets.addWidget(chip)
        presets.addStretch(1)
        card.vbox.addLayout(presets)

        self.result_stack = QStackedWidget()
        self.result_empty = EmptyState(
            "等待识屏",
            "截屏后点单帧识别，结果会显示在这里。",
            icon_name="sparkle",
            compact=True,
        )
        self.result_skeleton = SkeletonPanel("log")
        self.result_view = QTextBrowser()
        self.result_view.setObjectName("aiResult")
        self.result_view.setOpenExternalLinks(True)
        self.result_stack.addWidget(self.result_empty)
        self.result_stack.addWidget(self.result_skeleton)
        self.result_stack.addWidget(self.result_view)
        self.result_stack.setCurrentWidget(self.result_empty)
        card.vbox.addWidget(self.result_stack, 1)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(4)
        footer.addStretch(1)
        copy_btn = QPushButton("复制结果")
        copy_btn.setObjectName("linkButton")
        copy_btn.clicked.connect(self._copy_result)
        footer.addWidget(copy_btn)
        clear_btn = QPushButton("清空")
        clear_btn.setObjectName("linkButton")
        clear_btn.clicked.connect(self._clear_result)
        footer.addWidget(clear_btn)
        card.vbox.addLayout(footer)
        return card

    def _build_search_card(self) -> GlassCard:
        card = GlassCard("检索", "用 AI 提取的关键词继续")
        card.setMinimumHeight(208)
        row = QHBoxLayout()
        row.setContentsMargins(0, 2, 0, 0)
        row.setSpacing(6)
        self.search_input = QLineEdit()
        self.search_input.setObjectName("aiSearch")
        self.search_input.setPlaceholderText("识别后自动填入关键词，也可以自己改")
        self.search_input.returnPressed.connect(self._web_search)
        self.search_input.textChanged.connect(self._update_buttons)
        row.addWidget(self.search_input, 1)
        self.search_btn = QPushButton("浏览器检索")
        self.search_btn.setObjectName("secondaryButton")
        self.search_btn.setFixedHeight(34)
        self.search_btn.setEnabled(False)
        self.search_btn.clicked.connect(self._web_search)
        row.addWidget(self.search_btn)
        card.vbox.addLayout(row)
        hint = QLabel("会在默认浏览器打开 Bing 搜索。AI 识屏结果里的“检索关键词”会自动填到上方。")
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        card.vbox.addWidget(hint)
        card.vbox.addStretch(1)
        return card

    def _build_history_card(self) -> GlassCard:
        card = GlassCard("最近识屏", "只保存在本机")
        card.setMinimumHeight(208)
        clear = QPushButton("清空记录")
        clear.setObjectName("linkButton")
        clear.clicked.connect(self._clear_history)
        card.add_header_widget(clear)

        self.history_filter = QLineEdit()
        self.history_filter.setObjectName("aiSearch")
        self.history_filter.setPlaceholderText("在识屏记录里检索...")
        self.history_filter.textChanged.connect(self._filter_history)
        card.vbox.addWidget(self.history_filter)

        self.history_stack = QStackedWidget()
        self.history_empty = EmptyState(
            "暂无识屏记录",
            "每次 AI 识屏的结果会保存在本机，可在这里检索。",
            icon_name="log",
            compact=True,
        )
        self.history_list = QListWidget()
        self.history_list.setObjectName("historyList")
        self.history_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.history_list.itemClicked.connect(self._open_history_item)
        self.history_stack.addWidget(self.history_empty)
        self.history_stack.addWidget(self.history_list)
        card.vbox.addWidget(self.history_stack, 1)
        return card

    # ------------------------------------------------------------------ provider
    def _on_provider_toggled(self, key: str, checked: bool) -> None:
        if not checked:
            return
        if self._live_active:
            self.stop_live()
        self.selected_key = key
        self.settings.setValue("ai/provider", key)
        self._update_provider_status()
        self._sync_provider_cards()
        if hasattr(self, "capsule"):
            self.capsule.set_mode(key)
            self.capsule.set_status("模式已切换 · 点开始继续")

    def _sync_provider_cards(self) -> None:
        for key, card in self.provider_cards.items():
            card.setConfigured(self.providers[key].ready)
            card.setChecked(key == self.selected_key)

    def best_vision_provider(self) -> ProviderConfig | None:
        """Selected / Doubao vision first, then any installed local vision model."""
        selected = self.providers.get(self.selected_key)
        if selected is not None and selected.ready and selected.supports_vision:
            return selected
        doubao = self.providers.get("doubao")
        if doubao is not None and doubao.ready and doubao.supports_vision:
            return doubao
        for provider in self.providers.values():
            if provider.ready and provider.supports_vision:
                return provider
        if self._fallback_vision_checked:
            return self._fallback_vision
        self._fallback_vision_checked = True
        found = find_local_vision_model()
        if found is None:
            return None
        base, model = found
        self._fallback_vision = ProviderConfig(
            key="localvision",
            name="本机视觉",
            short="本机视觉",
            letter="V",
            description="Ollama / 本机视觉模型",
            base_url=base,
            model=model,
            api_key="",
            supports_vision=True,
            accent="#18B486",
        )
        return self._fallback_vision

    def _update_provider_status(self) -> None:
        provider = self.providers[self.selected_key]
        doubao = self.providers["doubao"]
        if not provider.ready:
            self.provider_status.setText(f"{provider.name} · 未配置 API")
            self.provider_status.setStyleSheet("color:#A56A16; font-size:11px;")
        elif not provider.supports_vision and (not doubao.ready or not doubao.supports_vision):
            self.provider_status.setText("DeepSeek 是文本模型，需先配置豆包识屏")
            self.provider_status.setStyleSheet("color:#A56A16; font-size:11px;")
        elif not provider.supports_vision:
            self.provider_status.setText(f"{provider.name} 分析 · 豆包识屏")
            self.provider_status.setStyleSheet("color:#1B8F78; font-size:11px;")
        else:
            self.provider_status.setText(f"{provider.name} · {provider.model}")
            self.provider_status.setStyleSheet("color:#1B8F78; font-size:11px;")
        self._update_buttons()

    def _open_settings(self) -> None:
        provider = self.providers[self.selected_key]
        dialog = SettingsDialog(provider, self)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.saved:
            self.providers[self.selected_key] = dialog.saved
            self._save_provider(dialog.saved)
            self._sync_provider_cards()
            self._update_provider_status()
            self.log.emit(f"AI 接口已更新：{dialog.saved.name} / {dialog.saved.model}", "muted")

    def _auto_discover(self) -> None:
        if self._discovering:
            self._pending_discover = True
            return
        self._discovering = True
        self.detect_btn.setEnabled(False)
        self.detect_btn.setText("检测中...")
        worker = DiscoveryWorker(self)
        self._discovery_worker = worker
        worker.done.connect(self._discovery_done)
        worker.failed.connect(self._discovery_failed)
        worker.finished.connect(lambda w=worker: self._discovery_finished(w))
        worker.start()

    def _discovery_done(self, found: dict) -> None:
        applied: list[str] = []
        applied_keys: list[str] = []
        sources: list[str] = []
        for key, data in (found or {}).items():
            if key not in self.providers or not isinstance(data, FoundConfig):
                continue
            if not data.api_key and not is_local_url(data.base_url):
                continue
            provider = self.providers[key]
            if provider.api_key:
                sources.append(f"{provider.name} 已手动配置")
                continue
            changed = False
            if data.api_key:
                provider.api_key = data.api_key
                changed = True
            if data.base_url:
                provider.base_url = data.base_url
                changed = True
            if data.model:
                provider.model = data.model
                changed = True
            if is_local_url(provider.base_url):
                provider.supports_vision = is_vision_model(provider.model)
            if changed:
                self._save_provider(provider)
                applied.append(provider.name)
                applied_keys.append(key)
                sources.append(f"{provider.name} ← {data.source}")
        self._sync_provider_cards()
        self._update_provider_status()
        self.detect_btn.setText("重新检测")
        self.detect_btn.setEnabled(True)
        self._discovering = False
        self.detect_btn.setToolTip("\n".join(sources) if sources else "未发现可用的本机 API 配置")
        if applied:
            self.log.emit(f"自动检测：已配置 {'、'.join(applied)}（来自本机环境/配置文件）。", "muted")
        elif sources:
            self.log.emit("自动检测：" + "；".join(sources), "muted")
        else:
            self.log.emit("自动检测：未发现本机 DeepSeek / 豆包配置，可手动填写 API。", "muted")
        if applied_keys:
            self._auto_fetch_models(applied_keys)
        self._queue_pending_discover()

    def _auto_fetch_models(self, keys: list[str]) -> None:
        if not keys:
            return
        providers = [(key, self.providers[key]) for key in keys if key in self.providers]
        if not providers:
            return
        self.detect_btn.setEnabled(False)
        self.detect_btn.setText("获取模型...")
        self.model_worker = ModelFetchWorker(providers, self)
        self._model_worker = self.model_worker
        model_worker = self.model_worker
        model_worker.done.connect(self._model_fetch_done)
        model_worker.failed.connect(self._model_fetch_failed)
        model_worker.finished.connect(lambda w=model_worker: self._model_fetch_finished(w))
        model_worker.start()

    def _model_fetch_done(self, models: dict) -> None:
        updated = []
        for key, model in (models or {}).items():
            if key in self.providers and self.providers[key].model != model:
                provider = self.providers[key]
                provider.model = model
                if is_local_url(provider.base_url):
                    provider.supports_vision = is_vision_model(provider.model)
                self._save_provider(provider)
                updated.append(provider.name)
            elif key in self.providers:
                provider = self.providers[key]
                if is_local_url(provider.base_url):
                    vision = is_vision_model(provider.model)
                    if provider.supports_vision != vision:
                        provider.supports_vision = vision
                        self._save_provider(provider)
                        updated.append(provider.name)
        self._sync_provider_cards()
        self._update_provider_status()
        self.detect_btn.setText("重新检测")
        self.detect_btn.setEnabled(True)
        if updated:
            self.log.emit(f"自动配置模型：{'、'.join(updated)} 已从 /models 选择可用模型。", "muted")

    def _model_fetch_failed(self, message: str) -> None:
        self.detect_btn.setText("重新检测")
        self.detect_btn.setEnabled(True)
        self.log.emit(f"自动获取模型失败：{message}", "warn")

    def _model_fetch_finished(self, worker: ModelFetchWorker) -> None:
        if self._model_worker is worker:
            self._model_worker = None
        self.detect_btn.setText("重新检测")
        self.detect_btn.setEnabled(True)

    def _discovery_failed(self, message: str) -> None:
        self._discovering = False
        self.detect_btn.setText("重新检测")
        self.detect_btn.setEnabled(True)
        self.log.emit(f"自动检测失败：{message}", "warn")
        self._queue_pending_discover()

    def _discovery_finished(self, worker: DiscoveryWorker) -> None:
        if self._discovery_worker is worker:
            self._discovery_worker = None
        if self._discovering:
            self._discovering = False
            self.detect_btn.setText("重新检测")
            self.detect_btn.setEnabled(True)

    def _queue_pending_discover(self) -> None:
        if not self._pending_discover:
            return
        self._pending_discover = False
        QTimer.singleShot(120, self._auto_discover)

    def _capsule_mode(self, key: str) -> None:
        card = self.provider_cards.get(key)
        if card is not None:
            card.click()

    def _capsule_interval(self, seconds: float) -> None:
        was_live = self._live_active
        if was_live:
            self.stop_live()
        self._live_interval = max(1.0, float(seconds))
        self.capsule.set_interval(self._live_interval)
        if was_live:
            self.capsule.set_status("采样已改为 %d 秒 · 点开始继续" % int(self._live_interval))

    # ------------------------------------------------------------------ capture
    def set_device(self, device: Device | None) -> None:
        online = bool(device and device.online)
        self.capture_btn.setEnabled(online and not self._busy)
        if online:
            self.capture_btn.setText("截取屏幕")
            self.capture_btn.setToolTip(f"{device.display_name} · {device.serial}")
        else:
            self.capture_btn.setText("连接设备后可截屏")
        self._update_buttons()

    def on_shown(self) -> None:
        self.set_device(self.device_provider())
        self.capsule.reposition()

    def _toggle_live(self) -> None:
        if self._live_active:
            self.stop_live()
        else:
            self.start_live()

    def start_live(self) -> None:
        if self._live_active:
            return
        if self._live_worker is not None:
            self.capsule.set_status("上一轮正在停止，请稍等…")
            return
        device = self.device_provider()
        if not device or not device.online:
            self.log.emit("AI 实时识屏：没有已授权的 USB 设备。", "warn")
            self.capsule.set_status("没有已连接设备")
            return
        selected = self.providers[self.selected_key]
        if not selected.ready:
            self.capsule.set_status(f"{selected.name} 未配置 API")
            self._open_settings()
            return
        doubao = self.providers["doubao"]
        vision: ProviderConfig | None = None
        if not selected.supports_vision:
            if not doubao.ready or not doubao.supports_vision:
                self.capsule.set_status("DeepSeek 模式需要先配置豆包")
                self._show_error("DeepSeek 官方接口是文本模型，实时识屏需要先配置豆包视觉模型。")
                self.selected_key = "doubao"
                self._sync_provider_cards()
                self._update_provider_status()
                self._open_settings()
                return
            vision = doubao

        worker = LiveWorker(
            device.serial,
            selected,
            vision,
            self._live_interval,
            self,
        )
        self._live_worker = worker
        self._live_active = True
        self._live_count = 0
        self._live_last_result = ""
        self._live_last_keywords = ""
        worker.frame.connect(self._live_frame)
        worker.stage.connect(self._live_stage)
        worker.result.connect(self._live_result)
        worker.failed.connect(self._live_failed)
        worker.finished.connect(lambda w=worker: self._live_finished(w))
        self.capsule.clear_results()
        self.capsule.set_live(True, 0)
        self.capsule.set_status("监听中 · 等待画面变化")
        self.capsule.set_interval(self._live_interval)
        self.result_tag.setText("实时")
        self.log.emit(
            f"AI 实时识屏已开启：{selected.name} · 每 {int(self._live_interval)} 秒检查变化帧。",
            "muted",
        )
        worker.start()

    def stop_live(self, save: bool = True) -> None:
        if not self._live_active and self._live_worker is None:
            return
        self._live_active = False
        worker = self._live_worker
        if worker is not None:
            worker.request_stop()
        if save and self._live_count and self._live_last_result:
            self._save_history(self._live_last_result, self._live_last_keywords)
        self.capsule.set_live(False, self._live_count)
        self.capsule.set_status("已停止" if not worker else "正在停止...")
        if self._live_count:
            self.log.emit(f"AI 实时识屏已停止，共识别 {self._live_count} 帧。", "muted")

    def _live_frame(self, png: bytes, api_bytes: bytes, mime: str) -> None:
        self._image_bytes = png
        self._api_image_bytes = api_bytes
        self._image_mime = mime
        image = QImage.fromData(png)
        if not image.isNull():
            pixmap = QPixmap.fromImage(image)
            self._preview_pixmap = pixmap
            self.preview.set_image(pixmap)
            self.preview_stack.setCurrentWidget(self.preview)
            self.shot_tag.setText("实时帧")
            self.shot_info.setText(f"{image.width()} × {image.height()} · {time.strftime('%H:%M:%S')}")
        self._update_buttons()

    def _live_stage(self, text: str) -> None:
        self.capsule.set_status(text)
        self.result_tag.setText("实时")

    def _live_result(self, result: str) -> None:
        if not self._live_active:
            return
        self._live_count += 1
        self._live_last_result = result
        keywords = self._extract_keywords(result)
        self._live_last_keywords = keywords
        self.capsule.append_result(result)
        self.capsule.set_live(True, self._live_count)
        self._show_result(result)
        self.result_tag.setText("实时")
        if keywords:
            self.search_input.setText(keywords)
            self.search_btn.setEnabled(True)

    def _live_failed(self, message: str) -> None:
        self.capsule.append_result("识别失败：" + message)
        self.capsule.set_status("识别失败 · 继续监听")
        self.log.emit(f"AI 实时识屏失败：{message}", "warn")

    def _live_finished(self, worker: LiveWorker) -> None:
        if self._live_worker is worker:
            self._live_worker = None
        self._live_active = False
        self.capsule.set_live(False, self._live_count)
        self.capsule.set_status(f"已停止 · 共 {self._live_count} 帧" if self._live_count else "已暂停")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "capsule"):
            self.capsule.reposition()

    def hideEvent(self, event) -> None:
        self.stop_live()
        super().hideEvent(event)

    def capture(self) -> None:
        if self._busy:
            return
        device = self.device_provider()
        if not device or not device.online:
            self.log.emit("AI 识屏：没有已授权的 USB 设备。", "warn")
            return
        self._busy = True
        self._update_buttons()
        self.shot_tag.setText("截取中...")
        self.preview_stack.setCurrentWidget(self.preview_skeleton)
        worker = CaptureWorker(device.serial, self)
        self._capture_worker = worker
        worker.done.connect(self._capture_done)
        worker.failed.connect(self._capture_failed)
        worker.finished.connect(lambda w=worker: self._clear_worker("capture", w))
        worker.start()

    def _capture_done(self, data: bytes) -> None:
        self._busy = False
        self._image_bytes = data
        image = QImage.fromData(data)
        if image.isNull():
            self._capture_failed("截屏图片无法解析")
            return
        pixmap = QPixmap.fromImage(image)
        self._preview_pixmap = pixmap
        self.preview.set_image(pixmap)
        self.preview_stack.setCurrentWidget(self.preview)
        self.shot_tag.setText("已截取")
        self.shot_info.setText(f"{image.width()} × {image.height()} · {time.strftime('%H:%M:%S')}")
        self._make_api_image(image)
        self._update_buttons()
        self.log.emit(f"AI 识屏：已截取 {image.width()}×{image.height()} 屏幕。", "muted")

    def _capture_failed(self, message: str) -> None:
        self._busy = False
        self.preview_stack.setCurrentWidget(self.preview_empty)
        self.shot_tag.setText("截取失败")
        self._update_buttons()
        self.log.emit(f"AI 识屏截屏失败：{message}", "error")

    def _make_api_image(self, image: QImage) -> None:
        scaled = image
        if image.width() > 1280 or image.height() > 1280:
            scaled = image.scaled(
                1280,
                1280,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if scaled.save(buffer, "JPEG", 86):
            self._api_image_bytes = bytes(buffer.data())
            self._image_mime = "image/jpeg"
        else:
            self._api_image_bytes = self._image_bytes
            self._image_mime = "image/png"
        buffer.close()

    # ------------------------------------------------------------------ analyze
    def analyze(self) -> None:
        if self._busy:
            return
        if not self._api_image_bytes:
            self.log.emit("AI 识屏：请先截取屏幕。", "warn")
            return
        selected = self.providers[self.selected_key]
        if not selected.ready:
            self._open_settings()
            return
        doubao = self.providers["doubao"]
        vision: ProviderConfig | None = None
        if not selected.supports_vision:
            if not doubao.ready or not doubao.supports_vision:
                self._show_error("DeepSeek 官方接口是文本模型，识屏需要先配置豆包视觉模型。")
                self.selected_key = "doubao"
                self._sync_provider_cards()
                self._update_provider_status()
                self._open_settings()
                return
            vision = doubao

        self._busy = True
        self._update_buttons()
        self.result_tag.setText("识屏中...")
        self.result_stack.setCurrentWidget(self.result_skeleton)
        worker = AnalyzeWorker(
            self._api_image_bytes,
            self._image_mime,
            self.prompt_edit.toPlainText().strip() or DEFAULT_PROMPT,
            selected,
            vision,
            self,
        )
        self._analyze_worker = worker
        worker.stage.connect(self._on_stage)
        worker.done.connect(self._analyze_done)
        worker.failed.connect(self._analyze_failed)
        worker.finished.connect(lambda w=worker: self._clear_worker("analyze", w))
        worker.start()

    def _on_stage(self, text: str) -> None:
        self.result_tag.setText(text)
        self.log.emit(f"AI 识屏：{text}", "muted")

    def _analyze_done(self, result: str) -> None:
        self._busy = False
        self._update_buttons()
        self.result_tag.setText("完成")
        self._show_result(result)
        keywords = self._extract_keywords(result)
        self.search_input.setText(keywords)
        self.search_btn.setEnabled(bool(keywords))
        self._save_history(result, keywords)
        self.log.emit("AI 识屏：分析完成。", "muted")

    def _analyze_failed(self, message: str) -> None:
        self._busy = False
        self._update_buttons()
        self.result_tag.setText("失败")
        self._show_error(message)
        self.log.emit(f"AI 识屏失败：{message}", "error")

    def _update_buttons(self) -> None:
        has_image = bool(self._api_image_bytes)
        self.capture_btn.setEnabled(
            bool(self.device_provider() and self.device_provider().online) and not self._busy
        )
        self.analyze_btn.setEnabled(has_image and not self._busy)
        self.search_btn.setEnabled(bool(self.search_input.text().strip()))

    def _show_result(self, text: str) -> None:
        try:
            self.result_view.setMarkdown(text)
        except Exception:
            self.result_view.setPlainText(text)
        self.result_stack.setCurrentWidget(self.result_view)

    def _show_error(self, message: str) -> None:
        self.result_view.setHtml(
            f'<p style="color:#C45353; font-weight:bold;">识屏失败</p>'
            f'<p style="color:#31566D;">{html.escape(message)}</p>'
        )
        self.result_stack.setCurrentWidget(self.result_view)

    def _copy_result(self) -> None:
        text = self.result_view.toPlainText().strip()
        if text:
            from PySide6.QtWidgets import QApplication

            QApplication.clipboard().setText(text)

    def _clear_result(self) -> None:
        self.result_view.clear()
        self.result_stack.setCurrentWidget(self.result_empty)
        self.result_tag.setText("等待")

    # ------------------------------------------------------------------ search & history
    def _extract_keywords(self, text: str) -> str:
        match = re.search(r"检索关键词\s*[：:]\s*(.+)", text, re.IGNORECASE)
        if not match:
            return ""
        keywords = match.group(1).strip().strip("`")
        keywords = re.sub(r"[*#]+", "", keywords)
        return keywords[:80]

    def _web_search(self) -> None:
        query = self.search_input.text().strip()
        if not query:
            return
        url = "https://www.bing.com/search?q=" + urllib.parse.quote(query)
        QDesktopServices.openUrl(QUrl(url))

    def _load_history(self) -> None:
        if not self._history_path.exists():
            self._history = []
            self._refresh_history()
            return
        records = []
        try:
            for line in self._history_path.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
        except OSError:
            records = []
        self._history = records[-300:]
        self._refresh_history()

    def _save_history(self, result: str, keywords: str) -> None:
        shot_path = ""
        if self._api_image_bytes:
            try:
                path = self._shots_dir / f"{datetime.now():%Y%m%d_%H%M%S_%f}.jpg"
                path.write_bytes(self._api_image_bytes)
                shot_path = str(path)
            except OSError:
                shot_path = ""
        record = {
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "provider": self.selected_key,
            "model": self.providers[self.selected_key].model,
            "prompt": self.prompt_edit.toPlainText().strip()[:300],
            "result": result,
            "keywords": keywords,
            "shot": shot_path,
        }
        self._history.append(record)
        self._history = self._history[-300:]
        try:
            with self._history_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            pass
        self._refresh_history()

    def _refresh_history(self) -> None:
        query = self.history_filter.text().strip().lower()
        self.history_list.clear()
        shown = 0
        for record in reversed(self._history):
            haystack = f"{record.get('result','')} {record.get('keywords','')} {record.get('prompt','')}".lower()
            if query and query not in haystack:
                continue
            provider = self.providers.get(record.get("provider", ""), self.providers["doubao"]).short
            title = str(record.get("result", "")).strip().splitlines()[0] if record.get("result") else "识屏记录"
            title = re.sub(r"[#*`]", "", title)[:48]
            when = str(record.get("time", ""))[5:16]
            item = QListWidgetItem(f"{when}  ·  {provider}  ·  {title}")
            item.setData(Qt.ItemDataRole.UserRole, record)
            self.history_list.addItem(item)
            shown += 1
        if shown:
            self.history_stack.setCurrentWidget(self.history_list)
        else:
            self.history_empty.set_content(
                "没有匹配记录" if query else "暂无识屏记录",
                "换个关键词试试。" if query else "每次 AI 识屏的结果会保存在本机，可在这里检索。",
                icon_name="log",
            )
            self.history_stack.setCurrentWidget(self.history_empty)

    def _filter_history(self, _text: str) -> None:
        self._refresh_history()

    def _open_history_item(self, item: QListWidgetItem) -> None:
        record = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(record, dict):
            return
        self._show_result(str(record.get("result", "")))
        self.result_tag.setText("历史记录")
        keywords = str(record.get("keywords", ""))
        self.search_input.setText(keywords)
        self.search_btn.setEnabled(bool(keywords))
        shot = str(record.get("shot", ""))
        if shot and Path(shot).exists():
            pixmap = QPixmap(shot)
            if not pixmap.isNull():
                self._preview_pixmap = pixmap
                self.preview.set_image(pixmap)
                self.preview_stack.setCurrentWidget(self.preview)
                try:
                    self._api_image_bytes = Path(shot).read_bytes()
                    self._image_bytes = self._api_image_bytes
                    self._image_mime = "image/jpeg"
                except OSError:
                    pass
                self.shot_tag.setText("历史截图")
                self.shot_info.setText(f"历史记录 · {record.get('time','')}")
        self._update_buttons()

    def _clear_history(self) -> None:
        try:
            if self._history_path.exists():
                self._history_path.unlink()
        except OSError:
            pass
        self._history = []
        self._refresh_history()

    def _clear_worker(self, kind: str, worker) -> None:
        if kind == "capture" and self._capture_worker is worker:
            self._capture_worker = None
        elif kind == "analyze" and self._analyze_worker is worker:
            self._analyze_worker = None

    def shutdown(self) -> None:
        self.stop_live()
        if self._live_worker is not None:
            self._live_worker.stop()
        for worker in (self._capture_worker, self._analyze_worker, self._discovery_worker, self._model_worker):
            if worker and worker.isRunning():
                worker.terminate()
                worker.wait(1000)
