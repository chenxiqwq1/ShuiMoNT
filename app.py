"""Entry point for ShuiMoNT（水墨NT）."""

from __future__ import annotations

import ctypes
import json
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QIcon, QPalette
from PySide6.QtWidgets import QApplication

from violet import __version__
from violet.backend import data_dir, find_window_for_pid, list_devices, resource_path, window_rect
from violet.cleanup import CleanupDialog, CleanupWorker
from violet.icons import svg_icon
from violet.main_window import MainWindow
from violet.startup_reveal import BREATHE_MS, FADE_IN_MS, StartupReveal
from violet.wordmark import HOLD_MS, TOTAL_MS, ShuiMoNT


def _set_app_id() -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "ShuiMoNT.ShuiMoNT.1"
        )
    except Exception:
        pass


def _install_excepthook() -> None:
    log_path = data_dir() / "logs" / "crash.log"

    def hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            with log_path.open("a", encoding="utf-8") as handle:
                handle.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}]\n{text}\n")
        except OSError:
            pass
        sys.__excepthook__(exc_type, exc, tb)

    sys.excepthook = hook


def main() -> int:
    _install_excepthook()
    _set_app_id()
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(sys.argv)
    app.setApplicationName("ShuiMoNT")
    app.setApplicationDisplayName("水墨NT")
    app.setOrganizationName("InkToolbox")
    app.setApplicationVersion(__version__)
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))

    palette = app.palette()
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#2f7cf6"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.Window, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
    app.setPalette(palette)
    icon_path = resource_path("assets/app.ico")
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))
    else:
        app.setWindowIcon(svg_icon("phone", "#9b6cba", 64, 1.5))

    # Closing the main process launches this short-lived companion. It owns
    # its own window, so the glass cleanup panel appears after the main window
    # has gone away instead of blocking the close.
    if "--cleanup" in sys.argv[1:]:
        dialog = CleanupDialog()
        worker = CleanupWorker(data_dir(), app)

        def cleanup_done(count: int, errors: list) -> None:
            dialog.finish(count, errors)
            QTimer.singleShot(900, app.quit)

        worker.progress.connect(dialog.update_progress)
        worker.completed.connect(cleanup_done)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        QTimer.singleShot(700, worker.start)
        return app.exec()

    window = MainWindow()
    window._headless = any(
        flag in sys.argv[1:]
        for flag in ("--screenshot", "--ai-screenshot", "--smoke-test")
    )
    if window._headless:
        window.show()
    else:
        splash = ShuiMoNT(frameless=True, fullscreen=True)
        window._splash = splash
        splash.show()

        def reveal_main() -> None:
            window._startup_reveal_active = True
            overlay = StartupReveal()
            window._startup_overlay = overlay
            overlay.show()
            window.show()
            window.prepare_startup_reveal()
            overlay.raise_()
            overlay.start()

            def close_splash() -> None:
                splash.close()

            QTimer.singleShot(FADE_IN_MS + 30, close_splash)
            QTimer.singleShot(
                BREATHE_MS + 180, window.play_startup_reveal_content
            )

            def finish_reveal() -> None:
                window.finish_startup_reveal()
                overlay.close()

            overlay.finished.connect(finish_reveal)

        QTimer.singleShot(TOTAL_MS + HOLD_MS + 80, reveal_main)

    screenshot_path: str | None = None
    args = sys.argv[1:]
    if "--screenshot" in args:
        index = args.index("--screenshot")
        if index + 1 < len(args):
            screenshot_path = args[index + 1]

    if screenshot_path:
        target = Path(screenshot_path)

        def save_and_quit() -> None:
            target.parent.mkdir(parents=True, exist_ok=True)
            window.grab().save(str(target), "PNG")
            print(str(target))
            app.quit()

        QTimer.singleShot(3200, save_and_quit)
    elif "--ai-screenshot" in args:
        index = args.index("--ai-screenshot")
        target = Path(args[index + 1]) if index + 1 < len(args) else data_dir() / "ai-page.png"

        def show_ai() -> None:
            window._show_ai_hub()
            window.ai_hub.show_screen()

        def save_ai_and_quit() -> None:
            target.parent.mkdir(parents=True, exist_ok=True)
            window.grab().save(str(target), "PNG")
            print(str(target))
            app.quit()

        QTimer.singleShot(700, show_ai)
        QTimer.singleShot(1600, save_ai_and_quit)
    elif "--smoke-test" in args:
        index = args.index("--smoke-test")
        target_dir = Path(args[index + 1]) if index + 1 < len(args) else data_dir() / "smoke"
        target_dir.mkdir(parents=True, exist_ok=True)
        result: dict = {}

        def smoke_start() -> None:
            try:
                devices = list_devices()
                result["devices"] = [(d.serial, d.state, d.model) for d in devices]
                window._on_devices(devices)
                result["start_enabled"] = window.start_btn.isEnabled()
                window.start_btn.click()
            except Exception as exc:  # noqa: BLE001
                result["start_error"] = repr(exc)

        def smoke_capture() -> None:
            try:
                result["running"] = window.controller.running
                result["pid"] = window.controller.pid
                hwnd = find_window_for_pid(window.controller.pid) if window.controller.pid else 0
                result["hwnd"] = hwnd
                result["rect"] = window_rect(hwnd) if hwnd else None
                result["virtual_bar"] = window.virtual_bar.isVisible()
                screen = QGuiApplication.primaryScreen()
                if screen:
                    screen.grabWindow(0).save(str(target_dir / "smoke-screen.png"), "PNG")
            except Exception as exc:  # noqa: BLE001
                result["capture_error"] = repr(exc)

        def smoke_write() -> None:
            (target_dir / "smoke-result.json").write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
            )

        def smoke_stop() -> None:
            window.stop_btn.click()
            QTimer.singleShot(1800, smoke_write)

        QTimer.singleShot(2600, smoke_start)
        QTimer.singleShot(7600, smoke_capture)
        QTimer.singleShot(9600, smoke_stop)
        QTimer.singleShot(13500, app.quit)
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
