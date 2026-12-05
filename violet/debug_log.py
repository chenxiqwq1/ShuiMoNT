"""Desktop debug log used by the sidebar debug switch."""

from __future__ import annotations

import platform
import re
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QStandardPaths


PREFIX = "ShuiMoNT——"


def desktop_directory() -> Path:
    location = QStandardPaths.writableLocation(
        QStandardPaths.StandardLocation.DesktopLocation
    )
    if location:
        return Path(location)
    return Path.home() / "Desktop"


def _redact(text: str) -> str:
    text = re.sub(r"sk-[A-Za-z0-9_\-]{6,}", "sk-***", text)
    text = re.sub(r"(?i)bearer\s+\S+", "Bearer ***", text)
    return text


class DebugLogger:
    def __init__(self, directory: Path | None = None):
        self._directory = directory
        self._path: Path | None = None
        self._handle = None
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return self._handle is not None

    @property
    def path(self) -> Path | None:
        return self._path

    def enable(self) -> Path:
        with self._lock:
            if self._handle is not None and self._path is not None:
                return self._path
            directory = self._directory or desktop_directory()
            directory.mkdir(parents=True, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            path = directory / f"{PREFIX}{stamp}.log"
            if path.exists():
                path = directory / f"{PREFIX}{stamp}-{time.time_ns() % 100000}.log"
            self._handle = path.open("w", encoding="utf-8-sig", buffering=1)
            self._path = path
            self._write_header()
            return path

    def _write_header(self) -> None:
        from . import __version__

        self._write("INFO", f"{PREFIX}debug log")
        self._write("INFO", f"ShuiMoNT {__version__}")
        self._write("INFO", f"OS: {platform.platform()}")
        self._write("INFO", f"Python: {sys.version.split()[0]}")
        try:
            import PySide6

            self._write("INFO", f"PySide6: {PySide6.__version__}")
        except Exception:  # noqa: BLE001
            pass
        self._write("INFO", f"Executable: {sys.executable}")
        self._write("INFO", "---- session ----")

    def _write(self, level: str, text: str) -> None:
        if self._handle is None:
            return
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
        for line in str(text).splitlines() or [""]:
            self._handle.write(f"[{stamp}] [{level.upper()}] {_redact(line)}\n")
        self._handle.flush()

    def log(self, level: str, text: str) -> None:
        with self._lock:
            self._write(level, text)

    def info(self, text: str) -> None:
        self.log("INFO", text)

    def warn(self, text: str) -> None:
        self.log("WARN", text)

    def error(self, text: str) -> None:
        self.log("ERROR", text)

    def close(self) -> None:
        with self._lock:
            if self._handle is None:
                return
            self._write("INFO", "---- debug log closed ----")
            self._handle.close()
            self._handle = None
