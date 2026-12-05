"""Local model management page (Ollama service + models)."""

from __future__ import annotations

import html
import os
import subprocess
import time
from pathlib import Path

from PySide6.QtCore import (
    QSettings,
    QSize,
    QStorageInfo,
    Qt,
    QThread,
    QTimer,
    Signal,
)
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)
from PySide6.QtCore import QUrl

from .icons import svg_icon
from .local_models import (
    LocalModelError,
    find_ollama,
    format_bytes,
    get_version,
    list_models,
    load_model,
    loaded_models,
    model_folder,
    service_running,
    start_service,
    stop_service,
    unload_model,
)
from .widgets import GlassCard, GradientLabel


class RefreshWorker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def run(self) -> None:
        try:
            installed = bool(find_ollama())
            version = get_version() if installed else ""
            running = service_running()
            models = list_models() if running else []
            loaded = loaded_models() if running else []
            self.done.emit(
                {
                    "installed": installed,
                    "version": version,
                    "running": running,
                    "models": models,
                    "loaded": loaded,
                }
            )
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class ServiceWorker(QThread):
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, action: str, parent=None):
        super().__init__(parent)
        self.action = action

    def run(self) -> None:
        try:
            if self.action == "start":
                start_service()
            else:
                stop_service()
            self.done.emit(self.action)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class ConfigureWorker(QThread):
    progress = Signal(str)
    done = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        target: Path,
        overwrite: bool = False,
        parent=None,
        models: list[str] | None = None,
    ):
        super().__init__(parent)
        self.target = target
        self.overwrite = overwrite
        self.models = models or ["qwen2.5vl:7b", "deepseek-r1:7b"]
        self._proc: subprocess.Popen | None = None

    def run(self) -> None:
        try:
            exe = find_ollama()
            if not exe:
                raise LocalModelError(
                    "没有找到 Ollama，请先点「下载 Ollama」安装。"
                )
            self.target.mkdir(parents=True, exist_ok=True)
            env = os.environ.copy()
            env["OLLAMA_MODELS"] = str(self.target)
            os.environ["OLLAMA_MODELS"] = str(self.target)
            if service_running():
                self.progress.emit("重启 Ollama 以应用新的模型目录…")
                stop_service()
            self.progress.emit("启动 Ollama 服务…")
            start_service()
            if self.overwrite:
                for model in self.models:
                    self.progress.emit(f"覆盖安装：先移除旧 {model}…")
                    remove = subprocess.run(
                        [exe, "rm", model],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=getattr(
                            subprocess, "CREATE_NO_WINDOW", 0
                        ),
                        env=env,
                        timeout=120,
                    )
                    if remove.returncode != 0:
                        self.progress.emit(
                            f"{model} 不存在或移除失败，继续重新拉取…"
                        )
            for model in self.models:
                self.progress.emit(
                    f"开始拉取 {model}（请保持网络，约 5–6GB）…"
                )
                self._proc = subprocess.Popen(
                    [exe, "pull", model],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    env=env,
                )
                if self._proc.stdout is not None:
                    for line in self._proc.stdout:
                        text = line.strip()
                        if text:
                            self.progress.emit(f"{model} · {text[-160:]}")
                code = self._proc.wait()
                if code != 0:
                    raise LocalModelError(
                        f"ollama pull {model} 返回错误码 {code}"
                    )
            self.done.emit(str(self.target))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))

    def stop(self) -> None:
        if self._proc is not None and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except OSError:
                pass
        self.terminate()
        self.wait(1000)


