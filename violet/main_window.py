"""ShuiMoNT main window: gradient-blue dashboard for USB screen mirroring."""

from __future__ import annotations

import ctypes
import html
import os
import subprocess
import sys
import threading
import time
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (
    QEasingCurve,
    QObject,
    QPoint,
    QParallelAnimationGroup,
    QPropertyAnimation,
    QRunnable,
    QSequentialAnimationGroup,
    QSettings,
    QSize,
    Qt,
    QThread,
    QThreadPool,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QImage, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QFrame,
    QGraphicsOpacityEffect,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import __version__
from .changelog import CHANGELOG_HTML
from .debug_log import DebugLogger
from .ai_hub import AIHubPage
from .ai_page import AIPage
from .local_models_page import LocalModelsPage
from .quiz_page import QuizPage
from .backend import (
    ADB_PATH,
    SCRCPY_PATH,
    AdbError,
    Device,
    DeviceInfo,
    MirrorOptions,
    ScrcpyController,
    build_title,
    compute_max_size,
    data_dir,
    list_devices,
    pictures_dir,
    quote_command,
    resource_path,
    run_adb,
    scrcpy_command,
    window_rect,
)
from .icons import svg_icon
from .theme import QSS
from .widgets import (
    ActionTile,
    DevicePanel,
    EmptyState,
    GlassCard,
    CreditsDialog,
    GlassTextDialog,
    GlowButton,
    GradientLabel,
    LiquidBackground,
    LogCard,
    NavButton,
    NoticeMorph,
    SegmentedControl,
    SwitchRow,
    TopBar,
    VirtualKeyBar,
)


# --------------------------------------------------------------------------- workers
class DeviceMonitor(QThread):
    found = Signal(object)
    failed = Signal(str)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._stop = threading.Event()
        self._last_key: list[tuple[str, str, str]] | None = None
        self._last_error = ""

    def run(self) -> None:
        while not self._stop.is_set():
            try:
                devices = list_devices()
                key = [(d.serial, d.state, d.model) for d in devices]
                if key != self._last_key:
                    self._last_key = key
                    self.found.emit(devices)
                self._last_error = ""
            except Exception as exc:  # noqa: BLE001
                message = str(exc)
                if message != self._last_error:
                    self._last_error = message
                    self.failed.emit(message)
            self._stop.wait(2.4)

    def stop(self) -> None:
        self._stop.set()
        if not self.wait(2600):
            self.terminate()
            self.wait(1200)


class InfoWorker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, serial: str, needed: set[str], parent: QObject | None = None):
        super().__init__(parent)
        self.serial = serial
        self.needed = needed

    def run(self) -> None:
        try:
            self.done.emit(DeviceInfo.fetch(self.serial, self.needed))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class TaskSignals(QObject):
    ok = Signal(object)
    fail = Signal(str)


