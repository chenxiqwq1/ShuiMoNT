"""ADB / scrcpy integration and small Windows window helpers."""

from __future__ import annotations

import ctypes
import os
import re
import subprocess
import sys
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


# --------------------------------------------------------------------------- paths
def _resource_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


def _external_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


RESOURCE_ROOT = _resource_root()
EXTERNAL_ROOT = _external_root()


def resource_path(relative: str) -> Path:
    external = EXTERNAL_ROOT / relative
    if external.exists():
        return external
    return RESOURCE_ROOT / relative


TOOLS_DIR = resource_path("tools/scrcpy")
ADB_PATH = TOOLS_DIR / "adb.exe"
SCRCPY_PATH = TOOLS_DIR / "scrcpy.exe"


def data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    path = Path(base) / "InkToolbox"
    path.mkdir(parents=True, exist_ok=True)
    return path


def pictures_dir() -> Path:
    candidates = []
    userprofile = os.environ.get("USERPROFILE")
    if userprofile:
        candidates.append(Path(userprofile) / "Pictures")
    candidates.append(Path.home() / "Pictures")
    for parent in candidates:
        if parent.exists():
            path = parent / "ShuiMoNT"
            path.mkdir(parents=True, exist_ok=True)
            return path
    path = data_dir() / "Screenshots"
    path.mkdir(parents=True, exist_ok=True)
    return path


# --------------------------------------------------------------------------- adb
class AdbError(RuntimeError):
    pass


def _adb_command(args: Iterable[str], serial: str | None = None) -> list[str]:
    cmd = [str(ADB_PATH)]
    if serial:
        cmd += ["-s", serial]
    cmd += [str(a) for a in args]
    return cmd


def run_adb(
    args: Iterable[str],
    serial: str | None = None,
    timeout: float = 12.0,
    binary: bool = False,
):
    if not ADB_PATH.exists():
        raise AdbError("未找到 adb.exe，请确认 tools\\scrcpy 目录完整。")
    cmd = _adb_command(args, serial)
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            creationflags=CREATE_NO_WINDOW,
        )
    except subprocess.TimeoutExpired as exc:
        raise AdbError(f"adb 命令超时：{' '.join(cmd[1:])}") from exc
    except OSError as exc:
        raise AdbError(f"无法运行 adb：{exc}") from exc
    if binary:
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", "replace").strip()
            raise AdbError(err or f"adb 返回错误码 {proc.returncode}")
        return proc.stdout
    out = proc.stdout.decode("utf-8", "replace").strip()
    err = proc.stderr.decode("utf-8", "replace").strip()
    if proc.returncode != 0:
        raise AdbError(err or out or f"adb 返回错误码 {proc.returncode}")
    return out


@dataclass
class Device:
    serial: str
    state: str
    model: str = ""
    product: str = ""
    device: str = ""
    transport: str = ""

    @property
    def online(self) -> bool:
        return self.state == "device"

    @property
    def display_name(self) -> str:
        return self.model or self.product or self.device or self.serial

    @property
    def state_text(self) -> str:
        return {
            "device": "已连接",
            "unauthorized": "未授权",
            "offline": "离线",
            "no permissions": "无权限",
        }.get(self.state, self.state)


def list_devices() -> list[Device]:
    output = run_adb(["devices", "-l"], timeout=8.0)
    devices: list[Device] = []
    for line in output.splitlines():
        line = line.strip()
        if not line or line.startswith("List of devices") or line.startswith("*"):
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        attrs: dict[str, str] = {}
        for token in parts[2:]:
            if ":" in token:
                key, value = token.split(":", 1)
                attrs[key] = value
        devices.append(
            Device(
                serial=serial,
                state=state,
                model=attrs.get("model", ""),
                product=attrs.get("product", ""),
                device=attrs.get("device", ""),
                transport=attrs.get("transport_id", ""),
            )
        )
    return devices


def getprop(serial: str, prop: str, timeout: float = 6.0) -> str:
    return run_adb(["shell", "getprop", prop], serial=serial, timeout=timeout).strip()