class ModelWorker(QThread):
    done = Signal(str, str)
    failed = Signal(str)

    def __init__(self, action: str, model: str, parent=None):
        super().__init__(parent)
        self.action = action
        self.model = model

    def run(self) -> None:
        try:
            if self.action == "load":
                load_model(self.model)
            else:
                unload_model(self.model)
            self.done.emit(self.action, self.model)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class LocalModelsPage(QWidget):
    log = Signal(str, str)
    configured = Signal(str)

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._refresh_worker: RefreshWorker | None = None
        self._service_worker: ServiceWorker | None = None
        self._model_worker: ModelWorker | None = None
        self._configure_worker: ConfigureWorker | None = None
        self._running = False
        self._installed = False
        self._models: list = []
        saved_dir = str(
            QSettings("InkToolbox", "InkToolbox").value("local/models_dir", "") or ""
        ).strip()
        if saved_dir:
            os.environ["OLLAMA_MODELS"] = saved_dir
        self._build_ui()
        self._timer = QTimer(self)
        self._timer.setInterval(3000)
        self._timer.timeout.connect(lambda: self.refresh(silent=True))
        self.refresh()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        scroll.viewport().setAutoFillBackground(False)
        scroll.viewport().setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        outer.addWidget(scroll)

        content = QWidget()
        content.setObjectName("content")
        content.setStyleSheet("QWidget#content { background: transparent; }")
        content.setMinimumWidth(980)
        scroll.setWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 18, 24, 22)
        layout.setSpacing(14)

        layout.addWidget(self._build_hero())
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(14)
        body.addWidget(self._build_models_card(), 7)
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(14)
        right.addWidget(self._build_status_card(), 3)
        right.addWidget(self._build_log_card(), 2)
        body.addLayout(right, 5)
        layout.addLayout(body, 1)

    def _build_hero(self) -> GlassCard:
        card = GlassCard(margins=(24, 20, 24, 20))
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(18)

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(5)
        eyebrow = QLabel("LOCAL INFERENCE · OLLAMA")
        eyebrow.setObjectName("eyebrow")
        left.addWidget(eyebrow)
        left.addWidget(GradientLabel("本地模型管理", 23))
        subtitle = QLabel("启动/停止 Ollama 服务，加载/卸载本机模型；模型只在这台电脑上跑。")
        subtitle.setObjectName("heroSubtitle")
        subtitle.setWordWrap(True)
        left.addWidget(subtitle)
        note = QLabel("「启动服务」只让 Ollama 常驻；「加载模型」才把权重放进内存/显存。")
        note.setObjectName("muted")
        note.setWordWrap(True)
        left.addWidget(note)
        row.addLayout(left, 1)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(7)
        self.service_badge = QLabel("读取中…")
        self.service_badge.setObjectName("serviceBadge")
        self.service_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.service_badge.setMinimumHeight(42)
        right.addWidget(self.service_badge)
        self.service_detail = QLabel("")
        self.service_detail.setObjectName("muted")
        self.service_detail.setWordWrap(True)
        right.addWidget(self.service_detail)
        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(7)
        self.start_btn = QPushButton("启动服务")
        self.start_btn.setObjectName("primaryButton")
        self.start_btn.setIcon(svg_icon("play", "#FFFFFF", 14))
        self.start_btn.setIconSize(QSize(14, 14))
        self.start_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_btn.clicked.connect(self.start_service)
        buttons.addWidget(self.start_btn)
        self.stop_btn = QPushButton("停止服务")
        self.stop_btn.setObjectName("dangerButton")
        self.stop_btn.setIcon(svg_icon("pause", "#FFFFFF", 14))
        self.stop_btn.setIconSize(QSize(14, 14))
        self.stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.stop_btn.clicked.connect(self.stop_service)
        buttons.addWidget(self.stop_btn)
        self.refresh_btn = QPushButton("刷新")
        self.refresh_btn.setObjectName("compactButton")
        self.refresh_btn.setIcon(svg_icon("refresh", "#2F80ED", 13))
        self.refresh_btn.setIconSize(QSize(13, 13))
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.refresh_btn.clicked.connect(lambda: self.refresh())
        buttons.addWidget(self.refresh_btn)
        right.addLayout(buttons)
        row.addLayout(right, 0)
        card.vbox.addLayout(row)
        return card

    def _build_models_card(self) -> GlassCard:
        card = GlassCard("已安装模型", "Ollama · 本机模型", margins=(20, 17, 20, 18))
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self.model_count = QLabel("等待刷新")
        self.model_count.setObjectName("muted")
        top.addWidget(self.model_count)
        top.addStretch(1)
        self.setup_btn = QPushButton("一键下载并配置")
        self.setup_btn.setObjectName("primaryButton")
        self.setup_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setup_btn.setToolTip(
            "选择部署磁盘，自动下载 qwen2.5vl:7b + deepseek-r1:7b 并配置本地接口"
        )
        self.setup_btn.clicked.connect(self._one_click_setup)
        top.addWidget(self.setup_btn)
        self.open_folder_btn = QPushButton("打开模型目录")
        self.open_folder_btn.setObjectName("compactButton")
        self.open_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.open_folder_btn.clicked.connect(self._open_folder)
        top.addWidget(self.open_folder_btn)
        card.vbox.addLayout(top)

        self.model_list = QListWidget()
        self.model_list.setObjectName("modelList")
        self.model_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.model_list.itemSelectionChanged.connect(self._update_model_buttons)
        card.vbox.addWidget(self.model_list, 1)

        self.model_hint = QLabel("")
        self.model_hint.setObjectName("muted")
        self.model_hint.setWordWrap(True)
        card.vbox.addWidget(self.model_hint)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(7)
        self.load_btn = QPushButton("加载到显存")
        self.load_btn.setObjectName("primaryButton")
        self.load_btn.setIcon(svg_icon("bolt", "#FFFFFF", 14))
        self.load_btn.setIconSize(QSize(14, 14))
        self.load_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.load_btn.clicked.connect(self.load_selected)
        buttons.addWidget(self.load_btn)
        self.unload_btn = QPushButton("从显存卸载")
        self.unload_btn.setObjectName("compactButton")
        self.unload_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.unload_btn.clicked.connect(self.unload_selected)
        buttons.addWidget(self.unload_btn)
        buttons.addStretch(1)
        self.download_btn = QPushButton("下载 Ollama")
        self.download_btn.setObjectName("compactButton")
        self.download_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.download_btn.clicked.connect(self._open_download)
        buttons.addWidget(self.download_btn)
        card.vbox.addLayout(buttons)
        self._update_model_buttons()
        return card

    def _build_status_card(self) -> GlassCard:
        card = GlassCard("运行状态", "服务与显存", margins=(20, 17, 20, 18))
        self.loaded_view = QTextBrowser()
        self.loaded_view.setObjectName("localLoadedView")
        self.loaded_view.setMinimumHeight(140)
        card.vbox.addWidget(self.loaded_view, 1)
        self.resource_hint = QLabel("")
        self.resource_hint.setObjectName("muted")
        self.resource_hint.setWordWrap(True)
        card.vbox.addWidget(self.resource_hint)
        return card

    def _build_log_card(self) -> GlassCard:
        card = GlassCard("操作日志", "启动/停止/加载/卸载", margins=(20, 16, 20, 18))
        self.log_view = QTextBrowser()
        self.log_view.setObjectName("localModelLog")
        self.log_view.setMinimumHeight(120)
        card.vbox.addWidget(self.log_view, 1)
        return card

    # ------------------------------------------------------------------ state
    def _append_log(self, text: str, kind: str = "muted") -> None:
        color = {"ok": "#1B8F78", "warn": "#B8791E", "error": "#C45353"}.get(kind, "#6F8A9C")
        self.log_view.append(
            f'<p style="color:{color};font-size:11px;margin:0 0 5px 0;">'
            f"{time.strftime('%H:%M:%S')} · {html.escape(text)}</p>"
        )
        bar = self.log_view.verticalScrollBar()
        bar.setValue(bar.maximum())
        self.log.emit(text, kind)

    def _set_buttons(self, busy: bool = False) -> None:
        installed = self._installed
        running = self._running
        self.start_btn.setEnabled(installed and not running and not busy)
        self.stop_btn.setEnabled(running and not busy)
        self.refresh_btn.setEnabled(not busy)
        self.load_btn.setEnabled(bool(self.model_list.selectedItems()) and running and not busy)
        self.unload_btn.setEnabled(bool(self.model_list.selectedItems()) and running and not busy)
        self.download_btn.setVisible(not installed)
        self.setup_btn.setVisible(True)
        self.setup_btn.setEnabled(not busy)
        self.start_btn.setText("启动服务" if installed else "未安装 Ollama")

    def _update_model_buttons(self) -> None:
        has_model = bool(self.model_list.selectedItems())
        self.load_btn.setEnabled(has_model and self._running and self._service_worker is None)
        self.unload_btn.setEnabled(has_model and self._running and self._service_worker is None)

    def refresh(self, silent: bool = False) -> None:
        if self._refresh_worker is not None and self._refresh_worker.isRunning():
            return
        if not silent:
            self._append_log("刷新 Ollama 状态…")
        worker = RefreshWorker(self)
        self._refresh_worker = worker
        worker.done.connect(self._refresh_done)
        worker.failed.connect(self._refresh_failed)
        worker.finished.connect(lambda w=worker: self._clear_worker("refresh", w))
        worker.start()

    def _refresh_done(self, data: dict) -> None:
        self._installed = bool(data.get("installed"))
        self._running = bool(data.get("running"))
        self._models = data.get("models") or []
        loaded = set(data.get("loaded") or [])
        selected = self.selected_model()
        self.model_list.clear()
        for model in self._models:
            mark = "●" if model.name in loaded else "○"
            extra = f"  ·  {model.parameter_size}" if model.parameter_size else ""
            item = QListWidgetItem(f"{mark}  {model.name}    {model.size_text}{extra}")
            item.setData(Qt.ItemDataRole.UserRole, model.name)
            self.model_list.addItem(item)
            if model.name == selected:
                item.setSelected(True)
        self.model_count.setText(f"{len(self._models)} 个模型 · 已加载 {len(loaded)} 个")
        if not self._installed:
            self.service_badge.setText("未安装 Ollama")
            self.service_badge.setStyleSheet(
                "background: rgba(196,83,83,.10); color:#B24D4D; border:1px solid rgba(196,83,83,.28);"
                "border-radius:12px; font-size:13px; font-weight:600;"
            )
            self.service_detail.setText("点「下载 Ollama」安装后，再刷新。")
            self.resource_hint.setText("未检测到 ollama.exe。")
            self._set_buttons()
            return
        version = data.get("version") or "Ollama"
        if self._running:
            self.service_badge.setText("服务运行中")
            self.service_badge.setStyleSheet(
                "background: rgba(27,143,120,.12); color:#176F59; border:1px solid rgba(27,143,120,.32);"
                "border-radius:12px; font-size:14px; font-weight:700;"
            )
            self.service_detail.setText(f"{version}\n127.0.0.1:11434")
            self.model_hint.setText(
                "未检测到模型。选择安装目录后点「一键配置本地模型」，"
                "会拉取 qwen2.5vl:7b（约 6GB）。"
                if not self._models
                else "● 已加载  ○ 未加载。模型只在被请求时占用显存，卸载后释放。"
            )
        else:
            self.service_badge.setText("服务已停止")
            self.service_badge.setStyleSheet(
                "background: rgba(165,106,22,.10); color:#A56A16; border:1px solid rgba(165,106,22,.30);"
                "border-radius:12px; font-size:14px; font-weight:700;"
            )
            self.service_detail.setText(f"{version}\n服务未监听 11434")
            self.model_hint.setText("服务停止时看不到模型列表；先启动服务。")
        loaded_rows = (
            "".join(
                f'<p style="color:#31566D;font-size:12px;margin:0 0 7px 0;">● {html.escape(name)}</p>'
                for name in sorted(loaded)
            )
            or '<p style="color:#8AA6B8;font-size:11px;">当前没有已加载的模型。</p>'
        )
        self.loaded_view.setHtml(loaded_rows)
        self.resource_hint.setText(
            "本机 16GB RAM / 12GB VRAM；7B 大约占 5–7GB。加载前建议关掉 MuMu、浏览器等占内存程序。"
        )
        self._set_buttons()

    def _refresh_failed(self, message: str) -> None:
        self._append_log(f"刷新失败：{message}", "error")
        self._set_buttons()

    def _clear_worker(self, kind: str, worker) -> None:
        if kind == "refresh" and self._refresh_worker is worker:
            self._refresh_worker = None
        if kind == "service" and self._service_worker is worker:
            self._service_worker = None
        if kind == "model" and self._model_worker is worker:
            self._model_worker = None
        if kind == "configure" and self._configure_worker is worker:
            self._configure_worker = None

    def selected_model(self) -> str:
        item = self.model_list.currentItem()
        if item is None:
            return ""
        return str(item.data(Qt.ItemDataRole.UserRole) or "")

    # ------------------------------------------------------------------ actions
    def _choose_drive(self) -> str:
        volumes = [
            volume
            for volume in QStorageInfo.mountedVolumes()
            if volume.isValid() and volume.isReady()
        ]
        if not volumes:
            QMessageBox.warning(self, "没有可用磁盘", "没有检测到可写入的磁盘。")
            return ""
        saved = str(
            QSettings("InkToolbox", "InkToolbox").value(
                "local/models_dir", ""
            )
            or ""
        )
        roots = [volume.rootPath().rstrip("\\/") for volume in volumes]
        labels = [
            f"{root}  ·  剩余 {format_bytes(max(0, volume.bytesAvailable()))}"
            for root, volume in zip(roots, volumes)
        ]
        current = 0
        if saved:
            for index, root in enumerate(roots):
                if saved.lower().startswith(root.lower()):
                    current = index
                    break
        choice, accepted = QInputDialog.getItem(
            self,
            "选择部署磁盘",
            "模型会放到该盘的 InkToolboxModels 文件夹：",
            labels,
            current,
            False,
        )
        if not accepted or not choice:
            return ""
        index = labels.index(choice)
        return roots[index] + "\\"

    def _one_click_setup(self) -> None:
        if self._configure_worker is not None:
            return
        if not self._installed:
            QMessageBox.information(
                self,
                "还没有 Ollama",
                "本机还没有 Ollama。先点「下载 Ollama」安装，再回来一键配置模型。",
            )
            self._open_download()
            return
        overwrite = False
        if self._models:
            answer = QMessageBox.question(
                self,
                "已配置本地模型",
                "你已配置完毕本地模型，是否覆盖？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                return
            overwrite = True
        drive = self._choose_drive()
        if not drive:
            return
        target = str(Path(drive) / "InkToolboxModels" / "ollama")
        answer = QMessageBox.question(
            self,
            "一键下载并配置",
            f"部署磁盘：{drive}\n模型目录：{target}\n\n"
            + (
                "覆盖模式：会先移除旧的 qwen2.5vl:7b / deepseek-r1:7b，"
                "再重新拉取。\n"
                if overwrite
                else ""
            )
            + "将重启 Ollama 并下载：\n"
            "· qwen2.5vl:7b（约 6GB，识屏）\n"
            "· deepseek-r1:7b（约 4.4GB，判断）\n\n"
            "下载完成后会自动配置本地接口。耗时取决于网速，"
            "期间请勿关闭程序。继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._set_buttons(busy=True)
        self._append_log(f"一键下载并配置：{target}")
        worker = ConfigureWorker(
            Path(target),
            overwrite,
            self,
            models=["qwen2.5vl:7b", "deepseek-r1:7b"],
        )
        self._configure_worker = worker
        worker.progress.connect(self._configure_progress)
        worker.done.connect(self._configure_done)
        worker.failed.connect(self._configure_failed)
        worker.finished.connect(lambda w=worker: self._clear_worker("configure", w))
        worker.start()

    def _configure_progress(self, text: str) -> None:
        self.model_hint.setText(text[-160:])
        self._append_log(text)

    def _configure_done(self, path: str) -> None:
        QSettings("InkToolbox", "InkToolbox").setValue("local/models_dir", path)
        os.environ["OLLAMA_MODELS"] = path
        self._append_log(f"本地模型下载并配置完成：{path}", "ok")
        self.model_hint.setText("下载完成，已自动配置本地接口，正在刷新模型列表…")
        self.configured.emit(path)
        self.refresh()

    def _configure_failed(self, message: str) -> None:
        self._append_log(f"一键配置失败：{message}", "error")
        QMessageBox.warning(self, "一键配置失败", message)
        self._set_buttons()

    def start_service(self) -> None:
        if self._service_worker is not None:
            return
        self._set_buttons(busy=True)
        self._append_log("启动 Ollama 服务…")
        worker = ServiceWorker("start", self)
        self._service_worker = worker
        worker.done.connect(self._service_done)
        worker.failed.connect(self._service_failed)
        worker.finished.connect(lambda w=worker: self._clear_worker("service", w))
        worker.start()

    def stop_service(self) -> None:
        if self._service_worker is not None:
            return
        answer = QMessageBox.question(
            self,
            "停止 Ollama",
            "停止服务会卸载所有模型，并释放显存。确定？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        self._set_buttons(busy=True)
        self._append_log("停止 Ollama 服务…")
        worker = ServiceWorker("stop", self)
        self._service_worker = worker
        worker.done.connect(self._service_done)
        worker.failed.connect(self._service_failed)
        worker.finished.connect(lambda w=worker: self._clear_worker("service", w))
        worker.start()

    def _service_done(self, action: str) -> None:
        self._append_log("Ollama 服务已启动。" if action == "start" else "Ollama 服务已停止。", "ok")
        self.refresh()

    def _service_failed(self, message: str) -> None:
        self._append_log(f"服务操作失败：{message}", "error")
        self._set_buttons()

    def load_selected(self) -> None:
        model = self.selected_model()
        if not model or self._model_worker is not None:
            return
        self._set_buttons(busy=True)
        self._append_log(f"加载模型 {model}…（可能需要十几秒）")
        worker = ModelWorker("load", model, self)
        self._model_worker = worker
        worker.done.connect(self._model_done)
        worker.failed.connect(self._model_failed)
        worker.finished.connect(lambda w=worker: self._clear_worker("model", w))
        worker.start()

    def unload_selected(self) -> None:
        model = self.selected_model()
        if not model or self._model_worker is not None:
            return
        self._set_buttons(busy=True)
        self._append_log(f"卸载模型 {model}…")
        worker = ModelWorker("unload", model, self)
        self._model_worker = worker
        worker.done.connect(self._model_done)
        worker.failed.connect(self._model_failed)
        worker.finished.connect(lambda w=worker: self._clear_worker("model", w))
        worker.start()

    def _model_done(self, action: str, model: str) -> None:
        self._append_log(
            f"模型 {model} 已加载。" if action == "load" else f"模型 {model} 已卸载。",
            "ok",
        )
        self.refresh()

    def _model_failed(self, message: str) -> None:
        self._append_log(f"模型操作失败：{message}", "error")
        self._set_buttons()

    def _open_folder(self) -> None:
        folder = model_folder()
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _open_download(self) -> None:
        QDesktopServices.openUrl(QUrl("https://ollama.com/download"))

    def on_shown(self) -> None:
        self._timer.start()
        self.refresh()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._timer.start()
        self.refresh()

    def hideEvent(self, event) -> None:
        self._timer.stop()
        super().hideEvent(event)

    def shutdown(self) -> None:
        self._timer.stop()
        if self._configure_worker is not None:
            self._configure_worker.stop()
            self._configure_worker = None
        for worker in (self._refresh_worker, self._service_worker, self._model_worker):
            if worker and worker.isRunning():
                worker.terminate()
                worker.wait(1000)