class FnTask(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn = fn
        self.signals = TaskSignals()
        self.setAutoDelete(False)

    def run(self) -> None:
        try:
            self.signals.ok.emit(self.fn())
        except Exception as exc:  # noqa: BLE001
            self.signals.fail.emit(str(exc) or exc.__class__.__name__)


# --------------------------------------------------------------------------- window
class MainWindow(QMainWindow):
    TITLE_FIELDS = [
        ("device_name", "设备名称"),
        ("slot", "启动槽位"),
        ("android", "安卓版本"),
        ("serial", "设备序列号"),
        ("codename", "设备代号"),
        ("build", "版本信息"),
        ("unlock", "解锁状态"),
        ("battery_temp", "电池温度"),
        ("battery_level", "电量"),
        ("storage", "存储空间"),
    ]

    def __init__(self):
        super().__init__()
        self.setWindowTitle("ShuiMoNT · 水墨NT")
        icon_path = resource_path("assets/app.ico")
        self.setWindowIcon(QIcon(str(icon_path)) if icon_path.exists() else svg_icon("phone", "#2F80ED", 64))
        self.setMinimumSize(1240, 800)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Window
            | Qt.WindowType.WindowSystemMenuHint
            | Qt.WindowType.WindowMinMaxButtonsHint
        )
        self.setStyleSheet(QSS)

        self.settings = QSettings("InkToolbox", "InkToolbox")
        self.devices: list[Device] = []
        self.current_device: Device | None = None
        self.last_info: DeviceInfo | None = None
        self._starting = False
        self._closing = False
        self._cleanup_spawned = False
        self._headless = False
        self._loading = True
        self._last_device_serial = ""
        self._auto_started_serial = ""
        self._manual_stop_serial = ""
        self._last_status_key = ""
        self._auto_enabled = False
        self._virtual_keys = True
        self._tasks: set[FnTask] = set()
        self._workers: list[QThread] = []
        self._log_file = data_dir() / "logs" / f"app-{datetime.now():%Y%m%d}.log"
        self._log_file.parent.mkdir(parents=True, exist_ok=True)

        self.controller = ScrcpyController(self)
        self.controller.log.connect(self.append_log)
        self.controller.state_changed.connect(self._on_mirror_state)
        self.controller.started.connect(self._on_scrcpy_started)
        self.controller.finished.connect(self._on_scrcpy_finished)

        self._build_ui()
        self.notice = NoticeMorph(self)
        self.top_bar.notice_clicked.connect(self._open_notice)
        self.notice.closed.connect(self._notice_closed)
        self._notice_auto_shown = False
        self._detail_dialog = None
        self._detail_button = None
        self.debug_log = DebugLogger()
        self._startup_reveal_active = False
        self._startup_cards: list[tuple[QWidget, QGraphicsOpacityEffect, QPoint]] = []
        self._startup_animations: list = []
        self._load_settings()
        self._loading = False
        self._restore_geometry()

        self.monitor = DeviceMonitor(self)
        self.monitor.found.connect(self._on_devices)
        self.monitor.failed.connect(self._on_monitor_error)
        self.monitor.start()

        QTimer.singleShot(300, self._initial_checks)
        QTimer.singleShot(500, self._update_buttons)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        surface = LiquidBackground()
        surface.setObjectName("surface")
        self.setCentralWidget(surface)
        root = QHBoxLayout(surface)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_sidebar())

        right = QWidget()
        right.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)
        self.top_bar = TopBar(self)
        right_layout.addWidget(self.top_bar)

        self.page_stack = QStackedWidget()
        self.page_stack.setStyleSheet("QStackedWidget { background: transparent; }")
        self.dashboard = self._build_scroll()
        self.ai_page = AIPage(device_provider=lambda: self.current_device)
        self.ai_page.log.connect(self.append_log)
        self.quiz_page = QuizPage(lambda: self.current_device, self.ai_page)
        self.quiz_page.log.connect(self.append_log)
        self.ai_hub = AIHubPage(self.ai_page, self.quiz_page)
        self.local_models_page = LocalModelsPage()
        self.local_models_page.log.connect(self.append_log)
        self.local_models_page.configured.connect(
            self._on_local_models_configured
        )
        self.page_stack.addWidget(self.dashboard)
        self.page_stack.addWidget(self.ai_hub)
        self.page_stack.addWidget(self.local_models_page)
        right_layout.addWidget(self.page_stack, 1)
        root.addWidget(right, 1)

        self.virtual_bar = VirtualKeyBar()
        self.virtual_bar.key_pressed.connect(self._virtual_key)
        self._setup_shortcuts()

    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        sidebar.setFixedWidth(218)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 20, 14, 16)
        layout.setSpacing(4)

        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(4, 0, 0, 0)
        brand_row.setSpacing(10)
        from .widgets import LogoMark

        brand_row.addWidget(LogoMark())
        brand_text = QVBoxLayout()
        brand_text.setContentsMargins(0, 0, 0, 0)
        brand_text.setSpacing(0)
        name = QLabel("ShuiMoNT")
        name.setObjectName("brandName")
        latin = QLabel("水墨NT")
        latin.setObjectName("brandLatin")
        brand_text.addWidget(name)
        brand_text.addWidget(latin)
        brand_row.addLayout(brand_text)
        brand_row.addStretch(1)
        layout.addLayout(brand_row)
        layout.addSpacing(28)

        layout.addWidget(self._section_label("工作区"))
        self.nav_cast = NavButton("投屏工作台", "cast", checkable=True)
        self.nav_cast.setChecked(True)
        self.nav_cast.clicked.connect(self._show_dashboard)
        layout.addWidget(self.nav_cast)

        layout.addSpacing(22)
        layout.addWidget(self._section_label("智能"))
        self.nav_ai = NavButton("AI识别", "sparkle", checkable=True)
        self.nav_ai.clicked.connect(self._show_ai_hub)
        layout.addWidget(self.nav_ai)
        self.nav_local = NavButton("本地模型管理", "disc", checkable=True)
        self.nav_local.clicked.connect(self._show_local_models)
        layout.addWidget(self.nav_local)
        self.nav_group = QButtonGroup(self)
        self.nav_group.setExclusive(True)
        self.nav_group.addButton(self.nav_cast)
        self.nav_group.addButton(self.nav_ai)
        self.nav_group.addButton(self.nav_local)

        layout.addSpacing(22)
        layout.addWidget(self._section_label("支持"))
        help_btn = NavButton("使用说明", "info")
        help_btn.clicked.connect(lambda: self._show_help(help_btn))
        layout.addWidget(help_btn)
        changelog_btn = NavButton("更新公告", "refresh")
        changelog_btn.clicked.connect(lambda: self._show_changelog(changelog_btn))
        layout.addWidget(changelog_btn)
        credits_btn = NavButton("创作名单", "sparkle")
        credits_btn.clicked.connect(lambda: self._show_credits(credits_btn))
        layout.addWidget(credits_btn)
        about_btn = NavButton("关于 ShuiMoNT", "drop")
        about_btn.clicked.connect(lambda: self._show_about(about_btn))
        layout.addWidget(about_btn)

        layout.addStretch(1)
        self.debug_check = QCheckBox("调试模式")
        self.debug_check.setToolTip(
            "启用后在桌面生成 ShuiMoNT——*.log 调试日志"
        )
        self.debug_check.setStyleSheet(
            "QCheckBox { color:#7B98AB; font-size:10px; padding-left:4px; }"
        )
        self.debug_check.toggled.connect(self._toggle_debug)
        layout.addWidget(self.debug_check)
        layout.addSpacing(4)
        layout.addWidget(self._build_side_status())
        layout.addSpacing(6)
        version = QLabel(f"v{__version__}  ·  Powered by DeepSeek")
        version.setStyleSheet("color:#91A9BA; font-size:10px; padding-left:6px;")
        layout.addWidget(version)
        feedback = QLabel("反馈：3301873699@qq.com")
        feedback.setStyleSheet("color:#91A9BA; font-size:9px; padding-left:6px;")
        layout.addWidget(feedback)
        return sidebar

    def _build_side_status(self) -> QFrame:
        frame = QFrame()
        frame.setObjectName("sideStatus")
        frame.setStyleSheet(
            "QFrame#sideStatus { background: rgba(255,255,255,0.36); "
            "border:1px solid rgba(255,255,255,0.60); border-radius:14px; }"
        )
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(11, 9, 10, 9)
        layout.setSpacing(8)
        self.side_dot = QLabel()
        self.side_dot.setFixedSize(8, 8)
        self.side_dot.setStyleSheet("background:#B7CBD8; border-radius:4px;")
        layout.addWidget(self.side_dot)
        texts = QVBoxLayout()
        texts.setContentsMargins(0, 0, 0, 0)
        texts.setSpacing(0)
        title = QLabel("USB 调试")
        title.setStyleSheet("color:#355C75; font-size:10px; font-weight:bold;")
        self.side_status = QLabel("等待设备")
        self.side_status.setStyleSheet("color:#8AA4B5; font-size:10px;")
        texts.addWidget(title)
        texts.addWidget(self.side_status)
        layout.addLayout(texts, 1)
        return frame

    @staticmethod
    def _section_label(text: str) -> QLabel:
        label = QLabel(text.upper())
        label.setObjectName("sectionLabel")
        return label

    def _build_scroll(self) -> QScrollArea:
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.viewport().setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        content = QWidget()
        content.setObjectName("content")
        content.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        content.setStyleSheet("QWidget#content { background: transparent; }")
        content.setMinimumWidth(980)
        self.scroll.setWidget(content)

        outer = QVBoxLayout(content)
        outer.setContentsMargins(24, 18, 24, 22)
        outer.setSpacing(0)

        grid = QGridLayout()
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(16)
        grid.setVerticalSpacing(16)
        for column in range(12):
            grid.setColumnStretch(column, 1)

        self.hero_card = self._build_hero()
        self.screen_card = self._build_screen_card()
        self.key_card = self._build_key_card()
        self.volume_card = self._build_volume_card()
        self.params_card = self._build_params_card()
        self.options_card = self._build_options_card()
        self.size_card = self._build_size_card()
        self.title_card = self._build_title_card()
        self.log_card = LogCard()
        self.log_card.setMinimumHeight(270)

        grid.addWidget(self.hero_card, 0, 0, 1, 12)
        grid.addWidget(self.screen_card, 1, 0, 1, 4)
        grid.addWidget(self.key_card, 1, 4, 1, 4)
        grid.addWidget(self.volume_card, 1, 8, 1, 4)
        grid.addWidget(self.params_card, 2, 0, 1, 6)
        grid.addWidget(self.options_card, 2, 6, 1, 3)
        grid.addWidget(self.size_card, 2, 9, 1, 3)
        grid.addWidget(self.title_card, 3, 0, 1, 7)
        grid.addWidget(self.log_card, 3, 7, 1, 5)
        grid.setRowMinimumHeight(0, 228)
        grid.setRowMinimumHeight(1, 158)
        grid.setRowMinimumHeight(2, 204)
        grid.setRowMinimumHeight(3, 270)
        outer.addLayout(grid)
        return self.scroll

    def _build_hero(self) -> GlassCard:
        card = GlassCard(margins=(26, 19, 26, 19))
        card.setMinimumHeight(228)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(22)

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(6)
        eyebrow = QLabel("SHUIMONT · USB MIRROR")
        eyebrow.setObjectName("eyebrow")
        left.addWidget(eyebrow)
        self.hero_title = GradientLabel("USB 投屏工作台", 23)
        left.addWidget(self.hero_title)
        subtitle = QLabel("把手机画面，安静地放进电脑里。")
        subtitle.setObjectName("heroSubtitle")
        left.addWidget(subtitle)

        tags = QHBoxLayout()
        tags.setContentsMargins(0, 3, 0, 0)
        tags.setSpacing(6)
        self.hero_device_tag = QLabel("等待设备")
        self.hero_device_tag.setObjectName("tag")
        self.hero_mode_tag = QLabel("USB · 低延迟")
        self.hero_mode_tag.setObjectName("tag")
        tags.addWidget(self.hero_device_tag)
        tags.addWidget(self.hero_mode_tag)
        self.auto_chip = QPushButton("自动")
        self.virtual_chip = QPushButton("虚拟键")
        for chip, tip in ((self.auto_chip, "检测到设备后自动开始投屏"), (self.virtual_chip, "显示跟随投屏窗口的悬浮导航键")):
            chip.setObjectName("chip")
            chip.setCheckable(True)
            chip.setFixedHeight(26)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setToolTip(tip)
            tags.addWidget(chip)
        tags.addStretch(1)
        self.auto_chip.toggled.connect(self._on_auto_changed)
        self.virtual_chip.toggled.connect(self._on_virtual_changed)
        left.addLayout(tags)
        left.addStretch(1)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(9)
        self.start_btn = GlowButton("开始投屏", color=QColor(47, 128, 237, 100))
        self.start_btn.setObjectName("primaryButton")
        self.start_btn.setIcon(svg_icon("play", "#FFFFFF", 17))
        self.start_btn.setIconSize(QSize(17, 17))
        self.start_btn.setFixedHeight(44)
        self.start_btn.setMinimumWidth(154)
        self.start_btn.clicked.connect(self.start_mirror)
        buttons.addWidget(self.start_btn)

        self.stop_btn = QPushButton("结束投屏")
        self.stop_btn.setObjectName("dangerButton")
        self.stop_btn.setIcon(svg_icon("pause", "#C45353", 16))
        self.stop_btn.setIconSize(QSize(16, 16))
        self.stop_btn.setFixedHeight(44)
        self.stop_btn.setMinimumWidth(118)
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self.stop_mirror)
        buttons.addWidget(self.stop_btn)

        self.rescan_btn = QPushButton()
        self.rescan_btn.setObjectName("iconButton")
        self.rescan_btn.setFixedSize(44, 44)
        self.rescan_btn.setIcon(svg_icon("refresh", "#2F80ED", 18))
        self.rescan_btn.setIconSize(QSize(18, 18))
        self.rescan_btn.setToolTip("重新扫描 USB 设备")
        self.rescan_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rescan_btn.clicked.connect(self.rescan)
        buttons.addWidget(self.rescan_btn)
        buttons.addStretch(1)
        left.addLayout(buttons)

        row.addLayout(left, 1)
        self.device_panel = DevicePanel()
        self.device_panel.setFixedWidth(372)
        self.device_panel.rescan.connect(self.rescan)
        row.addWidget(self.device_panel, 0, Qt.AlignmentFlag.AlignVCenter)
        card.vbox.addLayout(row, 1)
        return card

    def _build_screen_card(self) -> GlassCard:
        card = GlassCard("屏幕控制", "方向、旋转与截屏")
        card.vbox.setSpacing(9)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(7)
        for text, icon, callback in (
            ("强制竖屏", "portrait", lambda: self._rotate(0, "强制竖屏")),
            ("强制横屏", "landscape", lambda: self._rotate(1, "强制横屏")),
            ("自动旋转", "rotate", self._auto_rotate),
            ("截屏", "crop", self._screenshot),
        ):
            tile = ActionTile(text, icon)
            tile.clicked.connect(callback)
            row.addWidget(tile, 1)
        card.vbox.addLayout(row, 1)
        return card

    def _build_key_card(self) -> GlassCard:
        card = GlassCard("快捷按键", "常用 Android 键值")
        card.vbox.setSpacing(9)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(7)
        for text, icon, key in (
            ("返回", "back", "back"),
            ("主页", "circle", "home"),
            ("多任务", "tasks", "tasks"),
            ("锁屏", "lock", "power"),
        ):
            tile = ActionTile(text, icon)
            tile.clicked.connect(lambda _=False, k=key: self._send_key(k))
            row.addWidget(tile, 1)
        card.vbox.addLayout(row, 1)
        return card

    def _build_volume_card(self) -> GlassCard:
        card = GlassCard("音量", "媒体音量与静音")
        card.vbox.setSpacing(9)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(7)
        for text, icon, key in (
            ("音量 +", "volume", "volume_up"),
            ("音量 −", "volume_down", "volume_down"),
            ("静音", "mute", "mute"),
        ):
            tile = ActionTile(text, icon)
            tile.clicked.connect(lambda _=False, k=key: self._send_key(k))
            row.addWidget(tile, 1)
        card.vbox.addLayout(row, 1)
        return card

    def _build_params_card(self) -> GlassCard:
        card = GlassCard("投屏参数", "清晰度对应视频码率")
        card.setMinimumHeight(204)
        grid = QGridLayout()
        grid.setContentsMargins(0, 4, 0, 0)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)

        self.quality_slider = QSlider(Qt.Orientation.Horizontal)
        self.quality_slider.setRange(1, 10)
        self.quality_slider.setValue(8)
        self.quality_slider.setPageStep(1)
        self.quality_slider.setToolTip("1–10 Mbps")
        self.quality_value = QLabel("8")
        self.quality_value.setObjectName("valueBadge")
        self.quality_value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.quality_value.setFixedWidth(42)
        self.quality_slider.valueChanged.connect(self._on_quality_changed)

        self.fps_slider = QSlider(Qt.Orientation.Horizontal)
        self.fps_slider.setRange(15, 60)
        self.fps_slider.setSingleStep(5)
        self.fps_slider.setPageStep(5)
        self.fps_slider.setValue(60)
        self.fps_value = QLabel("60")
        self.fps_value.setObjectName("valueBadge")
        self.fps_value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.fps_value.setFixedWidth(42)
        self.fps_slider.valueChanged.connect(self._on_fps_changed)

        q_label = QLabel("屏幕清晰度")
        q_label.setStyleSheet("color:#41657D; font-size:12px;")
        f_label = QLabel("投屏帧率")
        f_label.setStyleSheet("color:#41657D; font-size:12px;")
        q_unit = QLabel("Mbps")
        q_unit.setObjectName("muted")
        f_unit = QLabel("fps")
        f_unit.setObjectName("muted")
        grid.addWidget(q_label, 0, 0)
        grid.addWidget(self.quality_slider, 0, 1)
        grid.addWidget(q_unit, 0, 2)
        grid.addWidget(self.quality_value, 0, 3)
        grid.addWidget(f_label, 1, 0)
        grid.addWidget(self.fps_slider, 1, 1)
        grid.addWidget(f_unit, 1, 2)
        grid.addWidget(self.fps_value, 1, 3)
        grid.setColumnStretch(1, 1)
        card.vbox.addLayout(grid)

        hint = QLabel("更高的清晰度会提升码率与 USB 带宽占用。")
        hint.setObjectName("muted")
        card.vbox.addWidget(hint)
        return card

    def _build_options_card(self) -> GlassCard:
        card = GlassCard("扩展选项", "行为与窗口")
        card.vbox.setSpacing(5)
        self.clipboard_switch = SwitchRow("同步剪贴板", True, "电脑与手机剪贴板双向同步")
        self.top_switch = SwitchRow("窗口置顶", False, "让 scrcpy 窗口始终位于最上层")
        self.awake_switch = SwitchRow("屏幕常亮", True, "投屏期间保持手机屏幕不熄")
        self.fullscreen_switch = SwitchRow("全屏启动", False, "以全屏窗口启动 scrcpy")
        for row in (self.clipboard_switch, self.top_switch, self.awake_switch, self.fullscreen_switch):
            row.toggled.connect(self._save_settings)
            card.vbox.addWidget(row)
        card.vbox.addStretch(1)
        return card

    def _build_size_card(self) -> GlassCard:
        card = GlassCard("窗口尺寸", "输出长边限制")
        card.vbox.setSpacing(8)
        self.size_segment = SegmentedControl(["90%", "80%", "70%", "60%", "自定义"], 0)
        self.size_segment.changed.connect(self._on_size_changed)
        card.vbox.addWidget(self.size_segment)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.custom_w = QLineEdit("1080")
        self.custom_h = QLineEdit("1920")
        for edit in (self.custom_w, self.custom_h):
            edit.setFixedWidth(66)
            edit.setFixedHeight(30)
            edit.setAlignment(Qt.AlignmentFlag.AlignCenter)
            edit.textEdited.connect(self._on_custom_edited)
        times = QLabel("×")
        times.setStyleSheet("color:#8AA6B8; font-size:12px;")
        row.addWidget(self.custom_w)
        row.addWidget(times)
        row.addWidget(self.custom_h)
        row.addStretch(1)
        card.vbox.addLayout(row)

        self.size_hint = QLabel("输出长边 972 px")
        self.size_hint.setObjectName("muted")
        card.vbox.addWidget(self.size_hint)
        card.vbox.addStretch(1)
        self.custom_w.setEnabled(False)
        self.custom_h.setEnabled(False)
        return card

    def _build_title_card(self) -> GlassCard:
        card = GlassCard("标题字段", "拼进 scrcpy 窗口标题的信息")
        card.setMinimumHeight(270)
        grid = QGridLayout()
        grid.setContentsMargins(0, 2, 0, 0)
        grid.setHorizontalSpacing(7)
        grid.setVerticalSpacing(7)
        self.title_checks: dict[str, QPushButton] = {}
        defaults = {"device_name", "slot", "android", "serial"}
        for index, (key, text) in enumerate(self.TITLE_FIELDS):
            chip = QPushButton(text)
            chip.setObjectName("chip")
            chip.setCheckable(True)
            chip.setChecked(key in defaults)
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setFixedHeight(31)
            chip.toggled.connect(self._on_title_changed)
            self.title_checks[key] = chip
            grid.addWidget(chip, index // 5, index % 5)
        for column in range(5):
            grid.setColumnStretch(column, 1)
        card.vbox.addLayout(grid)

        preview_wrap = QFrame()
        preview_wrap.setStyleSheet(
            "QFrame { background: rgba(255,255,255,0.28); border:1px solid rgba(255,255,255,0.55); "
            "border-radius:10px; }"
        )
        p_layout = QHBoxLayout(preview_wrap)
        p_layout.setContentsMargins(10, 5, 10, 5)
        p_layout.setSpacing(6)
        caption = QLabel("PREVIEW")
        caption.setStyleSheet("color:#8AA6B8; font-size:9px; font-weight:bold; letter-spacing:1px;")
        self.title_preview = QLabel("等待设备连接")
        self.title_preview.setObjectName("mono")
        self.title_preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        p_layout.addWidget(caption)
        p_layout.addWidget(self.title_preview, 1)
        card.vbox.addWidget(preview_wrap)

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        hint = QLabel("标题过长时 scrcpy 会自动截断显示。")
        hint.setObjectName("muted")
        footer.addWidget(hint)
        footer.addStretch(1)
        reset = QPushButton("恢复默认")
        reset.setObjectName("linkButton")
        reset.setCursor(Qt.CursorShape.PointingHandCursor)
        reset.clicked.connect(self._reset_title_fields)
        footer.addWidget(reset)
        card.vbox.addLayout(footer)
        card.vbox.addStretch(1)
        return card

    def _setup_shortcuts(self) -> None:
        start = QShortcut(QKeySequence(Qt.Key.Key_F5), self)
        start.activated.connect(self.start_mirror)
        stop = QShortcut(QKeySequence("Ctrl+Shift+S"), self)
        stop.activated.connect(self.stop_mirror)
        close = QShortcut(QKeySequence("Ctrl+W"), self)
        close.activated.connect(self.close)

    # ------------------------------------------------------------------ settings
    def _bool(self, key: str, default: bool) -> bool:
        value = self.settings.value(key, default)
        if isinstance(value, bool):
            return value
        return str(value).strip().lower() in {"1", "true", "yes", "on"}

    def _load_settings(self) -> None:
        self.debug_check.setChecked(self._bool("debug/enabled", False))
        self.quality_slider.setValue(int(self.settings.value("quality", 8)))
        self.fps_slider.setValue(int(self.settings.value("fps", 60)))
        self.clipboard_switch.setChecked(self._bool("options/clipboard", True))
        self.top_switch.setChecked(self._bool("options/on_top", False))
        self.awake_switch.setChecked(self._bool("options/stay_awake", True))
        self.fullscreen_switch.setChecked(self._bool("options/fullscreen", False))
        self.auto_chip.setChecked(self._bool("options/auto", False))
        self.virtual_chip.setChecked(self._bool("options/virtual_keys", True))

        size_mode = str(self.settings.value("size/mode", "90"))
        mapping = {"90": 0, "80": 1, "70": 2, "60": 3, "custom": 4}
        self.size_segment.setCurrent(mapping.get(size_mode, 0))
        self.custom_w.setText(str(self.settings.value("size/width", "1080")))
        self.custom_h.setText(str(self.settings.value("size/height", "1920")))
        custom = size_mode == "custom"
        self.custom_w.setEnabled(custom)
        self.custom_h.setEnabled(custom)

        for key, _text in self.TITLE_FIELDS:
            self.title_checks[key].setChecked(
                self._bool(f"title/{key}", key in {"device_name", "slot", "android", "serial"})
            )

        rotation = self.settings.value("rotation", 0)
        try:
            rotation = int(rotation)
        except (TypeError, ValueError):
            rotation = 0
        self._rotation_mode = max(0, min(2, rotation))
        self._update_size_hint()

    def _save_settings(self, *_args) -> None:
        if self._loading:
            return
        self.settings.setValue("quality", self.quality_slider.value())
        self.settings.setValue("fps", self.fps_slider.value())
        self.settings.setValue("options/clipboard", self.clipboard_switch.isChecked())
        self.settings.setValue("options/on_top", self.top_switch.isChecked())
        self.settings.setValue("options/stay_awake", self.awake_switch.isChecked())
        self.settings.setValue("options/fullscreen", self.fullscreen_switch.isChecked())
        self.settings.setValue("options/auto", self.auto_chip.isChecked())
        self.settings.setValue("options/virtual_keys", self.virtual_chip.isChecked())
        self.settings.setValue("size/mode", self._size_mode())
        self.settings.setValue("size/width", self.custom_w.text())
        self.settings.setValue("size/height", self.custom_h.text())
        checked = self.size_segment.currentIndex()
        self.settings.setValue("size/index", checked)
        self.settings.setValue("debug/enabled", self.debug_check.isChecked())
        for key, _text in self.TITLE_FIELDS:
            self.settings.setValue(f"title/{key}", self.title_checks[key].isChecked())

    def _restore_geometry(self) -> None:
        geometry = self.settings.value("window/geometry")
        restored = False
        if geometry:
            try:
                restored = self.restoreGeometry(geometry)
            except Exception:
                restored = False
        if not restored:
            self.resize(1460, 1050)
        screen = QGuiApplication.primaryScreen()
        if screen:
            available = screen.availableGeometry()
            if not restored or not available.intersects(self.frameGeometry()):
                self.resize(min(1460, available.width() - 32), min(1050, available.height() - 32))
                frame = self.frameGeometry()
                frame.moveCenter(available.center())
                self.move(frame.topLeft())
        if self._bool("window/maximized", False):
            self.showMaximized()

    # ------------------------------------------------------------------ window events
    def _open_notice(self, auto_close_ms: int = 0) -> None:
        self.top_bar.notice_btn.hide()
        self.notice.open_from(
            self.top_bar.notice_btn, auto_close_ms=auto_close_ms
        )

    def _notice_closed(self) -> None:
        self.top_bar.notice_btn.show()

    def _auto_open_notice(self) -> None:
        if getattr(self, "_headless", False) or self.notice.isVisible():
            return
        self._open_notice(auto_close_ms=3000)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        screen = QGuiApplication.screenAt(self.frameGeometry().center())
        available = (screen or QGuiApplication.primaryScreen()).availableGeometry()
        if self.frameGeometry().width() > available.width() or self.frameGeometry().height() > available.height():
            self.resize(min(self.width(), available.width() - 18), min(self.height(), available.height() - 18))
        if not self._notice_auto_shown and not self._startup_reveal_active:
            self._notice_auto_shown = True
            QTimer.singleShot(700, self._auto_open_notice)
        self.debug_log.info(
            f"main window shown: {self.width()}x{self.height()}"
        )

    def prepare_startup_reveal(self) -> None:
        """Hide dashboard cards just before the iris reveal starts."""
        self._startup_reveal_active = True
        # Bottom cards rise first, so the stagger reads as a wave moving up.
        cards = [
            self.log_card,
            self.title_card,
            self.size_card,
            self.options_card,
            self.params_card,
            self.volume_card,
            self.key_card,
            self.screen_card,
            self.hero_card,
        ]
        self._startup_cards = []
        for card in cards:
            if card is None:
                continue
            effect = QGraphicsOpacityEffect(card)
            effect.setOpacity(0.0)
            card.setGraphicsEffect(effect)
            base = QPoint(card.x(), card.y())
            card.move(base.x(), base.y() + 18)
            self._startup_cards.append((card, effect, base))

    def play_startup_reveal_content(self) -> None:
        """Float each dashboard card up with a 60 ms stagger."""
        for index, (card, effect, base) in enumerate(self._startup_cards):
            sequence = QSequentialAnimationGroup(card)
            if index:
                sequence.addPause(index * 60)

            parallel = QParallelAnimationGroup(sequence)
            move = QPropertyAnimation(card, b"pos", parallel)
            move.setDuration(360)
            move.setStartValue(QPoint(base.x(), base.y() + 18))
            move.setEndValue(base)
            move.setEasingCurve(QEasingCurve.Type.OutCubic)
            parallel.addAnimation(move)

            fade = QPropertyAnimation(effect, b"opacity", parallel)
            fade.setDuration(300)
            fade.setStartValue(0.0)
            fade.setEndValue(1.0)
            fade.setEasingCurve(QEasingCurve.Type.OutCubic)
            fade.finished.connect(lambda c=card: c.setGraphicsEffect(None))
            parallel.addAnimation(fade)
            sequence.addAnimation(parallel)
            self._startup_animations.append(sequence)
            sequence.start()

    def finish_startup_reveal(self) -> None:
        self._startup_reveal_active = False
        if not self._notice_auto_shown and not self._headless:
            self._notice_auto_shown = True
            QTimer.singleShot(700, self._auto_open_notice)
        self.activateWindow()

    def closeEvent(self, event) -> None:
        if self._closing:
            event.accept()
            return
        self._closing = True
        self.debug_log.info("main window closing")
        self._stop_for_cleanup()
        self.debug_log.close()
        if not getattr(self, "_headless", False):
            self._launch_cleanup_helper()
        event.accept()

    def _launch_cleanup_helper(self) -> None:
        """Spawn the post-exit cleanup window; the main process exits."""
        if self._cleanup_spawned:
            return
        self._cleanup_spawned = True
        try:
            if getattr(sys, "frozen", False):
                args = [sys.executable, "--cleanup"]
            else:
                app_path = Path(__file__).resolve().parents[1] / "app.py"
                args = [sys.executable, str(app_path), "--cleanup"]
            subprocess.Popen(
                args,
                close_fds=True,
                creationflags=(
                    subprocess.CREATE_NEW_PROCESS_GROUP
                    | subprocess.DETACHED_PROCESS
                ),
            )
        except Exception:
            # Never keep the main window alive just because the helper failed.
            pass

    def _stop_for_cleanup(self) -> None:
        self.settings.setValue("window/geometry", self.saveGeometry())
        self.settings.setValue("window/maximized", self.isMaximized())
        self._save_settings()
        self.virtual_bar.detach()
        if hasattr(self, "ai_page"):
            self.ai_page.shutdown()
        if hasattr(self, "quiz_page"):
            self.quiz_page.shutdown()
        if hasattr(self, "local_models_page"):
            self.local_models_page.shutdown()
        self.controller.shutdown()
        self.monitor.stop()
        for worker in list(self._workers):
            if worker.isRunning():
                worker.terminate()
                worker.wait(700)
        QThreadPool.globalInstance().waitForDone(1200)
        self.settings.sync()

    def nativeEvent(self, event_type, message):  # noqa: N802
        if os.name == "nt":
            try:
                if bytes(event_type) == b"windows_generic_MSG":
                    msg = wintypes.MSG.from_address(int(message))
                    if msg.message == 0x0084 and not self.isMaximized():
                        rect = window_rect(int(self.winId()))
                        if rect:
                            wx, wy, ww, wh = rect
                            x = ctypes.c_short(msg.lParam & 0xFFFF).value - wx
                            y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value - wy
                            dpr = self.devicePixelRatioF()
                            border = max(4, int(7 * dpr))
                            left, right = x < border, x >= ww - border
                            top, bottom = y < border, y >= wh - border
                            if top and left:
                                return True, 13
                            if top and right:
                                return True, 14
                            if bottom and left:
                                return True, 16
                            if bottom and right:
                                return True, 17
                            if left:
                                return True, 10
                            if right:
                                return True, 11
                            if top:
                                return True, 12
                            if bottom:
                                return True, 15
            except Exception:
                pass
        return super().nativeEvent(event_type, message)

    # ------------------------------------------------------------------ status / log
    def _toggle_debug(self, checked: bool) -> None:
        if checked:
            try:
                path = self.debug_log.enable()
            except OSError as exc:
                self.debug_check.blockSignals(True)
                self.debug_check.setChecked(False)
                self.debug_check.blockSignals(False)
                self.settings.setValue("debug/enabled", False)
                self.append_log(f"调试日志创建失败：{exc}", "error")
                return
            self.settings.setValue("debug/enabled", True)
            if hasattr(self, "quiz_page"):
                self.quiz_page.debug_snapshots = True
                self.quiz_page.debug_snapshot_dir = path.parent
            self.append_log(f"调试日志已启用：{path}", "info")
        else:
            path = self.debug_log.path
            if hasattr(self, "quiz_page"):
                self.quiz_page.debug_snapshots = False
                self.quiz_page.debug_snapshot_dir = None
            if self.debug_log.enabled:
                self.debug_log.info("debug mode disabled")
            self.debug_log.close()
            self.settings.setValue("debug/enabled", False)
            self.append_log(
                f"调试日志已关闭：{path}" if path else "调试日志已关闭。",
                "muted",
            )

    def append_log(self, text: str, level: str = "normal") -> None:
        if not text or self._closing:
            return
        if getattr(self, "debug_log", None) is not None:
            self.debug_log.log(level, text)
        stamp = time.strftime("%H:%M:%S")
        colors = {
            "error": "#C45353",
            "warn": "#A56A16",
            "muted": "#7B98AB",
            "info": "#2F80ED",
            "normal": "#31566D",
        }
        for line in str(text).splitlines() or [""]:
            escaped = html.escape(line)
            self.log_card.append_html(
                f'<span style="color:#9AAFBC;">[{stamp}]</span> '
                f'<span style="color:{colors.get(level, colors["normal"])};">{escaped}</span>'
            )
            try:
                with self._log_file.open("a", encoding="utf-8") as handle:
                    handle.write(f"[{stamp}] [{level}] {line}\n")
            except OSError:
                pass

    def _initial_checks(self) -> None:
        if not ADB_PATH.exists():
            self.append_log(f"未找到 adb.exe：{ADB_PATH}", "error")
        if not SCRCPY_PATH.exists():
            self.append_log(f"未找到 scrcpy.exe：{SCRCPY_PATH}", "error")

    def _set_status(self, text: str, tone: str, device: Device | None = None) -> None:
        self.top_bar.set_connection(text, tone)
        self.side_status.setText(device.display_name if device else text.replace("● ", "").replace("○ ", ""))
        color = {"ok": "#2BB48C", "warn": "#D8A13E", "none": "#B7CBD8"}.get(tone, "#B7CBD8")
        self.side_dot.setStyleSheet(f"background:{color}; border-radius:4px;")
        if device:
            self.hero_device_tag.setText(device.display_name)
        else:
            self.hero_device_tag.setText("等待设备")

    # ------------------------------------------------------------------ devices
    def _on_monitor_error(self, message: str) -> None:
        if self._closing:
            return
        self._set_status("○ 检测失败", "warn")
        self.device_panel.show_empty("设备检测失败", "检查数据线，然后重新扫描。", warning=True)
        self.append_log(f"设备检测失败：{message}", "error")

    def _on_devices(self, devices: list[Device]) -> None:
        if self._closing:
            return
        self.devices = devices
        online = [d for d in devices if d.online]
        chosen: Device | None = None
        if self.current_device:
            chosen = next((d for d in online if d.serial == self.current_device.serial), None)
        if chosen is None and online:
            chosen = online[0]
        if chosen is None and devices:
            chosen = devices[0]
        self.current_device = chosen

        if chosen is None:
            self._set_status("○ 未检测到设备", "none")
            self.device_panel.show_empty(
                "还没有连接设备",
                "连接手机，并在弹窗中允许 USB 调试。",
            )
            self._last_device_serial = ""
            self._auto_started_serial = ""
            self._manual_stop_serial = ""
            self.last_info = None
            self.start_btn.setEnabled(False)
        elif chosen.online:
            self._set_status(f"● {chosen.display_name} · USB", "ok", chosen)
            if not self._starting:
                info = self.last_info if self.last_info and self.last_info.serial == chosen.serial else None
                self.device_panel.show_device(chosen, info)
            if chosen.serial != self._last_device_serial:
                self._last_device_serial = chosen.serial
                self._auto_started_serial = ""
                self._manual_stop_serial = ""
                self.last_info = None
            self._maybe_auto_start()
        else:
            self._set_status(f"● {chosen.state_text}", "warn", chosen)
            self.device_panel.show_empty(
                f"设备{chosen.state_text}",
                "解锁手机，在弹窗中允许调试。",
                warning=True,
            )
            self._last_device_serial = chosen.serial
            self._auto_started_serial = ""
            self._manual_stop_serial = ""
            self.last_info = None

        self._update_title_preview()
        self._update_size_hint()
        self._update_buttons()
        if hasattr(self, "ai_page"):
            self.ai_page.set_device(chosen)

    def _maybe_auto_start(self) -> None:
        if not getattr(self, "_auto_enabled", False) or self._closing:
            return
        dev = self.current_device
        if not dev or not dev.online or self.controller.running or self._starting:
            return
        if self._manual_stop_serial == dev.serial:
            return
        if self._auto_started_serial == dev.serial:
            return
        self._auto_started_serial = dev.serial
        QTimer.singleShot(900, self.start_mirror)

    def rescan(self) -> None:
        self.device_panel.show_skeleton()
        self._set_status("○ 正在扫描设备", "none")
        started = time.monotonic()

        def scan():
            return list_devices()

        def apply(devices):
            delay = max(0.0, 0.55 - (time.monotonic() - started))
            if delay:
                QTimer.singleShot(int(delay * 1000), lambda: self._on_devices(devices))
            else:
                self._on_devices(devices)

        self.run_task(scan, apply, lambda _msg: self._on_monitor_error("扫描失败"))

    # ------------------------------------------------------------------ mirror
    def start_mirror(self) -> None:
        if self._closing or self._starting or self.controller.running:
            return
        dev = self.current_device
        if not dev or not dev.online:
            self.device_panel.show_empty(
                "还没有连接设备",
                "连接手机，并在弹窗中允许 USB 调试。",
            )
            return
        if not SCRCPY_PATH.exists():
            self.append_log("缺少 scrcpy.exe，无法启动投屏。", "error")
            return
        self._starting = True
        self._update_buttons()
        self.device_panel.show_skeleton()
        self.log_card.show_skeleton()
        self._set_status("● 正在准备投屏", "none", dev)

        needed = {key for key, chip in self.title_checks.items() if chip.isChecked()}
        worker = InfoWorker(dev.serial, needed, self)
        self._workers.append(worker)
        worker.done.connect(self._launch_mirror)
        worker.failed.connect(self._start_failed)
        worker.finished.connect(lambda w=worker: self._workers.remove(w) if w in self._workers else None)
        worker.start()

    def _launch_mirror(self, info: DeviceInfo) -> None:
        if not self._starting or self._closing:
            return
        dev = self.current_device
        if not dev or not dev.online:
            self._start_failed("设备已断开")
            return
        self.last_info = info
        self.device_panel.show_device(dev, info)
        self._update_size_hint()
        title = build_title(info, {key: chip.isChecked() for key, chip in self.title_checks.items()})
        max_size = compute_max_size(
            info,
            self._size_mode(),
            self._int_value(self.custom_w.text(), 1080),
            self._int_value(self.custom_h.text(), 1920),
        )
        options = MirrorOptions(
            bitrate_mbps=self.quality_slider.value(),
            max_fps=self.fps_slider.value(),
            max_size=max_size,
            stay_awake=self.awake_switch.isChecked(),
            always_on_top=self.top_switch.isChecked(),
            fullscreen=self.fullscreen_switch.isChecked(),
            clipboard=self.clipboard_switch.isChecked(),
        )
        command = scrcpy_command(info.serial, title, options)
        self.append_log("正在启动 scrcpy 投屏...")
        self.append_log(f"目标设备: {info.serial}")
        self.append_log(f"标题信息: {title}")
        self.append_log(f"命令: {quote_command(command)}")

        if not self.controller.start(info, options, title):
            self._start_failed("scrcpy 启动失败")
            return
        self._starting = False
        self._set_status(f"● {dev.display_name} · 投屏中", "ok", dev)
        self.hero_mode_tag.setText("USB · 投屏中")
        self._update_title_preview()
        self._save_settings()
        self._update_buttons()
        if self._virtual_enabled():
            QTimer.singleShot(1500, self._attach_virtual_bar)

    def _start_failed(self, message: str) -> None:
        self._starting = False
        self.append_log(f"启动失败：{message}", "error")
        dev = self.current_device
        if dev and dev.online:
            self.device_panel.show_device(dev, self.last_info)
            self._set_status(f"● {dev.display_name} · USB", "ok", dev)
        else:
            self.device_panel.show_empty("启动失败", "检查连接与 USB 调试授权。", warning=True)
            self._set_status("○ 启动失败", "warn")
        self._update_buttons()

    def _on_scrcpy_started(self) -> None:
        if self._virtual_enabled():
            self._attach_virtual_bar()

    def _attach_virtual_bar(self) -> None:
        if self._virtual_enabled() and self.controller.running:
            pid = self.controller.pid
            if pid:
                self.virtual_bar.attach(pid)

    def stop_mirror(self) -> None:
        if self._starting:
            self._starting = False
            self._update_buttons()
            return
        if not self.controller.running:
            return
        if self.current_device:
            self._manual_stop_serial = self.current_device.serial
        self.virtual_bar.detach()
        self.controller.stop()

    def _on_mirror_state(self, running: bool) -> None:
        if not running:
            self.virtual_bar.detach()
            self.hero_mode_tag.setText("USB · 低延迟")
            dev = self.current_device
            if dev and dev.online and not self._starting:
                self.device_panel.show_device(dev, self.last_info)
                self._set_status(f"● {dev.display_name} · USB", "ok", dev)
        self._update_buttons()

    def _on_scrcpy_finished(self, _code: int) -> None:
        self.virtual_bar.detach()
        self._starting = False
        self._update_buttons()

    def _update_buttons(self) -> None:
        if not hasattr(self, "start_btn"):
            return
        dev = self.current_device
        online = bool(dev and dev.online)
        busy = self.controller.running or self._starting
        self.start_btn.setEnabled(online and not busy)
        self.stop_btn.setEnabled(busy)
        self.start_btn.setText("正在准备..." if self._starting else "开始投屏")

    def _virtual_enabled(self) -> bool:
        return getattr(self, "_virtual_keys", True)

    # ------------------------------------------------------------------ actions
    def _rotate(self, rotation: int, label: str) -> None:
        dev = self.current_device
        if not dev or not dev.online:
            return
        self._rotation_mode = rotation
        self._save_settings()
        serial = dev.serial
        command = f"settings put system accelerometer_rotation 0; settings put system user_rotation {rotation}"

        def action():
            return run_adb(["shell", command], serial=serial, timeout=8)

        self.run_task(action, lambda _result: self.append_log(f"已执行：{label}。", "muted"))

    def _auto_rotate(self) -> None:
        dev = self.current_device
        if not dev or not dev.online:
            return
        serial = dev.serial
        self.run_task(
            lambda: run_adb(["shell", "settings put system accelerometer_rotation 1"], serial=serial, timeout=8),
            lambda _result: self.append_log("已恢复自动旋转。", "muted"),
        )

    def _send_key(self, key: str) -> None:
        dev = self.current_device
        if not dev or not dev.online:
            return
        keycodes = {
            "back": 4,
            "home": 3,
            "tasks": 187,
            "power": 26,
            "volume_up": 24,
            "volume_down": 25,
            "mute": 164,
        }
        code = keycodes.get(key)
        if code is None:
            return
        serial = dev.serial
        self.run_task(lambda: run_adb(["shell", "input", "keyevent", str(code)], serial=serial, timeout=7))

    def _virtual_key(self, key: str) -> None:
        self._send_key(key)

    def _screenshot(self) -> None:
        dev = self.current_device
        if not dev or not dev.online:
            return
        serial = dev.serial

        def capture() -> str:
            data = run_adb(["exec-out", "screencap", "-p"], serial=serial, timeout=20, binary=True)
            if not data.startswith(b"\x89PNG"):
                raise AdbError("截图数据不是有效 PNG")
            path = pictures_dir() / f"Screenshot_{datetime.now():%Y%m%d_%H%M%S_%f}.png"
            path.write_bytes(data)
            return str(path)

        self.run_task(capture, self._screenshot_done)

    def _screenshot_done(self, path: str) -> None:
        image = QImage(path)
        if not image.isNull():
            QApplication.clipboard().setImage(image)
            self.append_log(f"截图已保存并复制到剪贴板：{path}", "muted")
        else:
            self.append_log(f"截图已保存：{path}", "muted")

    def run_task(self, fn, on_ok=None, on_fail=None) -> None:
        task = FnTask(fn)
        self._tasks.add(task)

        def success(result):
            self._tasks.discard(task)
            if on_ok:
                on_ok(result)

        def failure(message: str):
            self._tasks.discard(task)
            self.append_log(f"操作失败：{message}", "error")
            if on_fail:
                on_fail(message)

        task.signals.ok.connect(success)
        task.signals.fail.connect(failure)
        QThreadPool.globalInstance().start(task)

    # ------------------------------------------------------------------ options
    def _size_mode(self) -> str:
        return {0: "90", 1: "80", 2: "70", 3: "60", 4: "custom"}.get(
            self.size_segment.currentIndex(), "90"
        )

    def _on_size_changed(self, index: int) -> None:
        custom = index == 4
        self.custom_w.setEnabled(custom)
        self.custom_h.setEnabled(custom)
        if custom:
            self.custom_w.setFocus()
        self._update_size_hint()
        self._save_settings()

    def _on_custom_edited(self, _text: str) -> None:
        if self.size_segment.currentIndex() != 4:
            self.size_segment.setCurrent(4, emit=True)
        self._update_size_hint()
        self._save_settings()

    def _update_size_hint(self) -> None:
        info = self.last_info or DeviceInfo(
            serial=self.current_device.serial if self.current_device else "",
            width=1080,
            height=2392,
        )
        max_size = compute_max_size(
            info,
            self._size_mode(),
            self._int_value(self.custom_w.text(), 1080),
            self._int_value(self.custom_h.text(), 1920),
        )
        self.size_hint.setText(f"输出长边 {max_size} px")

    def _on_quality_changed(self, value: int) -> None:
        self.quality_value.setText(str(value))
        if not self._loading:
            self._save_settings()

    def _on_fps_changed(self, value: int) -> None:
        self.fps_value.setText(str(value))
        if not self._loading:
            self._save_settings()

    def _on_title_changed(self, *_args) -> None:
        self._update_title_preview()
        self._save_settings()

    def _on_auto_changed(self, checked: bool) -> None:
        self._auto_enabled = checked
        if self._loading:
            return
        self._save_settings()
        if checked:
            self._manual_stop_serial = ""
            self._auto_started_serial = ""
            self._maybe_auto_start()

    def _on_virtual_changed(self, checked: bool) -> None:
        self._virtual_keys = checked
        if self._loading:
            return
        self._save_settings()
        if checked:
            self._attach_virtual_bar()
        else:
            self.virtual_bar.detach()

    def _reset_title_fields(self) -> None:
        defaults = {"device_name", "slot", "android", "serial"}
        for key, chip in self.title_checks.items():
            chip.setChecked(key in defaults)
        self._update_title_preview()
        self._save_settings()

    def _update_title_preview(self) -> None:
        dev = self.current_device
        if not dev:
            self.title_preview.setText("等待设备连接")
            return
        info = self.last_info if self.last_info and self.last_info.serial == dev.serial else DeviceInfo(
            serial=dev.serial,
            model=dev.model,
            codename=dev.device,
        )
        title = build_title(info, {key: chip.isChecked() for key, chip in self.title_checks.items()})
        self.title_preview.setText(title)
        self.title_preview.setToolTip(title)

    @staticmethod
    def _int_value(text: str, fallback: int) -> int:
        try:
            return int(text.strip())
        except (ValueError, AttributeError):
            return fallback

    def _show_dashboard(self) -> None:
        self.page_stack.setCurrentWidget(self.dashboard)
        self.top_bar.set_page("USB 投屏")
        self.nav_cast.setChecked(True)

    def _show_ai_hub(self) -> None:
        self.page_stack.setCurrentWidget(self.ai_hub)
        self.top_bar.set_page("AI识别")
        self.nav_ai.setChecked(True)
        self.ai_hub.on_shown()

    def _show_local_models(self) -> None:
        self.page_stack.setCurrentWidget(self.local_models_page)
        self.top_bar.set_page("本地模型管理")
        self.nav_local.setChecked(True)
        self.local_models_page.on_shown()

    def _on_local_models_configured(self, path: str) -> None:
        base = "http://127.0.0.1:11434/v1"
        presets = (
            ("doubao", "qwen2.5vl:7b", True),
            ("deepseek", "deepseek-r1:7b", False),
        )
        for key, model, vision in presets:
            provider = self.ai_page.providers.get(key)
            if provider is None:
                continue
            provider.base_url = base
            provider.model = model
            provider.api_key = ""
            provider.supports_vision = vision
            self.ai_page._save_provider(provider)
        self.ai_page._sync_provider_cards()
        self.ai_page._update_provider_status()
        if hasattr(self, "quiz_page"):
            self.quiz_page._sync_mode()
            self.quiz_page._update_provider()
        self.append_log(
            f"本地模型已自动配置：qwen2.5vl:7b（识屏）+ "
            f"deepseek-r1:7b（判断）· {path}",
            "ok",
        )

    def _scroll_to(self, widget: QWidget) -> None:
        self.scroll.ensureWidgetVisible(widget, 0, 24)

    # ------------------------------------------------------------------ dialogs
    def _open_detail(self, dialog, button) -> None:
        if self._detail_dialog is not None:
            self._detail_dialog.request_close()
        self._detail_dialog = dialog
        self._detail_button = button
        dialog.closed.connect(lambda: self._detail_closed(button, dialog))
        dialog.open_from(button)
        button.hide()

    def _detail_closed(self, button, dialog) -> None:
        button.show()
        if self._detail_dialog is dialog:
            self._detail_dialog = None
            self._detail_button = None

    def _show_help(self, button) -> None:
        html = (
            "<h3>ShuiMoNT（水墨NT） · USB 投屏</h3>"
            "<p>1. 打开开发者选项的 USB 调试。<br>"
            "2. 连接数据线。<br>"
            "3. 打开程序投屏。</p>"
            "<p>投屏窗口里：左键点按、右键返回、中键主页，键盘可直接输入。</p>"
            "<p style='color:#789;'>截图保存在 图片\\ShuiMoNT；"
            "日志在 %LOCALAPPDATA%\\InkToolbox\\logs。</p>"
            "<p style='color:#789;'>反馈邮箱：3301873699@qq.com<br>"
            "Powered by DeepSeek</p>"
        )
        self._open_detail(GlassTextDialog(self, "使用说明", html), button)

    def _show_changelog(self, button) -> None:
        self._open_detail(
            GlassTextDialog(self, "更新公告", CHANGELOG_HTML),
            button,
        )

    def _show_credits(self, button) -> None:
        self._open_detail(CreditsDialog(self), button)

    def _show_about(self, button) -> None:
        html = (
            "<h3>ShuiMoNT（水墨NT）</h3>"
            f"<p>版本 {__version__}</p>"
            "<p>渐变蓝、玻璃卡片与一点安静的动效。<br>"
            "基于 scrcpy 3.3.3 与 ADB 的本地 USB 投屏工具。</p>"
            "<p style='color:#789;'>所有设备数据只在本机处理。</p>"
            "<p>反馈邮箱：3301873699@qq.com<br>Powered by DeepSeek</p>"
        )
        self._open_detail(GlassTextDialog(self, "关于 ShuiMoNT", html), button)