@dataclass
class DeviceInfo:
    serial: str
    model: str = ""
    android: str = ""
    slot: str = ""
    codename: str = ""
    build: str = ""
    width: int = 1080
    height: int = 1920
    unlocked: bool | None = None
    battery_temp: float | None = None
    battery_level: int | None = None
    storage_available_gb: float | None = None

    @classmethod
    def fetch(cls, serial: str, needed: set[str] | None = None) -> "DeviceInfo":
        needed = needed or set()
        info = cls(serial=serial)
        info.model = getprop(serial, "ro.product.model")
        info.android = getprop(serial, "ro.build.version.release")
        info.slot = getprop(serial, "ro.boot.slot_suffix")
        info.codename = getprop(serial, "ro.product.device")
        info.build = getprop(serial, "ro.build.display.id")

        try:
            size_text = run_adb(["shell", "wm", "size"], serial=serial, timeout=6.0)
            sizes = re.findall(r"(\d+)\s*x\s*(\d+)", size_text)
            if sizes:
                info.width, info.height = (int(v) for v in sizes[-1])
        except AdbError:
            pass

        if "unlock" in needed:
            try:
                policy = run_adb(
                    ["shell", "dumpsys window policy"], serial=serial, timeout=8.0
                )
                match = re.search(r"mInputRestricted=(true|false)", policy)
                if match:
                    info.unlocked = match.group(1) == "false"
            except AdbError:
                pass

        if {"battery_temp", "battery_level"} & needed:
            try:
                battery = run_adb(["shell", "dumpsys battery"], serial=serial, timeout=6.0)
                m = re.search(r"^\s*level:\s*(\d+)", battery, re.M)
                if m:
                    info.battery_level = int(m.group(1))
                m = re.search(r"^\s*temperature:\s*(-?\d+)", battery, re.M)
                if m:
                    info.battery_temp = int(m.group(1)) / 10.0
            except AdbError:
                pass

        if "storage" in needed:
            try:
                df = run_adb(["shell", "df", "-k", "/data"], serial=serial, timeout=6.0)
                lines = [ln.split() for ln in df.splitlines() if ln.strip()]
                for fields in reversed(lines):
                    if len(fields) >= 4 and fields[3].isdigit():
                        info.storage_available_gb = int(fields[3]) / 1024 / 1024
                        break
            except AdbError:
                pass
        return info


def build_title(info: DeviceInfo, checked: dict[str, bool]) -> str:
    parts: list[str] = []
    if checked.get("device_name") and info.model:
        parts.append(info.model)
    if checked.get("slot") and info.slot:
        slot = info.slot.replace("_", "").upper()
        if slot:
            parts.append(f"槽位{slot}")
    if checked.get("android") and info.android:
        parts.append(f"安卓{info.android}")
    if checked.get("serial") and info.serial:
        parts.append(f"序列号{info.serial}")
    if checked.get("codename") and info.codename:
        parts.append(f"代号{info.codename}")
    if checked.get("build") and info.build:
        parts.append(f"版本{info.build}")
    if checked.get("unlock") and info.unlocked is not None:
        parts.append("已解锁" if info.unlocked else "已锁定")
    if checked.get("battery_temp") and info.battery_temp is not None:
        parts.append(f"电池{info.battery_temp:.1f}℃")
    if checked.get("battery_level") and info.battery_level is not None:
        parts.append(f"电量{info.battery_level}%")
    if checked.get("storage") and info.storage_available_gb is not None:
        parts.append(f"可用{info.storage_available_gb:.1f}GB")
    title = "_".join(part for part in parts if part)
    title = re.sub(r"[\r\n\t]+", " ", title).strip()
    return title[:240] or "紫罗兰投屏"


def compute_max_size(info: DeviceInfo, size_mode: str, custom_w: int, custom_h: int) -> int:
    if size_mode == "custom":
        candidates = [v for v in (custom_w, custom_h) if v > 0]
        value = min(candidates) if candidates else info.width
    else:
        try:
            percent = int(size_mode)
        except ValueError:
            percent = 90
        value = int(info.width * percent / 100)
    return max(320, min(1920, int(value)))


# --------------------------------------------------------------------------- scrcpy
@dataclass
class MirrorOptions:
    bitrate_mbps: int = 8
    max_fps: int = 60
    max_size: int = 972
    stay_awake: bool = True
    always_on_top: bool = False
    fullscreen: bool = False
    clipboard: bool = True


def scrcpy_command(serial: str, title: str, options: MirrorOptions) -> list[str]:
    command = [
        str(SCRCPY_PATH),
        "-s",
        serial,
        "--window-title",
        title,
        "--video-bit-rate",
        f"{options.bitrate_mbps}M",
        "--max-fps",
        str(options.max_fps),
        "--max-size",
        str(options.max_size),
    ]
    if options.stay_awake:
        command.append("--stay-awake")
    if options.always_on_top:
        command.append("--always-on-top")
    if options.fullscreen:
        command.append("--fullscreen")
    command.append("--no-audio")
    if not options.clipboard:
        command.append("--no-clipboard-autosync")
    return command


def quote_command(command: list[str]) -> str:
    return subprocess.list2cmdline(command)


