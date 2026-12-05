"""Watch the quiz screen for a new question and keep exactly one screenshot."""

from __future__ import annotations

import os
import re
import threading
import time
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, Qt, QThread, Signal
from PySide6.QtGui import QImage

from .backend import data_dir, run_adb


def _image_hash(png: bytes) -> int | None:
    image = QImage.fromData(png)
    if image.isNull():
        return None
    width = image.width()
    height = image.height()
    # Ignore the status bar / exam timer at the top and the navigation area
    # at the bottom. Only the question body participates in change detection.
    top = int(height * 0.14)
    bottom = int(height * 0.88)
    cropped = image.copy(0, top, width, max(1, bottom - top))
    small = cropped.scaled(
        32,
        32,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    ).convertToFormat(QImage.Format.Format_Grayscale8)
    try:
        data = bytes(small.constBits())
    except Exception:
        return None
    stride = small.bytesPerLine()
    values: list[int] = []
    for y in range(small.height()):
        row = data[y * stride : y * stride + small.width()]
        values.extend(row)
    if not values:
        return None
    average = sum(values) / len(values)
    bits = 0
    for value in values:
        bits = (bits << 1) | (1 if value >= average else 0)
    return bits


def _distance(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def _api_image(png: bytes, max_width: int = 900) -> tuple[bytes, str]:
    """Shrink the screenshot for the vision API.

    qwen2.5vl on Ollama defaults to a 4096-token context; a full 1080x2392
    phone screenshot is ~4000 image tokens by itself. 900 px wide keeps the
    question text readable while leaving room for the prompt and answer.
    """
    image = QImage.fromData(png)
    if image.isNull():
        return png, "image/png"
    if image.width() > max_width:
        image = image.scaledToWidth(
            max_width,
            Qt.TransformationMode.SmoothTransformation,
        )
    buffer = QByteArray()
    device = QBuffer(buffer)
    device.open(QBuffer.OpenModeFlag.WriteOnly)
    ok = image.save(device, "JPEG", 86)
    device.close()
    if ok and buffer.size() > 0:
        return bytes(buffer), "image/jpeg"
    return png, "image/png"


class QuestionWatchWorker(QThread):
    status = Signal(str)
    new_question = Signal(bytes, str)
    failed = Signal(str)

    def __init__(self, serial: str, folder: Path, interval: float = 1.0, parent=None):
        super().__init__(parent)
        self.serial = serial
        self.folder = folder
        self.interval = max(0.6, float(interval))
        self.folder.mkdir(parents=True, exist_ok=True)
        self.target = self.folder / "current_question.png"
        self._stop = threading.Event()
        self._last_hash: int | None = None
        self._pending_hash: int | None = None
        self._pending_frames = 0
        self._last_saved = 0.0
        self._force = threading.Event()
        self._paused = threading.Event()

    def force_next(self) -> None:
        """Force the next frame to be accepted (used after a page flip)."""
        self._force.set()

    def pause(self) -> None:
        """Freeze capture while the answer click is being reviewed."""
        self._paused.set()

    def resume(self) -> None:
        self._paused.clear()

    @property
    def paused(self) -> bool:
        return self._paused.is_set()

    def stop(self) -> None:
        self._stop.set()
        if not self.wait(2500):
            self.terminate()
            self.wait(600)

    def _save(self, png: bytes) -> str:
        temp = self.folder / "current_question.tmp"
        temp.write_bytes(png)
        os.replace(temp, self.target)
        # The user explicitly wants exactly one current screenshot.
        for old in self.folder.glob("*.png"):
            if old != self.target:
                try:
                    old.unlink()
                except OSError:
                    pass
        return str(self.target)

    def _accept(self, png: bytes, digest: int) -> None:
        path = self._save(png)
        self._last_hash = digest
        self._last_saved = time.time()
        self.new_question.emit(png, path)
        self.status.emit("已捕获新题 · 只保留当前截图")

    def run(self) -> None:
        while not self._stop.is_set():
            if self._paused.is_set():
                self._stop.wait(self.interval)
                continue
            try:
                png = run_adb(
                    ["exec-out", "screencap", "-p"],
                    serial=self.serial,
                    timeout=18,
                    binary=True,
                )
                if not png.startswith(b"\x89PNG"):
                    raise RuntimeError("截屏数据不是 PNG")
                digest = _image_hash(png)
                if digest is None:
                    raise RuntimeError("截屏无法解析")
                if self._force.is_set():
                    self._force.clear()
                    self._accept(png, digest)
                elif self._last_hash is None:
                    self._accept(png, digest)
                else:
                    change = _distance(digest, self._last_hash)
                    # Average-hash distance is small when only the question
                    # text changes on an otherwise white page. 42 was too high
                    # and silently missed real questions.
                    if change >= 14:
                        if self._pending_hash is None:
                            self._pending_hash = digest
                            self._pending_frames = 1
                        elif _distance(digest, self._pending_hash) <= 8:
                            self._pending_frames += 1
                        else:
                            self._pending_hash = digest
                            self._pending_frames = 1
                    elif self._pending_hash is not None:
                        # The screen settled after a real question change.
                        if _distance(digest, self._pending_hash) <= 8:
                            self._pending_frames += 1
                        else:
                            self._pending_hash = digest
                            self._pending_frames = 1
                    if (
                        self._pending_hash is not None
                        and self._pending_frames >= 2
                        and time.time() - self._last_saved >= 0.8
                    ):
                        accepted = self._pending_hash
                        self._pending_hash = None
                        self._pending_frames = 0
                        self._accept(png, accepted)
                if self._last_saved == 0:
                    self.status.emit("等待题目变化…")
            except Exception as exc:  # noqa: BLE001
                self.failed.emit(str(exc))
                self.status.emit("截屏失败 · 继续监听")
            self._stop.wait(self.interval)


SHORT_PROMPT = """请只看这张答题截图，不要解释：
只输出一行：答案：A（单选）或多选完整字母，如 ABCEF
如果看不到题目，回复：未识别到题目。"""

MULTI_PROMPT = """这是多选题。不要解释，只输出一行完整答案：
答案：ABF
必须给出全部正确字母，不要只给第一个。"""

COORD_PROMPT = """只做选项定位，不要解题、不要解释。
请按实际存在的选项输出文字框，每行一个：
A: x1,y1,x2,y2
B: x1,y1,x2,y2
C: x1,y1,x2,y2
D: x1,y1,x2,y2
E: x1,y1,x2,y2
F: x1,y1,x2,y2
G: x1,y1,x2,y2
H: x1,y1,x2,y2
坐标按截图宽高归一化到 0-1000。两个选项就只输出 A/B。"""


class WatchAnalyzeWorker(QThread):
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, png: bytes, config, prompt: str, parent=None):
        super().__init__(parent)
        self.png = png
        self.config = config
        self.prompt = prompt

    def run(self) -> None:
        try:
            from .ai_client import analyze_image

            image_bytes, mime = _api_image(self.png)
            try:
                text = analyze_image(
                    image_bytes,
                    self.prompt,
                    self.config,
                    mime=mime,
                    max_tokens=900,
                )
            except Exception as exc:  # noqa: BLE001
                # Some local models still run with a 2048/4096 context. Retry
                # once with a smaller image before surfacing the error.
                if "context" not in str(exc).lower() and "400" not in str(exc):
                    raise
                image_bytes, mime = _api_image(self.png, 700)
                text = analyze_image(
                    image_bytes,
                    self.prompt,
                    self.config,
                    mime=mime,
                    max_tokens=900,
                )

            # A verbose prompt sometimes makes the small local model answer
            # "未识别到题目" or omit the answer. Ask once more, very briefly.
            if (
                not text.strip()
                or "未识别" in text
                or re.search(r"答案\s*[:：]", text) is None
            ):
                try:
                    retry = analyze_image(
                        image_bytes,
                        SHORT_PROMPT,
                        self.config,
                        mime=mime,
                        max_tokens=120,
                    )
                except Exception:  # noqa: BLE001
                    retry = ""
                if retry.strip() and "未识别" not in retry:
                    text = retry

            # Multi-select questions are often answered with only the first
            # letter by the small local model; ask once for the full set.
            if "多选" in (text or ""):
                answers = re.findall(
                    r"答案\s*[:：]\s*([A-Ha-h,，、/\s]*)",
                    text or "",
                )
                letters = set()
                if answers:
                    letters = set(re.findall(r"[A-H]", answers[-1].upper()))
                if len(letters) < 2:
                    try:
                        multi = analyze_image(
                            image_bytes,
                            MULTI_PROMPT,
                            self.config,
                            mime=mime,
                            max_tokens=60,
                        )
                    except Exception:  # noqa: BLE001
                        multi = ""
                    if "答案" in multi:
                        text = f"{text}\n{multi}"

            # The answer is often returned without reliable coordinates.
            # A focused second pass asking only for boxes is much more likely
            # to give us A–D than the combined OCR/answer prompt.
            answer_matches = re.findall(
                r"答案\s*[:：]\s*([A-Ha-h])",
                text or "",
            )
            answer_letter = (
                answer_matches[-1].upper() if answer_matches else ""
            )
            box_letters = set(
                re.findall(
                    r"(?m)^\s*(?:\d+\s*[.、)]\s*)?([A-H])\s*[:：]\s*"
                    r"\d+(?:\.\d+)?\s*[,，]\s*\d+(?:\.\d+)?\s*[,，]\s*"
                    r"\d+(?:\.\d+)?\s*[,，]\s*\d+(?:\.\d+)?",
                    text or "",
                )
            )
            if len(box_letters) < 2 or (
                answer_letter and answer_letter not in box_letters
            ):
                try:
                    coords = analyze_image(
                        image_bytes,
                        COORD_PROMPT,
                        self.config,
                        mime=mime,
                        max_tokens=320,
                    )
                except Exception:  # noqa: BLE001
                    coords = ""
                if "A" in coords or "B" in coords:
                    text = f"{text}\n{coords}"
            self.done.emit(text)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