class ScrcpyController(QObject):
    log = Signal(str, str)
    state_changed = Signal(bool)
    started = Signal()
    finished = Signal(int)

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.proc: QProcess | None = None
        self._buffer = ""
        self._stopping = False
        self._command: list[str] = []

    @property
    def running(self) -> bool:
        return bool(self.proc and self.proc.state() != QProcess.ProcessState.NotRunning)

    @property
    def pid(self) -> int:
        if not self.proc:
            return 0
        return int(self.proc.processId())

    def start(self, info: DeviceInfo, options: MirrorOptions, title: str) -> bool:
        if self.running:
            return False
        if not SCRCPY_PATH.exists():
            self.log.emit("未找到 scrcpy.exe，请确认 tools\\scrcpy 目录完整。", "error")
            return False
        self._command = scrcpy_command(info.serial, title, options)
        self._buffer = ""
        self._stopping = False

        proc = QProcess(self)
        proc.setWorkingDirectory(str(TOOLS_DIR))
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("ADB", str(ADB_PATH))
        proc.setProcessEnvironment(env)
        proc.started.connect(self._on_started)
        proc.readyReadStandardOutput.connect(self._read_output)
        proc.finished.connect(self._on_finished)
        proc.errorOccurred.connect(self._on_error)
        self.proc = proc
        proc.start(str(SCRCPY_PATH), self._command[1:])
        if not proc.waitForStarted(4000):
            self.log.emit(f"scrcpy 启动失败：{proc.errorString()}", "error")
            self.proc = None
            return False
        return True

    def _on_started(self) -> None:
        self.log.emit("scrcpy 已启动，正在建立视频流...", "muted")
        self.state_changed.emit(True)
        self.started.emit()

    def _read_output(self) -> None:
        if not self.proc:
            return
        data = bytes(self.proc.readAllStandardOutput()).decode("utf-8", "replace")
        if not data:
            return
        self._buffer += data.replace("\r\n", "\n").replace("\r", "\n")
        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            line = line.strip()
            if line:
                self._emit_line(line)

    def _emit_line(self, line: str) -> None:
        level = "normal"
        if re.search(r"\bERROR\b|error:|failed", line, re.I):
            level = "error"
        elif re.search(r"\bWARN\b|warning:", line, re.I):
            level = "warn"
        elif line.startswith("INFO:") or line.startswith("[server] INFO:"):
            level = "muted"
        self.log.emit(line, level)

    def _on_error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.ProcessError.FailedToStart:
            self.log.emit("无法启动 scrcpy，请检查杀毒软件是否拦截。", "error")
            self.proc = None
            self.state_changed.emit(False)

    def _on_finished(self, code: int, _status: QProcess.ExitStatus) -> None:
        if self._buffer.strip():
            for line in self._buffer.splitlines():
                if line.strip():
                    self._emit_line(line.strip())
        self._buffer = ""
        if self._stopping:
            self.log.emit("scrcpy 进程已退出。", "muted")
        elif code == 0:
            self.log.emit("scrcpy 进程已退出。", "muted")
        else:
            self.log.emit(f"scrcpy 进程已退出（代码 {code}）。", "warn")
        self.proc = None
        self.state_changed.emit(False)
        self.finished.emit(code)

    def stop(self) -> None:
        if not self.proc or self.proc.state() == QProcess.ProcessState.NotRunning:
            return
        self._stopping = True
        self.log.emit("正在结束投屏...", "muted")
        self.proc.terminate()
        QTimer.singleShot(1300, self._kill_if_running)

    def _kill_if_running(self) -> None:
        if self.proc and self.proc.state() != QProcess.ProcessState.NotRunning:
            self.proc.kill()

    def shutdown(self) -> None:
        if not self.proc:
            return
        self._stopping = True
        if self.proc.state() != QProcess.ProcessState.NotRunning:
            self.proc.kill()
            self.proc.waitForFinished(1200)


# --------------------------------------------------------------------------- Windows helpers
if os.name == "nt":
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
else:  # pragma: no cover - the app targets Windows
    _user32 = None
    _EnumWindowsProc = None


def find_window_for_pid(pid: int) -> int:
    """Return the largest visible top-level window owned by *pid*."""
    if os.name != "nt" or not pid:
        return 0
    found: list[tuple[int, int]] = []

    @_EnumWindowsProc
    def callback(hwnd, _lparam):
        if not _user32.IsWindowVisible(hwnd):
            return True
        owner = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value != pid:
            return True
        rect = wintypes.RECT()
        if not _user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return True
        area = max(0, rect.right - rect.left) * max(0, rect.bottom - rect.top)
        if area > 0:
            found.append((area, int(hwnd)))
        return True

    _user32.EnumWindows(callback, 0)
    return max(found)[1] if found else 0


def window_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    if os.name != "nt" or not hwnd:
        return None
    rect = wintypes.RECT()
    if not _user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


def window_alive(hwnd: int) -> bool:
    if os.name != "nt" or not hwnd:
        return False
    return bool(_user32.IsWindow(hwnd))


def window_minimized(hwnd: int) -> bool:
    if os.name != "nt" or not hwnd:
        return True
    return bool(_user32.IsIconic(hwnd))
