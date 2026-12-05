"""Phone quiz answering through UIAutomator XML + input tap."""

from __future__ import annotations

import hashlib
import html
import json
import random
import re
import time

from PySide6.QtCore import QSettings, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from .ai_client import AIConfig, analyze_image, complete_text
from .ai_discovery import is_local_url, is_vision_model, scan_local_services
from .backend import data_dir, run_adb
from .icons import svg_icon
from .quiz import QuizSnapshot, strategy_for
from .quiz.strategies.judge import JUDGE_PROMPT as JUDGE_TEXT_PROMPT
from .quiz.strategies.multi import MULTI_PROMPT as MULTI_TEXT_PROMPT
from .quiz.strategies.single import SINGLE_PROMPT as SINGLE_TEXT_PROMPT
from .quiz_watch import QuestionWatchWorker, WatchAnalyzeWorker, _api_image
from .sim_human import SimHumanDialog
from .ui_automation import (
    QuizDump,
    QuizOption,
    UiError,
    answer_prompt,
    dump_quiz,
    node_debug_lines,
    parse_answer,
    tap_option,
)
from .widgets import (
    GlassCard,
    GlassCheckListDialog,
    GlassSelect,
    GradientLabel,
    SegmentedControl,
)


class VerifyWorker(QThread):
    done = Signal(str)
    failed = Signal(str)

    def __init__(self, png: bytes, config, parent=None):
        super().__init__(parent)
        self.png = png
        self.config = config

    def run(self) -> None:
        try:
            image_bytes, mime = _api_image(self.png, 900)
            text = analyze_image(
                image_bytes,
                VERIFY_PROMPT,
                self.config,
                mime=mime,
                max_tokens=120,
            )
            self.done.emit(text)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class DumpWorker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, serial: str, parent=None):
        super().__init__(parent)
        self.serial = serial

    def run(self) -> None:
        try:
            self.done.emit(dump_quiz(self.serial))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class AnswerWorker(QThread):
    done = Signal(str)
    failed = Signal(str)

    def __init__(
        self, prompt: str, config: AIConfig, parent=None, max_tokens: int = 80
    ):
        super().__init__(parent)
        self.prompt = prompt
        self.config = config
        self.max_tokens = max_tokens

    def run(self) -> None:
        try:
            self.done.emit(
                complete_text(self.prompt, self.config, max_tokens=self.max_tokens)
            )
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


OPTION_LETTERS = "ABCDEFGH"

VERIFY_PROMPT = """这是已经点击过答案的答题截图。不要解题，也不要看解析、计时器或文字颜色。
只看每个选项最左侧的圆形选择标记：
- 实心蓝色、蓝色带勾、或明显填充 = 已选；
- 空心圆、灰色圆、只有字母 = 未选。
注意多选题可能有多个实心圆。只输出一行：
已选：A
或
已选：AB
或
已选：无
不要解释。"""

WATCH_PROMPT = """这是手机答题界面的截图。请只识别题目内容，不要描述状态栏、计时器或广告：
1. 题干文字；
2. 题型：单选 / 多选 / 判断；
3. 选项数量：N（判断题/只有两个选项时写 2，普通四选一写 4，最多 8 个）；
4. 按从上到下给出每个实际存在的选项，每行一个：
A: x1,y1,x2,y2
B: x1,y1,x2,y2
C: x1,y1,x2,y2
D: x1,y1,x2,y2
E: x1,y1,x2,y2
F: x1,y1,x2,y2
G: x1,y1,x2,y2
H: x1,y1,x2,y2
5. 答案：X（多选连写，例如 AB / ACD / ABCEF；多选题必须给全部字母；判断题只能写 A=正确 或 B=错误）
6. 解析：一句话说明为什么选它
7. 置信度：高 / 中 / 低

作答前先在内部逐项判断每个选项是否正确；多选题必须逐项核对全部选项，不能因为只看到几个关键词就漏项。
只给实际存在的选项，两个选项就只给 A/B。坐标按截图宽高归一化到 0-1000。
如果截图里没有题目，只回复：未识别到题目。"""

RECHECK_PROMPT = """这是同一道答题截图。第一次答案是：{answer}。
请独立重新读题、逐个选项核对，特别检查多选题是否漏项；如果第一次答案有误，请纠正。
不要解释，只输出两行：
答案：X
置信度：高 / 中 / 低"""

SINGLE_RECHECK_PROMPT = """这是同一道答题截图。第一次答案：{answer}。
这是【单选题】，正确答案只能有一个选项。请独立重新读题，只选最正确的一个。
不要输出选项列表、坐标或解析，只输出一行：答案：X"""

JUDGE_RECHECK_PROMPT = """这是同一道判断题截图。前两次答案分别可能是 A 或 B。
A 表示“正确”，B 表示“错误”。请独立判断题干陈述，只输出一行：
答案：A
或
答案：B
不要解释，不要输出 C/D 或其他内容。"""

OCR_PROMPT = """只做答题截图的文字转写，不要解题、不要选答案、不要输出坐标。
逐字识别：
1. 题型：单选 / 多选 / 判断
2. 题干：完整文字
3. 选项数量：N
4. 选项文字：
A: ...
B: ...
C: ...
D: ...
E: ...
F: ...
G: ...
H: ...

只写实际存在的选项，选项文字要完整；不要输出坐标、答案、解析或置信度。"""

OCR_RETRY_PROMPT = """只抄写这道题的题干和选项文字，不要输出任何数字坐标、答案或解析。
格式：
题型：单选/多选/判断
题干：……
A: ……
B: ……
C: ……
D: ……
每个选项只写文字，不要写 50,500 这样的坐标。"""

TEXT_ANSWER_PROMPT = """下面是一道题目的转写。请根据题干和选项认真作答，不要臆测。
{ocr}

只输出两行，最后必须有一行“答案：X”：
答案：X
解析：一句话"""

SHORT_TEXT_PROMPT = """只回答下面这道题的答案字母，不要解释，不要写推理过程，只输出一个字母：
{ocr}"""

def _fill_option_boxes(
    boxes: dict[str, tuple[float, float, float, float]],
) -> tuple[dict[str, tuple[float, float, float, float]], list[str]]:
    """Fill missing A–D boxes using the row spacing of the boxes we have."""
    known = sorted(boxes)
    if len(known) < 2:
        return boxes, []

    centers = {
        letter: (boxes[letter][1] + boxes[letter][3]) / 2 for letter in known
    }
    steps: list[float] = []
    for first, second in zip(known, known[1:]):
        gap = ord(second) - ord(first)
        if gap > 0:
            step = (centers[second] - centers[first]) / gap
            if step > 0:
                steps.append(step)
    if not steps:
        return boxes, []
    steps.sort()
    step = steps[len(steps) // 2]
    if not 50 <= step <= 500:
        return boxes, []

    filled = dict(boxes)
    inferred: list[str] = []
    for letter in OPTION_LETTERS:
        if letter in filled:
            continue
        lower = [item for item in known if item < letter]
        upper = [item for item in known if item > letter]
        if lower:
            base = max(lower)
            delta = ord(letter) - ord(base)
            x1, y1, x2, y2 = filled[base]
            filled[letter] = (x1, y1 + step * delta, x2, y2 + step * delta)
        elif upper:
            base = min(upper)
            delta = ord(base) - ord(letter)
            x1, y1, x2, y2 = filled[base]
            filled[letter] = (x1, y1 - step * delta, x2, y2 - step * delta)
        else:
            continue
        inferred.append(letter)
    return filled, inferred


def _find_next_button(image: QImage) -> tuple[int, int] | None:
    """Find the blue 下一题 label in the bottom-right of a phone screenshot."""
    if image.isNull():
        return None
    width, height = image.width(), image.height()
    sample = image.scaledToWidth(min(360, width), Qt.TransformationMode.SmoothTransformation)
    sw, sh = sample.width(), sample.height()
    # Search the whole page: the next button may be anywhere (letterboxed
    # layouts, floating bars, etc.). Blue option circles are narrow; the
    # widest blue text cluster is normally "上一题/答题卡/下一题", and the
    # rightmost of those is the next button.
    top = int(sh * 0.15)
    left = int(sw * 0.02)
    columns: list[int] = []
    hits: dict[int, list[int]] = {}
    for x in range(left, sw):
        ys: list[int] = []
        for y in range(top, sh):
            color = sample.pixelColor(x, y)
            if (
                color.blue() > 120
                and color.blue() > color.red() + 25
                and color.blue() > color.green() + 5
            ):
                ys.append(y)
        if ys:
            columns.append(x)
            hits[x] = ys
    if not columns:
        return None

    runs: list[list[int]] = []
    current = [columns[0]]
    for x in columns[1:]:
        if x - current[-1] <= 10:
            current.append(x)
        else:
            runs.append(current)
            current = [x]
    runs.append(current)

    candidates = [run for run in runs if len(run) >= 6]
    if not candidates:
        return None
    # Exclude a filled option circle (tall blue blob in the upper options
    # area); the next label is a short, wide text run in the lower half.
    lower = []
    for run in candidates:
        ys_run = [value for x in run for value in hits[x]]
        if (
            ys_run
            and max(ys_run) - min(ys_run) <= sh * 0.05
            and (min(ys_run) + max(ys_run)) / 2 > sh * 0.52
        ):
            lower.append(run)
    run = max(lower or candidates, key=lambda item: item[-1])
    ys: list[int] = []
    for x in run:
        ys.extend(hits[x])
    if not ys:
        return None
    cx = (run[0] + run[-1]) / 2
    ys = sorted(set(ys))
    groups: list[list[int]] = []
    current_y = [ys[0]]
    for value in ys[1:]:
        if value - current_y[-1] <= 3:
            current_y.append(value)
        else:
            groups.append(current_y)
            current_y = [value]
    groups.append(current_y)
    text_group = max(groups, key=lambda group: group[-1] - group[0])
    cy = (text_group[0] + text_group[-1]) / 2
    return (
        int(cx / sw * width),
        int(cy / sh * height),
    )


def _find_option_rows(image: QImage, count: int = 4) -> list[int]:
    """Find the rendered option rows (2 for true/false, 4 for normal)."""

    count = max(2, min(8, int(count)))
    if image.isNull():
        return []
    width, height = image.width(), image.height()
    color_sample = image.scaledToWidth(
        min(480, width),
        Qt.TransformationMode.SmoothTransformation,
    )
    sw, sh = color_sample.width(), color_sample.height()

    # Most quiz apps draw A–D inside blue circles on the left. The circles
    # survive when the question area is letterboxed and the bottom nav would
    # otherwise pollute a full-width text scan.
    cx0, cx1 = int(sw * 0.02), int(sw * 0.16)
    cy0, cy1 = int(sh * 0.12), int(sh * 0.82)
    blue_rows: list[int] = []
    for y in range(cy0, cy1):
        blue_count = 0
        for x in range(cx0, cx1):
            color = color_sample.pixelColor(x, y)
            if (
                color.blue() > 110
                and color.blue() > color.red() + 15
                and color.blue() > color.green() + 5
            ):
                blue_count += 1
        if blue_count > 2:
            blue_rows.append(y)
    blue_groups: list[list[int]] = []
    current: list[int] = []
    for y in blue_rows:
        if current and y - current[-1] <= 5:
            current.append(y)
        else:
            if current:
                blue_groups.append(current)
            current = [y]
    if current:
        blue_groups.append(current)
    circle_groups = [
        group for group in blue_groups if group[-1] - group[0] >= 14
    ]
    if count == 2:
        # Two-option pages: take the first two blue circles in the upper
        # content area, not the previous/next controls near the bottom.
        available = [
            group
            for group in circle_groups
            if (group[0] + group[-1]) / 2 < sh * 0.64
        ]
        if len(available) >= 2:
            chosen = sorted(
                available,
                key=lambda group: (group[0] + group[-1]) / 2,
            )[:2]
            centers = sorted((group[0] + group[-1]) / 2 for group in chosen)
            gap = centers[1] - centers[0]
            if 15 < gap < sh * 0.35:
                return [int(center / sh * height) for center in centers]
    elif len(circle_groups) >= count:
        chosen = sorted(
            circle_groups,
            key=lambda group: group[-1] - group[0],
            reverse=True,
        )[:count]
        centers = sorted((group[0] + group[-1]) / 2 for group in chosen)
        gaps = [centers[i + 1] - centers[i] for i in range(count - 1)]
        if gaps and min(gaps) > 10 and max(gaps) < min(gaps) * 2.2:
            return [int(center / sh * height) for center in centers]

    sample = color_sample.convertToFormat(QImage.Format.Format_Grayscale8)
    raw = bytes(sample.constBits())
    stride = sample.bytesPerLine()
    x0, x1 = int(sw * 0.10), int(sw * 0.95)
    y0, y1 = int(sh * 0.10), int(sh * 0.84)
    counts: list[tuple[int, int]] = []
    for y in range(y0, y1):
        offset = y * stride
        ink_count = sum(1 for x in range(x0, x1) if raw[offset + x] < 145)
        counts.append((y, ink_count))

    threshold = max(4, int((x1 - x0) * 0.025))
    bands: list[list[tuple[int, int]]] = []
    current: list[tuple[int, int]] = []
    for y, ink_count in counts:
        if ink_count >= threshold:
            if current and y - current[-1][0] <= 4:
                current.append((y, ink_count))
            else:
                if current:
                    bands.append(current)
                current = [(y, ink_count)]
        elif current:
            bands.append(current)
            current = []
    if current:
        bands.append(current)
    eligible = [
        band
        for band in bands
        if 6 <= band[-1][0] - band[0][0] + 1 <= sh * 0.12
    ]
    if len(eligible) < count:
        return []

    best: list[list[tuple[int, int]]] | None = None
    for start in range(len(eligible) - count + 1):
        window = eligible[start : start + count]
        centers = [(band[0][0] + band[-1][0]) / 2 for band in window]
        gaps = [centers[index + 1] - centers[index] for index in range(count - 1)]
        if count == 2:
            valid = 15 < gaps[0] < sh * 0.35
        else:
            valid = min(gaps) > 10 and max(gaps) < min(gaps) * 2.2
        if valid:
            best = window
    if best is None:
        return []
    centers = [(band[0][0] + band[-1][0]) / 2 for band in best]
    return [int(center / sh * height) for center in centers]


def _detect_selected_letters(image: QImage, rows: list[int]) -> list[str] | None:
    """Read which option circles are filled with blue after the tap."""
    if image.isNull() or not rows:
        return None
    scores: list[int] = []
    x0, x1 = int(image.width() * 0.02), int(image.width() * 0.16)
    for y in rows:
        y0 = max(0, y - 28)
        y1 = min(image.height(), y + 28)
        count = 0
        for yy in range(y0, y1):
            for xx in range(x0, x1):
                color = image.pixelColor(xx, yy)
                if (
                    color.blue() > 110
                    and color.blue() > color.red() + 15
                    and color.blue() > color.green() + 5
                ):
                    count += 1
        scores.append(count)
    if not scores or max(scores) == 0:
        return None
    peak = max(scores)
    if peak < 1200:
        return None
    # Filled squares/check marks score thousands; outlined boxes score a few
    # hundred. Use an absolute floor as well, so "all four selected" does not
    # collapse into a flat baseline and get rejected.
    threshold = max(1200, peak * 0.45)
    selected = [
        letter
        for letter, score in zip(OPTION_LETTERS, scores)
        if score >= threshold
    ]
    return selected or None


def _detect_selected_by_rows(
    before: QImage,
    after: QImage,
    rows: list[int],
) -> list[str] | None:
    """Full-row before/after diff; catches selection styles outside the circle."""
    if before.isNull() or after.isNull() or not rows:
        return None
    if before.size() != after.size():
        before = before.scaled(after.size())
    width, height = after.width(), after.height()
    x0, x1 = int(width * 0.02), int(width * 0.95)
    scores: list[float] = []
    for row in rows:
        y0 = max(0, row - 55)
        y1 = min(height, row + 55)
        changed = 0
        samples = 0
        for yy in range(y0, y1, 2):
            for xx in range(x0, x1, 2):
                a = before.pixelColor(xx, yy)
                b = after.pixelColor(xx, yy)
                if (
                    abs(a.red() - b.red())
                    + abs(a.green() - b.green())
                    + abs(a.blue() - b.blue())
                    > 48
                ):
                    changed += 1
                samples += 1
        scores.append(changed / max(1, samples))
    if not scores or max(scores) < 0.0015:
        return None
    baseline = min(scores)
    peak = max(scores)
    threshold = max(0.0015, baseline + (peak - baseline) * 0.12)
    selected = [
        letter
        for letter, score in zip(OPTION_LETTERS, scores)
        if score >= threshold
    ]
    return selected or None


def _option_circle_x(image: QImage, row: int) -> int:
    """Return the x center of the blue option circle for one row."""
    if image.isNull():
        return 0
    width = image.width()
    x0, x1 = int(width * 0.02), int(width * 0.16)
    total = 0
    count = 0
    y0 = max(0, row - 30)
    y1 = min(image.height(), row + 30)
    for yy in range(y0, y1):
        for xx in range(x0, x1):
            color = image.pixelColor(xx, yy)
            if (
                color.blue() > 110
                and color.blue() > color.red() + 15
                and color.blue() > color.green() + 5
            ):
                total += xx
                count += 1
    if count:
        return int(total / count)
    return int(width * 0.09)


def _detect_selected_by_diff(
    before: QImage,
    after: QImage,
    rows: list[int],
) -> list[str] | None:
    """Compare before/after tap around each option circle."""
    if before.isNull() or after.isNull() or not rows:
        return None
    if before.size() != after.size():
        before = before.scaled(after.size())
    scores: list[int] = []
    x0, x1 = int(after.width() * 0.02), int(after.width() * 0.16)
    for y in rows:
        y0 = max(0, y - 32)
        y1 = min(after.height(), y + 32)
        changed = 0
        for yy in range(y0, y1):
            for xx in range(x0, x1):
                a = before.pixelColor(xx, yy)
                b = after.pixelColor(xx, yy)
                if (
                    abs(a.red() - b.red())
                    + abs(a.green() - b.green())
                    + abs(a.blue() - b.blue())
                    > 60
                ):
                    changed += 1
        scores.append(changed)
    if not scores or max(scores) < 20:
        return None
    peak = max(scores)
    # Compare each circle against the strongest change instead of the minimum:
    # multi-select can legitimately have 2–4 equally strong changes.
    threshold = max(10, peak * 0.4)
    selected = [
        letter
        for letter, score in zip(OPTION_LETTERS, scores)
        if score >= threshold
    ]
    return selected or None


class QuizPage(QWidget):
    log = Signal(str, str)

    def __init__(self, device_provider, ai_page, parent: QWidget | None = None):
        super().__init__(parent)
        self.device_provider = device_provider
        self.ai_page = ai_page
        self._dump: QuizDump | None = None
        self._target: QuizOption | None = None
        self._dump_worker: DumpWorker | None = None
        self._parse_ocr_worker: WatchAnalyzeWorker | None = None
        self._answer_worker: AnswerWorker | None = None
        self._watch_worker: QuestionWatchWorker | None = None
        self._sim_dialog: SimHumanDialog | None = None
        self._sim_question_count = 0
        self._sim_since_fatigue = 0
        self._watch_ai_worker: WatchAnalyzeWorker | None = None
        self._watch_pending: tuple[bytes, object] | None = None
        self._watch_last_png = b""
        self._watch_ai_token = ""
        self._watch_check_worker: WatchAnalyzeWorker | None = None
        self._watch_check_token = ""
        self._watch_first_text = ""
        self._watch_first_letters: list[str] = []
        self._watch_first_vision = None
        self._watch_recheck_single = False
        self._watch_recheck_judge = False
        self._watch_judge_tiebreak_worker: WatchAnalyzeWorker | None = None
        self._watch_judge_tiebreak = False
        self._watch_judge_votes: list[str] = []
        self._watch_recheck_second_letter = ""
        self._watch_text_worker: AnswerWorker | None = None
        self._watch_ocr_retry_worker: WatchAnalyzeWorker | None = None
        self._watch_ocr_retried = False
        self._watch_text_retry_worker: AnswerWorker | None = None
        self._watch_text_retry = False
        self._watch_single_text_worker: AnswerWorker | None = None
        self._watch_single_text = False
        self._watch_multi_text_worker: AnswerWorker | None = None
        self._watch_multi_text = False
        self._multi_verified = False
        self._multi_verify_worker: AnswerWorker | None = None
        self._multi_verify_first: list[str] = []
        self._watch_judge_text_worker: AnswerWorker | None = None
        self._watch_judge_text = False
        self._watch_ocr_text = ""
        self._watch_ocr_token = ""
        self._watch_pipeline_ocr = False
        self._watch_force_vision = False
        self._last_type_key: tuple[str, str] | None = None
        self._current_qtype = "未知"
        self._ui_selected_before: list[str] | None = None
        self._ui_cache_key = ""
        self._ui_cache_dump = None
        self._pre_click_png = b""
        self._review_png = b""
        self._watch_auto_tapped = False
        self._verify_worker: VerifyWorker | None = None
        self._verify_letters: list[str] = []
        self._verify_count = 4
        self._review_abs: list[str] | None = None
        self._review_diff: list[str] | None = None
        self._review_row: list[str] | None = None
        self._review_ui: list[str] | None = None
        self._pre_click_rows: list[int] = []
        self._verify_points: dict[str, tuple[int, int]] = {}
        self._review_retried = False
        self._review_retry_count = 0
        self._multi_verify_workers: list[VerifyWorker] = []
        self._multi_verify_results: dict[int, list[str] | None] = {}
        self.debug_snapshots = False
        self.debug_snapshot_dir = None
        self._quiz_settings = QSettings("InkToolbox", "InkToolbox")
        self._watch_folder = data_dir() / "quiz_watch"
        self._last_answer = ""
        self._build_ui()
        self._sync_mode()
        self._update_provider()
        self._set_idle()

    def _settings_value(self, key: str, default: float) -> float:
        try:
            return float(self._quiz_settings.value(key, default))
        except (TypeError, ValueError):
            return default

    def _click_delay_ms(self) -> int:
        if bool(self._quiz_settings.value("sim/enabled", False, bool)):
            base = float(
                self._quiz_settings.value("sim/think", 3.0, float)
            )
            return max(0, int(round(base * 1000 * random.uniform(0.75, 1.25))))
        if self.delay_mode_combo.currentData() == "range":
            low = min(self.range_min_spin.value(), self.range_max_spin.value())
            high = max(self.range_min_spin.value(), self.range_max_spin.value())
            if high <= low:
                return max(0, int(round(low * 1000)))
            return max(0, int(round(random.uniform(low, high) * 1000)))
        return max(0, int(round(self.click_delay_spin.value() * 1000)))

    def _sim_option_gap_seconds(self) -> float:
        if bool(self._quiz_settings.value("sim/enabled", False, bool)):
            return max(
                0.0,
                float(self._quiz_settings.value("sim/gap", 1.1, float)),
            )
        return 0.45

    def _auto_next_delay_ms(self) -> int:
        if not bool(self._quiz_settings.value("sim/enabled", False, bool)):
            return 350
        self._sim_question_count += 1
        self._sim_since_fatigue += 1
        delay = max(
            0.0,
            float(self._quiz_settings.value("sim/page", 2.4, float)),
        )
        chance = (
            float(
                self._quiz_settings.value(
                    "sim/fatigue_chance", 18.0, float
                )
            )
            / 100.0
        )
        chance = min(0.60, max(0.0, chance + self._sim_since_fatigue * 0.015))
        if self._sim_question_count >= 3 and random.random() < chance:
            base = max(
                0.0,
                float(self._quiz_settings.value("sim/fatigue", 15.0, float)),
            )
            delay += base * random.uniform(0.65, 1.45)
            self._sim_since_fatigue = 0
        return max(0, int(round(delay * 1000)))

    def _apply_delay_mode(self) -> None:
        is_range = self.delay_mode_combo.currentData() == "range"
        self.click_delay_spin.setVisible(not is_range)
        self.range_min_spin.setVisible(is_range)
        self.range_tilde.setVisible(is_range)
        self.range_max_spin.setVisible(is_range)

    def _delay_mode_changed(self, _index: int) -> None:
        self._quiz_settings.setValue(
            "quiz/click_delay_mode", self.delay_mode_combo.currentData()
        )
        self._apply_delay_mode()

    def _delay_range_changed(self, which: str) -> None:
        low = self.range_min_spin.value()
        high = self.range_max_spin.value()
        if which == "min" and low > high:
            self.range_max_spin.setValue(low)
        elif which == "max" and high < low:
            self.range_min_spin.setValue(high)
        self._quiz_settings.setValue("quiz/click_delay_min", round(low, 1))
        self._quiz_settings.setValue("quiz/click_delay_max", round(high, 1))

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
        content.setStyleSheet("QWidget#content { background: transparent; }")
        content.setMinimumWidth(980)
        scroll.setWidget(content)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 18, 24, 22)
        layout.setSpacing(14)

        layout.addWidget(self._build_hero())
        layout.addWidget(self._build_watch_card())
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(14)
        body.addWidget(self._build_parse_card(), 7)
        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(14)
        right.addWidget(self._build_answer_card(), 3)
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
        eyebrow = QLabel("UIAUTOMATOR + LIVE FRAME")
        eyebrow.setObjectName("eyebrow")
        left.addWidget(eyebrow)
        title = GradientLabel("手机答题")
        left.addWidget(title)
        subtitle = QLabel("实时识题：题目一变就自动截图并识别；需要点击坐标时，再读取 UI XML 解析选项。")
        subtitle.setObjectName("heroSubtitle")
        subtitle.setWordWrap(True)
        left.addWidget(subtitle)
        note = QLabel("读取和 AI 判断都不会点击。只有「确认点击」会执行 adb shell input tap。")
        note.setObjectName("muted")
        note.setWordWrap(True)
        left.addWidget(note)
        row.addLayout(left, 1)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(7)
        mode_label = QLabel("判断模型")
        mode_label.setObjectName("muted")
        right.addWidget(mode_label)
        self.mode_seg = SegmentedControl(["豆包", "DeepSeek", "千问"], 0)
        self.mode_seg.setFixedHeight(36)
        self.mode_seg.changed.connect(self._mode_changed)
        right.addWidget(self.mode_seg)
        self.provider_status = QLabel("")
        self.provider_status.setObjectName("muted")
        self.provider_status.setWordWrap(True)
        right.addWidget(self.provider_status)
        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(7)
        self.read_btn = QPushButton("读取当前界面（只解析）")
        self.read_btn.setObjectName("primaryButton")
        self.read_btn.setIcon(svg_icon("search", "#FFFFFF", 15))
        self.read_btn.setIconSize(QSize(15, 15))
        self.read_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.read_btn.clicked.connect(self.read_current)
        buttons.addWidget(self.read_btn)
        settings = QPushButton("API 设置")
        settings.setObjectName("compactButton")
        settings.setIcon(svg_icon("gear", "#2F80ED", 14))
        settings.setIconSize(QSize(14, 14))
        settings.setCursor(Qt.CursorShape.PointingHandCursor)
        settings.clicked.connect(self._open_settings)
        buttons.addWidget(settings)
        self.model_btn = QPushButton("选模型")
        self.model_btn.setObjectName("compactButton")
        self.model_btn.setIcon(svg_icon("sparkle", "#2F80ED", 14))
        self.model_btn.setIconSize(QSize(14, 14))
        self.model_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.model_btn.setToolTip("用毛玻璃列表选择本机或云端模型")
        self.model_btn.clicked.connect(self._choose_model)
        buttons.addWidget(self.model_btn)
        right.addLayout(buttons)
        row.addLayout(right, 0)
        card.vbox.addLayout(row)
        return card

    def _build_watch_card(self) -> GlassCard:
        card = GlassCard("实时识题", "屏幕变化检测 · 只保留当前题目截图", margins=(20, 16, 20, 17))
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)

        left = QVBoxLayout()
        left.setContentsMargins(0, 0, 0, 0)
        left.setSpacing(6)
        self.watch_status = QLabel("未开始。点「开始实时识题」，题目一变就自动截图。")
        self.watch_status.setObjectName("muted")
        self.watch_status.setWordWrap(True)
        left.addWidget(self.watch_status)
        self.watch_path = QLabel("")
        self.watch_path.setObjectName("muted")
        self.watch_path.setWordWrap(True)
        left.addWidget(self.watch_path)
        note = QLabel("只保留 current_question.png；换题时覆盖并删除上一张。计时器区域不参与比对。")
        note.setObjectName("muted")
        note.setWordWrap(True)
        left.addWidget(note)
        self.auto_tap_check = QCheckBox("识别后自动点击答案（视觉坐标，实验）")
        self.auto_tap_check.setToolTip(
            "支持 2 选项判断题和多选；按答案字母点对应选项，缺框时拒绝点击"
        )
        left.addWidget(self.auto_tap_check)
        self.sim_btn = QPushButton("模拟真人设置  ·  节奏 / 误差")
        self.sim_btn.setObjectName("simHumanButton")
        self.sim_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sim_btn.setIcon(svg_icon("sliders", "#2F80ED", 16))
        self.sim_btn.setIconSize(QSize(16, 16))
        self.sim_btn.setMinimumHeight(38)
        self.sim_btn.setToolTip("打开模拟真人设置：停顿、间隔、疲劳和随机误差")
        self.sim_btn.clicked.connect(self._open_sim_human)
        sim_row = QHBoxLayout()
        sim_row.setContentsMargins(0, 0, 0, 0)
        sim_row.setSpacing(8)
        sim_row.addWidget(self.sim_btn, 1)
        self.sim_state = QLabel("× 未启用")
        self.sim_state.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sim_state.setFixedWidth(64)
        sim_row.addWidget(self.sim_state, 0)
        left.addLayout(sim_row)
        delay_row = QHBoxLayout()
        delay_row.setContentsMargins(0, 0, 0, 0)
        delay_row.setSpacing(7)
        delay_label = QLabel("点击延迟")
        delay_label.setObjectName("muted")
        delay_row.addWidget(delay_label)
        self.delay_mode_combo = GlassSelect(
            [("固定", "fixed"), ("范围", "range")]
        )
        self.delay_mode_combo.setFixedWidth(76)
        self.delay_mode_combo.setToolTip("固定值：每次都等同一时间；范围：在最小/最大之间随机")
        saved_mode = str(
            self._quiz_settings.value("quiz/click_delay_mode", "fixed") or "fixed"
        )
        self.delay_mode_combo.setCurrentIndex(
            max(0, self.delay_mode_combo.findData(saved_mode))
        )
        delay_row.addWidget(self.delay_mode_combo)

        self.click_delay_spin = QDoubleSpinBox()
        self.click_delay_spin.setObjectName("delaySpin")
        self.click_delay_spin.setRange(0.0, 10.0)
        self.click_delay_spin.setSingleStep(0.1)
        self.click_delay_spin.setDecimals(1)
        self.click_delay_spin.setSuffix(" 秒")
        self.click_delay_spin.setFixedWidth(92)
        self.click_delay_spin.setToolTip("固定延迟；0 秒表示立即点击")
        self.click_delay_spin.setValue(
            self._settings_value("quiz/click_delay", 0.6)
        )
        self.click_delay_spin.valueChanged.connect(
            lambda value: self._quiz_settings.setValue(
                "quiz/click_delay", round(float(value), 1)
            )
        )
        delay_row.addWidget(self.click_delay_spin)

        self.range_min_spin = QDoubleSpinBox()
        self.range_min_spin.setObjectName("delaySpin")
        self.range_min_spin.setRange(0.0, 10.0)
        self.range_min_spin.setSingleStep(0.1)
        self.range_min_spin.setDecimals(1)
        self.range_min_spin.setSuffix(" 秒")
        self.range_min_spin.setFixedWidth(92)
        self.range_min_spin.setToolTip("范围延迟的最小值")
        self.range_min_spin.setValue(
            self._settings_value("quiz/click_delay_min", 0.5)
        )
        delay_row.addWidget(self.range_min_spin)

        self.range_tilde = QLabel("~")
        self.range_tilde.setObjectName("muted")
        delay_row.addWidget(self.range_tilde)

        self.range_max_spin = QDoubleSpinBox()
        self.range_max_spin.setObjectName("delaySpin")
        self.range_max_spin.setRange(0.0, 10.0)
        self.range_max_spin.setSingleStep(0.1)
        self.range_max_spin.setDecimals(1)
        self.range_max_spin.setSuffix(" 秒")
        self.range_max_spin.setFixedWidth(92)
        self.range_max_spin.setToolTip("范围延迟的最大值")
        self.range_max_spin.setValue(
            self._settings_value("quiz/click_delay_max", 1.2)
        )
        delay_row.addWidget(self.range_max_spin)
        delay_row.addStretch(1)
        left.addLayout(delay_row)

        self.delay_mode_combo.currentIndexChanged.connect(
            self._delay_mode_changed
        )
        self.range_min_spin.valueChanged.connect(
            lambda _value: self._delay_range_changed("min")
        )
        self.range_max_spin.valueChanged.connect(
            lambda _value: self._delay_range_changed("max")
        )
        self._apply_delay_mode()
        self.auto_page_check = QCheckBox("答完自动翻页（左滑）")
        self.auto_page_check.setToolTip("自动点击答案后等 1.2 秒，左滑切到下一题")
        left.addWidget(self.auto_page_check)
        self.next_button_check = QCheckBox("用「下一题」按钮翻页（替代左滑）")
        self.next_button_check.setToolTip(
            "自动找底部右侧蓝色「下一题」文字并点击；找不到时退回右下角约 90%/93.5%"
        )
        left.addWidget(self.next_button_check)
        self.ocr_pipeline_check = QCheckBox("本地 OCR + 文本模型作答")
        self.ocr_pipeline_check.setToolTip(
            "qwen 视觉只负责转写题干/选项，再交给本地 DeepSeek-R1 推理；不消耗云端额度"
        )
        self.ocr_pipeline_check.setChecked(
            str(self._quiz_settings.value("quiz/ocr_pipeline", "true")).lower()
            in ("true", "1", "yes")
        )
        self.ocr_pipeline_check.toggled.connect(
            lambda checked: self._quiz_settings.setValue(
                "quiz/ocr_pipeline", "true" if checked else "false"
            )
        )
        left.addWidget(self.ocr_pipeline_check)
        type_row = QHBoxLayout()
        type_row.setContentsMargins(0, 2, 0, 0)
        type_row.setSpacing(8)
        type_label = QLabel("题型")
        type_label.setObjectName("muted")
        type_row.addWidget(type_label)
        self.type_override_combo = GlassSelect(
            [
                ("自动识别", "自动"),
                ("单选", "单选"),
                ("多选", "多选"),
                ("判断", "判断"),
            ]
        )
        self.type_override_combo.setMinimumWidth(104)
        self.type_override_combo.setToolTip(
            "自动优先用 XML/OCR 判断；识别不准时可手动锁定题型"
        )
        saved_type = str(
            self._quiz_settings.value("quiz/type_override", "自动")
        )
        type_index = self.type_override_combo.findData(saved_type)
        if type_index >= 0:
            self.type_override_combo.setCurrentIndex(type_index)
        self.type_override_combo.currentIndexChanged.connect(
            lambda _index: self._quiz_settings.setValue(
                "quiz/type_override",
                self.type_override_combo.currentData() or "自动",
            )
        )
        type_row.addWidget(self.type_override_combo)
        type_row.addStretch(1)
        left.addLayout(type_row)
        multi_row = QHBoxLayout()
        multi_row.setContentsMargins(0, 2, 0, 0)
        multi_row.setSpacing(8)
        self.multi_review_check = QCheckBox("二次审查使用多模型")
        self.multi_review_check.setToolTip(
            "勾选后可用多个视觉模型交叉复核；模型数量不限，结果按多数/交叉确认"
        )
        self.multi_review_check.setChecked(
            str(self._quiz_settings.value("quiz/multi_review", "false")).lower()
            in ("true", "1", "yes")
        )
        self.multi_review_check.toggled.connect(self._multi_review_toggled)
        multi_row.addWidget(self.multi_review_check)
        self.review_models_btn = QPushButton("选择模型")
        self.review_models_btn.setObjectName("compactButton")
        self.review_models_btn.setFixedHeight(28)
        self.review_models_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.review_models_btn.setToolTip("用毛玻璃勾选列表选择参与复核的模型，不限数量")
        self.review_models_btn.clicked.connect(self._choose_review_models)
        multi_row.addWidget(self.review_models_btn)
        multi_row.addStretch(1)
        left.addLayout(multi_row)
        self._update_review_models_button()
        self.watch_btn = QPushButton("开始实时识题")
        self.watch_btn.setFixedWidth(220)
        self.watch_btn.setObjectName("primaryButton")
        self.watch_btn.setIcon(svg_icon("eye", "#FFFFFF", 15))
        self.watch_btn.setIconSize(QSize(15, 15))
        self.watch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.watch_btn.clicked.connect(self.toggle_watch)
        left.addWidget(self.watch_btn)
        left.addStretch(1)
        row.addLayout(left, 1)

        self.watch_preview = QLabel("暂无")
        self.watch_preview.setObjectName("quizWatchPreview")
        self.watch_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.watch_preview.setFixedSize(108, 192)
        row.addWidget(self.watch_preview)

        self.watch_result = QTextBrowser()
        self.watch_result.setObjectName("quizWatchResult")
        self.watch_result.setMinimumWidth(300)
        self.watch_result.setMinimumHeight(150)
        self.watch_result.setHtml(
            '<p style="color:#8AA6B8;font-size:11px;">新题目变化后，AI识别的题干/选项会显示在这里。</p>'
        )
        row.addWidget(self.watch_result, 1)
        card.vbox.addLayout(row)
        self._refresh_sim_state()
        return card

    def _build_parse_card(self) -> GlassCard:
        card = GlassCard(
            "当前界面解析",
            "实时识题同步 · 手动读取仍可用",
            margins=(20, 17, 20, 18),
        )
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self.parse_status = QLabel("等待读取")
        self.parse_status.setObjectName("muted")
        top.addWidget(self.parse_status)
        top.addStretch(1)
        self.option_count = QLabel("")
        self.option_count.setObjectName("muted")
        top.addWidget(self.option_count)
        card.vbox.addLayout(top)

        self.question_label = QLabel(
            "开始实时识题后，这里会同步显示解析；"
            "也可以点右上角「读取当前界面」手动读取。"
        )
        self.question_label.setObjectName("quizQuestion")
        self.question_label.setWordWrap(True)
        self.question_label.setMinimumHeight(58)
        self.question_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        card.vbox.addWidget(self.question_label)

        self.options_view = QTextBrowser()
        self.options_view.setObjectName("quizOptions")
        self.options_view.setMinimumHeight(170)
        self.options_view.setOpenExternalLinks(False)
        card.vbox.addWidget(self.options_view, 1)

        self.raw_label = QLabel("UI 文本节点（用于核对坐标）")
        self.raw_label.setObjectName("muted")
        card.vbox.addWidget(self.raw_label)
        self.raw_view = QTextBrowser()
        self.raw_view.setObjectName("quizRaw")
        self.raw_view.setMinimumHeight(130)
        self.raw_view.setMaximumHeight(190)
        card.vbox.addWidget(self.raw_view)

        self.warning = QLabel("")
        self.warning.setObjectName("quizWarning")
        self.warning.setWordWrap(True)
        card.vbox.addWidget(self.warning)
        return card

    def _build_answer_card(self) -> GlassCard:
        card = GlassCard("AI 作答", "只判断，不自动点击", margins=(20, 17, 20, 18))
        self.answer_badge = QLabel("等待解析")
        self.answer_badge.setObjectName("answerBadge")
        self.answer_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.answer_badge.setMinimumHeight(64)
        card.vbox.addWidget(self.answer_badge)

        self.answer_detail = QLabel("")
        self.answer_detail.setObjectName("muted")
        self.answer_detail.setWordWrap(True)
        card.vbox.addWidget(self.answer_detail)

        self.answer_btn = QPushButton("AI 判断答案")
        self.answer_btn.setObjectName("primaryButton")
        self.answer_btn.setIcon(svg_icon("sparkle", "#FFFFFF", 15))
        self.answer_btn.setIconSize(QSize(15, 15))
        self.answer_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.answer_btn.clicked.connect(self.ask_ai)
        card.vbox.addWidget(self.answer_btn)

        self.tap_btn = QPushButton("确认点击")
        self.tap_btn.setObjectName("dangerButton")
        self.tap_btn.setIcon(svg_icon("check", "#FFFFFF", 15))
        self.tap_btn.setIconSize(QSize(15, 15))
        self.tap_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.tap_btn.clicked.connect(self.confirm_tap)
        card.vbox.addWidget(self.tap_btn)
        card.vbox.addStretch(1)
        return card

    def _build_log_card(self) -> GlassCard:
        card = GlassCard("执行日志", "只记录解析/判断/点击", margins=(20, 16, 20, 18))
        self.log_view = QTextBrowser()
        self.log_view.setObjectName("quizLog")
        self.log_view.setMinimumHeight(120)
        card.vbox.addWidget(self.log_view, 1)
        return card

    # ------------------------------------------------------------------ state
    def _sync_mode(self) -> None:
        key = getattr(self.ai_page, "selected_key", "doubao")
        self.mode_seg.setCurrent(
            {"doubao": 0, "deepseek": 1, "qwen": 2}.get(key, 0),
            emit=False,
        )

    def _mode_changed(self, index: int) -> None:
        key = ("doubao", "deepseek", "qwen")[max(0, min(2, index))]
        self.ai_page.selected_key = key
        self.ai_page.settings.setValue("ai/provider", key)
        self.ai_page._sync_provider_cards()
        self.ai_page._update_provider_status()
        self._update_provider()

    def _stored_review_tokens(self) -> list[str]:
        raw = self._quiz_settings.value("quiz/review_models", "[]")
        if isinstance(raw, list):
            return [str(item) for item in raw if str(item).strip()]
        text = str(raw or "").strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                return [str(item) for item in parsed if str(item).strip()]
        except Exception:  # noqa: BLE001
            pass
        return [part.strip() for part in text.split(",") if part.strip()]

    def _save_review_tokens(self, tokens: list[str]) -> None:
        self._quiz_settings.setValue(
            "quiz/review_models", json.dumps(tokens, ensure_ascii=False)
        )

    def _review_model_options(self) -> tuple[list[tuple[str, str]], dict[str, AIConfig]]:
        options: list[tuple[str, str]] = []
        configs: dict[str, AIConfig] = {}
        seen: set[tuple[str, str]] = set()
        for key in ("qwen", "doubao", "deepseek"):
            provider = self.ai_page.providers.get(key)
            if provider is None or not provider.ready or not provider.supports_vision:
                continue
            signature = (provider.base_url.rstrip("/"), provider.model)
            if signature in seen:
                continue
            token = f"provider:{key}"
            options.append((token, f"{provider.name} · {provider.model}"))
            configs[token] = provider.ai_config()
            seen.add(signature)
        for service in scan_local_services():
            base = service.base_url.rstrip("/")
            for model in service.models:
                if not is_vision_model(model):
                    continue
                if (base, model) in seen:
                    continue
                seen.add((base, model))
                token = f"local|{base}|{model}"
                options.append((token, f"{service.label} · {model} · 视觉"))
                configs[token] = AIConfig(base, "", model)
        return options, configs

    def _review_model_configs(self) -> list[tuple[str, AIConfig]]:
        _options, configs = self._review_model_options()
        selected = self._stored_review_tokens()
        result: list[tuple[str, AIConfig]] = []
        for token in selected:
            config = configs.get(token)
            if config is not None:
                label = token.split("|")[-1] if token.startswith("local|") else token
                result.append((label, config))
        return result

    def _multi_review_toggled(self, checked: bool) -> None:
        self._quiz_settings.setValue("quiz/multi_review", bool(checked))
        self._update_review_models_button()
        if checked and not self._stored_review_tokens():
            self._choose_review_models()

    def _update_review_models_button(self) -> None:
        if not hasattr(self, "review_models_btn"):
            return
        count = len(self._stored_review_tokens())
        self.review_models_btn.setText(
            f"选择模型（{count}）" if count else "选择模型"
        )

    def _choose_review_models(self) -> None:
        options, _configs = self._review_model_options()
        if not options:
            self._append_log(
                "二次审查：没有可勾选的视觉模型，请先配置 qwen2.5vl 或豆包视觉。",
                "warn",
            )
            return
        dialog = GlassCheckListDialog(
            self,
            "二次审查模型",
            "勾选参与交叉复核的视觉模型，数量不限；结果按多数与像素证据共同判断。",
            options,
            set(self._stored_review_tokens()),
        )
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        tokens = dialog.selected_tokens()
        self._save_review_tokens(tokens)
        self._update_review_models_button()
        if tokens and not self.multi_review_check.isChecked():
            self.multi_review_check.setChecked(True)
        self._append_log(
            f"二次审查模型已选 {len(tokens)} 个。", "muted"
        )

    def _choose_model(self) -> None:
        from .ai_page import pick_provider_model

        provider = self.ai_page.providers.get(
            getattr(self.ai_page, "selected_key", "doubao")
        )
        if provider is None:
            return
        picked = pick_provider_model(self, provider.key)
        if picked is None:
            return
        base, model, is_local, vision = picked
        provider.model = model
        provider.supports_vision = vision
        if is_local:
            provider.base_url = base
            provider.api_key = ""
        self.ai_page._save_provider(provider)
        self.ai_page._sync_provider_cards()
        self.ai_page._update_provider_status()
        self._update_provider()
        self._append_log(
            f"判断模型已切换：{provider.name} · {model}", "muted"
        )

    def _open_settings(self) -> None:
        self.ai_page._open_settings()
        self._update_provider()

    def _refresh_sim_state(self) -> None:
        enabled = bool(
            self._quiz_settings.value("sim/enabled", False, bool)
        )
        if enabled:
            self.sim_state.setText("✓ 已启用")
            self.sim_state.setStyleSheet(
                "QLabel{color:#1B8F78;background:rgba(220,248,238,150);"
                "border:1px solid rgba(52,170,135,90);border-radius:10px;"
                "font-size:11px;font-weight:600;padding:2px 5px;}"
            )
        else:
            self.sim_state.setText("× 未启用")
            self.sim_state.setStyleSheet(
                "QLabel{color:#C45353;background:rgba(255,236,236,145);"
                "border:1px solid rgba(210,110,110,80);border-radius:10px;"
                "font-size:11px;font-weight:600;padding:2px 5px;}"
            )

    def _open_sim_human(self) -> None:
        if self._sim_dialog is None:
            self._sim_dialog = SimHumanDialog(
                self._quiz_settings, self
            )
            self._sim_dialog.changed.connect(self._refresh_sim_state)
            self._refresh_sim_state()
        dialog = self._sim_dialog
        if dialog.isVisible():
            dialog.raise_()
            dialog.activateWindow()
            return
        dialog.adjustSize()
        parent = self.window()
        center = parent.geometry().center()
        dialog.move(
            center.x() - dialog.width() // 2,
            center.y() - dialog.height() // 2,
        )
        dialog.prepare_backdrop()
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _update_provider(self) -> None:
        provider = self.ai_page.providers.get(getattr(self.ai_page, "selected_key", "doubao"))
        if provider is None:
            self.provider_status.setText("没有可用的模型配置")
            self.answer_btn.setEnabled(False)
            return
        if provider.ready:
            judge = self._text_answer_provider() or provider
            vision = self._watch_vision_provider()
            lines = [f"判断：{judge.name} · {judge.model}"]
            if vision is not None and (
                vision.name != judge.name or vision.model != judge.model
            ):
                lines.append(f"识屏：{vision.name} · {vision.model}")
            self.provider_status.setText("\n".join(lines))
            self.provider_status.setStyleSheet("color:#1B8F78; font-size:11px;")
        else:
            self.provider_status.setText(f"{provider.name} · 未配置 API")
            self.provider_status.setStyleSheet("color:#A56A16; font-size:11px;")
        self.answer_btn.setEnabled(bool(self._dump and self._dump.has_quiz and provider.ready))

    def _set_idle(self) -> None:
        self.answer_btn.setEnabled(False)
        self.tap_btn.setEnabled(False)

    def _append_log(self, text: str, kind: str = "muted") -> None:
        color = {"warn": "#B8791E", "error": "#C45353", "ok": "#1B8F78"}.get(kind, "#6F8A9C")
        self.log_view.append(
            f'<p style="color:{color};font-size:11px;margin:0 0 5px 0;">'
            f'{time.strftime("%H:%M:%S")} · {html.escape(text)}</p>'
        )
        bar = self.log_view.verticalScrollBar()
        bar.setValue(bar.maximum())
        self.log.emit(text, kind)

    def on_shown(self) -> None:
        self._sync_mode()
        self._update_provider()
        self.read_btn.setEnabled(True)

    # ------------------------------------------------------------------ live watch
    def toggle_watch(self) -> None:
        if self._watch_worker is not None and self._watch_worker.isRunning():
            self.stop_watch()
        else:
            self.start_watch()

    def start_watch(self) -> None:
        if self._watch_worker is not None and self._watch_worker.isRunning():
            return
        device = self.device_provider()
        if not device or not device.online:
            self.watch_status.setText("没有已授权的 USB 设备。")
            self._append_log("实时识题：没有设备。", "error")
            return
        self._watch_folder.mkdir(parents=True, exist_ok=True)
        self._watch_force_vision = False
        worker = QuestionWatchWorker(device.serial, self._watch_folder, 1.0, self)
        self._watch_worker = worker
        worker.status.connect(self.watch_status.setText)
        worker.new_question.connect(self._watch_new_question)
        worker.failed.connect(self._watch_failed)
        worker.finished.connect(lambda: self._watch_finished(worker))
        self.watch_btn.setText("停止实时识题")
        self.watch_btn.setObjectName("dangerButton")
        self.watch_btn.style().unpolish(self.watch_btn)
        self.watch_btn.style().polish(self.watch_btn)
        self.watch_status.setText("正在监听屏幕 · 题目变化才截图")
        self._append_log("实时识题已启动：忽略顶部计时器区域，只比对题目区域。", "muted")
        worker.start()

    def stop_watch(self) -> None:
        worker = self._watch_worker
        if worker is not None:
            worker.stop()
            self._watch_worker = None
        if self._watch_ai_worker is not None:
            self._watch_ai_worker.terminate()
            self._watch_ai_worker.wait(500)
            self._watch_ai_worker = None
        if self._watch_check_worker is not None:
            self._watch_check_worker.terminate()
            self._watch_check_worker.wait(500)
            self._watch_check_worker = None
        if self._watch_text_worker is not None:
            self._watch_text_worker.terminate()
            self._watch_text_worker.wait(500)
            self._watch_text_worker = None
        if self._watch_text_retry_worker is not None:
            self._watch_text_retry_worker.terminate()
            self._watch_text_retry_worker.wait(500)
            self._watch_text_retry_worker = None
        if self._watch_single_text_worker is not None:
            self._watch_single_text_worker.terminate()
            self._watch_single_text_worker.wait(500)
            self._watch_single_text_worker = None
        if self._watch_multi_text_worker is not None:
            self._watch_multi_text_worker.terminate()
            self._watch_multi_text_worker.wait(500)
            self._watch_multi_text_worker = None
        if self._multi_verify_worker is not None:
            self._multi_verify_worker.terminate()
            self._multi_verify_worker.wait(500)
            self._multi_verify_worker = None
        if self._watch_judge_text_worker is not None:
            self._watch_judge_text_worker.terminate()
            self._watch_judge_text_worker.wait(500)
            self._watch_judge_text_worker = None
        if self._watch_ocr_retry_worker is not None:
            self._watch_ocr_retry_worker.terminate()
            self._watch_ocr_retry_worker.wait(500)
            self._watch_ocr_retry_worker = None
        if self._watch_judge_tiebreak_worker is not None:
            self._watch_judge_tiebreak_worker.terminate()
            self._watch_judge_tiebreak_worker.wait(500)
            self._watch_judge_tiebreak_worker = None
        if self._verify_worker is not None:
            self._verify_worker.terminate()
            self._verify_worker.wait(500)
            self._verify_worker = None
        self._watch_pending = None
        self.watch_btn.setText("开始实时识题")
        self.watch_btn.setObjectName("primaryButton")
        self.watch_btn.style().unpolish(self.watch_btn)
        self.watch_btn.style().polish(self.watch_btn)
        self.watch_status.setText("已停止。点「开始实时识题」继续。")
        self._append_log("实时识题已停止。", "muted")

    def _watch_finished(self, worker: QuestionWatchWorker) -> None:
        if self._watch_worker is worker:
            self._watch_worker = None
        self.watch_btn.setText("开始实时识题")
        self.watch_btn.setObjectName("primaryButton")
        self.watch_btn.style().unpolish(self.watch_btn)
        self.watch_btn.style().polish(self.watch_btn)

    def _watch_new_question(self, png: bytes, path: str) -> None:
        self._watch_last_png = png
        self._watch_auto_tapped = False
        self._review_retried = False
        self._review_retry_count = 0
        self._last_type_key = None
        self._watch_judge_tiebreak = False
        self._watch_judge_votes = []
        self._watch_recheck_second_letter = ""
        self._watch_text_retry = False
        self._watch_ocr_retried = False
        self._watch_single_text = False
        self._multi_verified = False
        self._multi_verify_first = []
        self._watch_multi_text = False
        self._watch_judge_text = False
        pixmap = QPixmap()
        if pixmap.loadFromData(png):
            self.watch_preview.setPixmap(
                pixmap.scaled(
                    self.watch_preview.size(),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        self.watch_path.setText(f"当前截图：{path}")
        vision = self._watch_vision_provider()
        if vision is None:
            self.watch_result.setHtml(
                '<p style="color:#A56A16;font-size:12px;">已截图，但当前模型不支持图片输入。'
                "请在 API 设置里改用视觉模型，例如 qwen2.5vl:7b 或豆包视觉；"
                "deepseek-r1 等纯文本模型不能识屏。</p>"
            )
            self._append_log("实时识题：已截图，视觉模型未配置。", "warn")
            return
        if (
            self._watch_ai_worker is not None
            and self._watch_ai_worker.isRunning()
        ) or (
            self._watch_check_worker is not None
            and self._watch_check_worker.isRunning()
        ) or (
            self._watch_text_worker is not None
            and self._watch_text_worker.isRunning()
        ) or (
            self._watch_text_retry_worker is not None
            and self._watch_text_retry_worker.isRunning()
        ) or (
            self._watch_single_text_worker is not None
            and self._watch_single_text_worker.isRunning()
        ) or (
            self._watch_multi_text_worker is not None
            and self._watch_multi_text_worker.isRunning()
        ) or (
            self._multi_verify_worker is not None
            and self._multi_verify_worker.isRunning()
        ) or (
            self._watch_judge_text_worker is not None
            and self._watch_judge_text_worker.isRunning()
        ) or (
            self._watch_ocr_retry_worker is not None
            and self._watch_ocr_retry_worker.isRunning()
        ) or (
            self._watch_judge_tiebreak_worker is not None
            and self._watch_judge_tiebreak_worker.isRunning()
        ):
            self._watch_pending = (png, vision)
            self.watch_status.setText("已捕获新题；上一张仍在作答，稍后读最新一张")
            return
        if self.ocr_pipeline_check.isChecked() and not self._watch_force_vision:
            xml_text = self._ui_quiz_text()
            if xml_text:
                qtype, _source = self._resolve_question_type(xml_text)
                if qtype in ("单选", "多选", "判断"):
                    self._watch_pipeline_ocr = True
                    self._watch_ai_token = hashlib.sha1(png).hexdigest()
                    self._watch_ocr_retried = False
                    self.watch_status.setText(
                        "XML 已读取题干/选项 · 文本模型作答中…"
                    )
                    self._append_log(
                        "实时识题：XML 直接提供题干和选项，跳过 OCR。",
                        "ok",
                    )
                    self._watch_ai_done(xml_text)
                    return
        self._start_watch_ai(png, vision)

    def _watch_vision_provider(self):
        best = getattr(self.ai_page, "best_vision_provider", None)
        if callable(best):
            return best()
        selected = self.ai_page.providers.get(self.ai_page.selected_key)
        if selected is not None and selected.ready and selected.supports_vision:
            return selected
        doubao = self.ai_page.providers.get("doubao")
        if doubao is not None and doubao.ready and doubao.supports_vision:
            return doubao
        return None

    def _start_watch_ai(self, png: bytes, vision) -> None:
        self._watch_pipeline_ocr = (
            self.ocr_pipeline_check.isChecked() and not self._watch_force_vision
        )
        self.watch_result.setHtml(
            '<p style="color:#6F8A9C;font-size:12px;">'
            + (
                "AI 正在转写题目，随后交给本地文本模型作答…"
                if self._watch_pipeline_ocr
                else "AI 正在识别新题…"
            )
            + "</p>"
        )
        self._watch_ai_token = hashlib.sha1(png).hexdigest()
        prompt = OCR_PROMPT if self._watch_pipeline_ocr else WATCH_PROMPT
        worker = WatchAnalyzeWorker(png, vision.ai_config(), prompt, self)
        self._watch_ai_worker = worker
        worker.done.connect(self._watch_ai_done)
        worker.failed.connect(self._watch_ai_failed)
        worker.finished.connect(lambda: self._watch_ai_finished(worker))
        worker.start()

    def _watch_ai_done(self, text: str) -> None:
        current = hashlib.sha1(self._watch_last_png).hexdigest()
        if self._watch_ai_token and current != self._watch_ai_token:
            self.watch_result.setHtml(
                '<p style="color:#A56A16;font-size:12px;">'
                "画面已经切换，上一题的识别结果已丢弃，避免在报告/成绩页误点。"
                "</p>"
            )
            self.watch_status.setText("画面已切换 · 丢弃上一题的旧结果")
            self._append_log(
                "实时识题：AI 返回时画面已变化，已丢弃旧题结果，不自动点击。",
                "warn",
            )
            return
        self._mirror_realtime_parse(text)
        if self._watch_pipeline_ocr:
            ui_text = self._ui_quiz_text()
            if ui_text:
                text = ui_text
                self._mirror_realtime_parse(text)
            if not self._ocr_has_option_text(text):
                if not self._watch_ocr_retried:
                    self._watch_ocr_retried = True
                    self._start_ocr_retry()
                    return
                self._append_log(
                    "本地 OCR：两轮都没有转出选项文字，改用视觉模型直接作答。",
                    "warn",
                )
                self._start_direct_vision()
                return
            _ui_selected, ui_type = self._ui_quiz_state()
            qtype, type_source = self._resolve_question_type(text, ui_type)
            text = self._apply_question_type(text, qtype)
            if (qtype, type_source) != self._last_type_key:
                self._last_type_key = (qtype, type_source)
                self._append_log(
                    f"题型识别：{qtype}（来源：{type_source}）", "muted"
                )
            self._watch_ocr_text = text
            self._watch_ocr_token = self._watch_ai_token
            provider = self._text_answer_provider()
            if provider is None:
                self.watch_result.setHtml(
                    '<p style="color:#A56A16;font-size:12px;">'
                    "OCR 已完成，但没有可用的本地文本模型；"
                    "请在 API 设置里配置 DeepSeek 或 Qwen 文本模型。</p>"
                )
                self.watch_status.setText("缺少文本模型 · 未作答")
                self._append_log(
                    "本地 OCR：转写完成，但没有文本模型，未作答。", "warn"
                )
                return
            body = html.escape(text).replace(chr(10), "<br>")
            self.watch_result.setHtml(
                '<p style="color:#2F80ED;font-size:11px;font-weight:600;">'
                "OCR 转写完成 · 文本模型作答中</p>"
                f'<p style="color:#31566D;font-size:12px;line-height:1.55;">'
                f"{body}</p>"
            )
            self.watch_status.setText(
                f"OCR 完成 · {provider.name} · {provider.model} 作答中…"
            )
            strategy = strategy_for(qtype)
            if strategy is None:
                self.watch_status.setText("题型未确认 · 未作答")
                return
            snapshot = QuizSnapshot(
                qtype=qtype,
                raw_text=text,
                source=type_source,
            )
            worker = AnswerWorker(
                strategy.build_prompt(snapshot),
                provider.ai_config(),
                self,
                max_tokens=800,
            )
            self._watch_text_worker = worker
            worker.done.connect(self._watch_text_done)
            worker.failed.connect(self._watch_text_failed)
            worker.finished.connect(lambda: self._watch_text_finished(worker))
            worker.start()
            return
        body = html.escape(text).replace(chr(10), "<br>")
        self.watch_result.setHtml(
            '<p style="color:#2F80ED;font-size:11px;font-weight:600;">'
            "AI 作答与解析</p>"
            f'<p style="color:#31566D;font-size:12px;line-height:1.55;">'
            f"{body}</p>"
        )
        letters = self._answer_letters(text)
        if self.auto_tap_check.isChecked() and letters:
            self._start_answer_recheck(text, letters)
            return
        self.watch_status.setText("已识别新题 · 截图已更新，上一张已删除")
        self._append_log("实时识题：已识别新题并更新截图。", "ok")
        if self.auto_tap_check.isChecked():
            self._maybe_auto_tap(text)

    @staticmethod
    def _ocr_has_option_text(text: str) -> bool:
        option_cjk = 0
        for line in (text or "").splitlines():
            match = re.match(r"\s*([A-H])\s*[:：]\s*(.+)", line)
            if not match:
                continue
            if len(re.findall(r"[\u4e00-\u9fff]", match.group(2))) >= 2:
                option_cjk += 1
        return option_cjk >= 2

    def _ui_dump(self):
        device = self.device_provider()
        if device is None or not device.online:
            return None
        key = hashlib.sha1(self._watch_last_png).hexdigest()
        if self._ui_cache_key == key and self._ui_cache_dump is not None:
            return self._ui_cache_dump
        try:
            dump = dump_quiz(device.serial)
        except Exception:  # noqa: BLE001
            return None
        self._ui_cache_key = key
        self._ui_cache_dump = dump
        return dump

    def _ui_option_points(self) -> dict[str, tuple[int, int]]:
        dump = self._ui_dump()
        if dump is None:
            return {}
        points: dict[str, tuple[int, int]] = {}
        for option in dump.options:
            label = (option.label or "").strip().upper()[:1]
            if label in OPTION_LETTERS:
                points[label] = option.center
        # Raw XML fallback: some WebViews expose option label nodes but the
        # option parser returns an empty list. Their label bounds sit on the
        # left circle/text area and are reliable tap targets.
        for node in dump.nodes:
            match = re.match(r"\s*选项\s*([A-H])", node.label or "")
            if match:
                points.setdefault(match.group(1).upper(), node.center)
        return points

    def _safe_tap_point(
        self,
        letter: str,
        xml_points: dict[str, tuple[int, int]],
        image: QImage,
        rows: list[int],
        count: int,
        source: str,
    ) -> tuple[int, int] | None:
        row_y = None
        if (
            len(rows) == count
            and letter in OPTION_LETTERS[:count]
            and not image.isNull()
        ):
            row_y = rows[OPTION_LETTERS.index(letter)]
        if letter in xml_points:
            x, y = xml_points[letter]
            if row_y is not None:
                tolerance = max(70, int(image.height() * 0.035))
                if abs(y - row_y) > tolerance:
                    self._append_log(
                        f"{source}：{letter} 的 XML 坐标偏移 "
                        f"{abs(y - row_y)}px，回退截图圆圈。",
                        "warn",
                    )
                    return _option_circle_x(image, row_y), row_y
            return x, y
        if row_y is not None:
            return _option_circle_x(image, row_y), row_y
        return None

    def _ui_option_bounds(
        self,
    ) -> dict[str, tuple[int, int, int, int]]:
        dump = self._ui_dump()
        if dump is None:
            return {}
        return {
            option.label: option.bounds
            for option in dump.options
            if option.label in OPTION_LETTERS
        }

    def _random_tap_point(
        self,
        letter: str,
        point: tuple[int, int],
        bounds: tuple[int, int, int, int] | None,
    ) -> tuple[int, int]:
        if not bool(
            self._quiz_settings.value("quiz/random_tap", False, bool)
        ):
            return point
        x, y = point
        if bounds is not None:
            x1, y1, x2, y2 = bounds
            width, height = x2 - x1, y2 - y1
            if width > 24 and height > 16:
                margin_x = max(4, min(18, width // 6))
                margin_y = max(3, min(14, height // 6))
                x = random.randint(x1 + margin_x, x2 - margin_x)
                y = random.randint(y1 + margin_y, y2 - margin_y)
        else:
            x += random.randint(-18, 18)
            y += random.randint(-10, 10)
        self._append_log(
            f"随机误差：{letter} 在选项内取点 ({x}, {y})。", "muted"
        )
        return x, y

    def _ui_quiz_text(self) -> str | None:
        """Build question text from raw UI XML, bypassing OCR when possible."""
        device = self.device_provider()
        if device is None or not device.online:
            return None
        dump = self._ui_dump()
        if dump is None:
            return None
        raw = dump.xml or ""
        texts = [
            html.unescape(item)
            for item in re.findall(r'text="([^"]*)"', raw)
            if item.strip()
        ]
        qtype = None
        type_index = -1
        for index, item in enumerate(texts):
            if "单选题" in item:
                qtype, type_index = "单选", index
                break
            if "多选题" in item:
                qtype, type_index = "多选", index
                break
            if "判断题" in item:
                qtype, type_index = "判断", index
                break
        options: dict[str, str] = {}
        first_option = -1
        for index, item in enumerate(texts):
            match = re.match(
                r"选项\s*([A-H])\s*[.、:：]\s*(.*)", item, re.S
            )
            if not match:
                continue
            body = match.group(2).replace("已选择", "").strip()
            if not body:
                continue
            if first_option < 0:
                first_option = index
            options[match.group(1)] = body
        if len(options) < 2:
            return None
        candidates: list[str] = []
        start = type_index + 1 if type_index >= 0 else 0
        end = first_option if first_option >= 0 else len(texts)
        for item in texts[start:end]:
            if "选项" in item or "单选题" in item or "多选题" in item:
                continue
            if len(item) >= 8:
                candidates.append(item)
        if not candidates:
            candidates = [
                item
                for item in texts
                if len(item) >= 8
                and not re.match(r"选项\s*[A-H]", item)
            ]
        question = max(candidates, key=len) if candidates else "未识别到题干"
        count = max(OPTION_LETTERS.index(letter) for letter in options) + 1
        lines = [
            f"题型：{qtype or ('判断' if count == 2 else '未知')}",
            f"题干：{question}",
            f"选项数量：{count}",
            "选项：",
        ]
        for letter in OPTION_LETTERS[:count]:
            if letter in options:
                lines.append(f"{letter}: {options[letter]}")
        return "\n".join(lines)

    def _ui_quiz_state(self) -> tuple[list[str] | None, str | None]:
        """Read selected labels and question type from UIAutomator when possible."""
        device = self.device_provider()
        if device is None or not device.online:
            return None, None
        dump = self._ui_dump()
        if dump is None:
            return None, None
        raw = dump.question + "\n" + dump.xml
        qtype = None
        if "单选题" in raw:
            qtype = "单选"
        elif "多选题" in raw:
            qtype = "多选"
        elif "判断题" in raw:
            qtype = "判断"
        if not dump.options:
            # uiautomator parsing can miss the option nodes while the raw XML
            # still contains the type label and the "已选择" suffix. Keep the
            # type/state usable instead of falling back to noisy pixels.
            selected = re.findall(
                r"选项([A-H])[^\"<]*已选择", raw
            )
            if not selected and qtype is None:
                return None, None
            return list(dict.fromkeys(selected)), qtype
        selected = [
            option.label
            for option in dump.options
            if "已选择" in (option.text or "")
        ]
        return selected, qtype

    def _start_ocr_retry(self) -> None:
        vision = self._watch_vision_provider()
        if vision is None:
            self._start_direct_vision()
            return
        self.watch_status.setText("OCR 没转出选项文字 · 换提示重转一次…")
        self._append_log(
            "本地 OCR：第一次只转出数字/坐标，换纯文字提示重转。", "warn"
        )
        worker = WatchAnalyzeWorker(
            self._watch_last_png,
            vision.ai_config(),
            OCR_RETRY_PROMPT,
            self,
        )
        self._watch_ocr_retry_worker = worker
        worker.done.connect(self._watch_ocr_retry_done)
        worker.failed.connect(self._watch_ocr_retry_failed)
        worker.finished.connect(lambda: self._watch_ocr_retry_finished(worker))
        worker.start()

    def _watch_ocr_retry_done(self, text: str) -> None:
        if not self._ocr_has_option_text(text):
            self._start_direct_vision()
            return
        self._watch_ai_done(text)

    def _watch_ocr_retry_failed(self, message: str) -> None:
        self._append_log(f"本地 OCR 重转失败：{message}，改用视觉直接作答。", "warn")
        self._start_direct_vision()

    def _watch_ocr_retry_finished(self, worker: WatchAnalyzeWorker) -> None:
        if self._watch_ocr_retry_worker is worker:
            self._watch_ocr_retry_worker = None
        self._watch_maybe_start_pending()

    def _start_direct_vision(self) -> None:
        vision = self._watch_vision_provider()
        if vision is None:
            self.watch_status.setText("没有视觉模型 · 未作答")
            return
        self._watch_pipeline_ocr = False
        self._watch_force_vision = True
        _ui_selected, ui_type = self._ui_quiz_state()
        qtype, _type_source = self._resolve_question_type("", ui_type)
        hint = {
            "单选": "这是单选题，答案只能有一个字母。",
            "多选": "这是多选题，必须给出全部正确字母。",
            "判断": "这是判断题，A=正确，B=错误，只给 A 或 B。",
        }.get(qtype, "")
        prompt = WATCH_PROMPT + (f"\n\n{hint}" if hint else "")
        self.watch_status.setText(
            ("OCR 不可用 · 视觉模型直接作答（" + qtype + "）…")
            if hint
            else "OCR 不可用 · 视觉模型直接作答…"
        )
        worker = WatchAnalyzeWorker(
            self._watch_last_png,
            vision.ai_config(),
            prompt,
            self,
        )
        self._watch_ai_worker = worker
        worker.done.connect(self._watch_ai_done)
        worker.failed.connect(self._watch_ai_failed)
        worker.finished.connect(lambda: self._watch_ai_finished(worker))
        worker.start()

    def _resolve_question_type(
        self, text: str, ui_type: str | None = None
    ) -> tuple[str, str]:
        manual = None
        combo = getattr(self, "type_override_combo", None)
        if combo is not None:
            manual = combo.currentData()
        if manual in ("单选", "多选", "判断"):
            return manual, "手动"
        if ui_type in ("单选", "多选", "判断"):
            return ui_type, "XML"
        if self._is_single_choice(text):
            return "单选", "OCR"
        if self._is_multi_choice(text):
            return "多选", "OCR"
        if self._is_judge_choice(text):
            return "判断", "OCR"
        count = re.search(r"选项(?:数量|数)\s*[:：]\s*(\d+)", text or "")
        if count and int(count.group(1)) == 2:
            return "判断", "选项数"
        return "未知", "未识别"

    def _apply_question_type(self, text: str, qtype: str) -> str:
        if qtype not in ("单选", "多选", "判断"):
            return text
        text = re.sub(
            r"(?m)^\s*(?:\d+\s*[.、)])?\s*题型\s*[:：].*$",
            "",
            text or "",
        )
        return f"题型：{qtype}\n" + text.lstrip()

    def _strategy_for_text(self, text: str):
        qtype, _source = self._resolve_question_type(text)
        return strategy_for(qtype)

    def _text_answer_provider(self):
        providers = getattr(self.ai_page, "providers", {})
        selected = providers.get(getattr(self.ai_page, "selected_key", ""))
        if selected is not None and selected.ready:
            return selected
        preferred = providers.get("deepseek")
        if preferred is not None and preferred.ready:
            return preferred
        for provider in providers.values():
            if provider.ready:
                return provider
        return None

    def _watch_text_done(self, text: str) -> None:
        current = hashlib.sha1(self._watch_last_png).hexdigest()
        if self._watch_ocr_token and current != self._watch_ocr_token:
            self.watch_status.setText("文本作答期间画面已切换 · 丢弃旧答案")
            self._append_log(
                "本地 OCR：文本模型返回时画面已变化，丢弃旧答案。", "warn"
            )
            return
        qtype, _source = self._resolve_question_type(self._watch_ocr_text)
        strategy = strategy_for(qtype)
        letters = (
            strategy.parse_answer(text)
            if strategy is not None
            else self._answer_letters(text)
        )
        if not letters:
            # R1 sometimes puts the conclusion in reasoning or omits the
            # prefix; the OCR pass occasionally leaves a valid answer line.
            letters = self._answer_letters(self._watch_ocr_text)
        if not letters:
            clean = re.sub(r"(?m)^\s*答案\s*[:：].*$", "", text).strip()
            tail = re.findall(r"(?m)^\s*([A-H])\s*$", clean)
            if tail:
                letters = [tail[-1]]
        if self._is_multi_choice(self._watch_ocr_text):
            option_letters = self._multi_option_letters(text)
            if len(option_letters) >= 2:
                if letters and set(option_letters) != set(letters):
                    self._append_log(
                        "多选题：逐项判断 "
                        + "、".join(option_letters)
                        + " 与答案行不一致，采用逐项结果。",
                        "warn",
                    )
                letters = option_letters
        if letters:
            self._mirror_realtime_parse(
                self._watch_ocr_text + "\n答案：" + "".join(letters)
            )
        if (
            letters
            and self._is_judge_choice(self._watch_ocr_text)
            and (len(letters) != 1 or letters[0] not in "AB")
        ):
            if not self._watch_judge_text:
                self._watch_judge_text = True
                provider = self._text_answer_provider()
                if provider is not None:
                    self.watch_status.setText(
                        "判断题答案不是 A/B · 按判断题重问一次…"
                    )
                    self._append_log(
                        "本地 OCR：判断题答案 "
                        + "、".join(letters)
                        + " 不是 A/B，按判断题重问。",
                        "warn",
                    )
                    worker = AnswerWorker(
                        JUDGE_TEXT_PROMPT.format(ocr=self._watch_ocr_text),
                        provider.ai_config(),
                        self,
                        max_tokens=80,
                    )
                    self._watch_judge_text_worker = worker
                    worker.done.connect(self._watch_judge_text_done)
                    worker.failed.connect(self._watch_text_failed)
                    worker.finished.connect(
                        lambda: self._watch_judge_text_finished(worker)
                    )
                    worker.start()
                    return
            self.watch_status.setText("判断题重问仍不是 A/B · 未点击")
            self._append_log(
                "本地 OCR：判断题重问仍不是 A/B，未点击。", "warn"
            )
            return
        if (
            letters
            and self._is_multi_choice(self._watch_ocr_text)
            and len(letters) < 2
        ):
            if not self._watch_multi_text:
                self._watch_multi_text = True
                provider = self._text_answer_provider()
                if provider is not None:
                    self.watch_status.setText(
                        "多选题只给了一个字母 · 要求补全全部正确项…"
                    )
                    self._append_log(
                        "本地 OCR：多选题只给 "
                        + "、".join(letters)
                        + "，按多选重问全部字母。",
                        "warn",
                    )
                    worker = AnswerWorker(
                        MULTI_TEXT_PROMPT.format(ocr=self._watch_ocr_text),
                        provider.ai_config(),
                        self,
                        max_tokens=800,
                    )
                    self._watch_multi_text_worker = worker
                    worker.done.connect(self._watch_multi_text_done)
                    worker.failed.connect(self._watch_text_failed)
                    worker.finished.connect(
                        lambda: self._watch_multi_text_finished(worker)
                    )
                    worker.start()
                    return
            self.watch_status.setText(
                "多选题仍只给一个字母 · 未点击"
            )
            self._append_log(
                "本地 OCR：多选题重问仍只有一个字母，未点击。", "warn"
            )
            return
        if (
            letters
            and self._is_single_choice(self._watch_ocr_text)
            and len(letters) != 1
        ):
            if not self._watch_single_text:
                self._watch_single_text = True
                provider = self._text_answer_provider()
                if provider is not None:
                    self.watch_status.setText(
                        "单选题却给了多个字母 · 按单选重问一次…"
                    )
                    self._append_log(
                        "本地 OCR：单选题答案 "
                        + "、".join(letters)
                        + " 不是单答案，按单选重问。",
                        "warn",
                    )
                    worker = AnswerWorker(
                        SINGLE_TEXT_PROMPT.format(ocr=self._watch_ocr_text),
                        provider.ai_config(),
                        self,
                        max_tokens=80,
                    )
                    self._watch_single_text_worker = worker
                    worker.done.connect(self._watch_single_text_done)
                    worker.failed.connect(self._watch_text_failed)
                    worker.finished.connect(
                        lambda: self._watch_single_text_finished(worker)
                    )
                    worker.start()
                    return
            self.watch_status.setText(
                "单选题重问仍不是单答案 · 未点击"
            )
            self._append_log(
                "本地 OCR：单选题重问仍不是单答案，未点击。", "warn"
            )
            return
        if not letters and not self._watch_text_retry:
            self._watch_text_retry = True
            provider = self._text_answer_provider()
            if provider is not None:
                self.watch_status.setText(
                    "文本模型没给出答案 · 用短提示再问一次…"
                )
                self._append_log(
                    "本地 OCR：第一次没解析到答案，改用短提示重问。",
                    "warn",
                )
                worker = AnswerWorker(
                    SHORT_TEXT_PROMPT.format(ocr=self._watch_ocr_text),
                    provider.ai_config(),
                    self,
                    max_tokens=80,
                )
                self._watch_text_retry_worker = worker
                worker.done.connect(self._watch_text_retry_done)
                worker.failed.connect(self._watch_text_failed)
                worker.finished.connect(
                    lambda: self._watch_text_retry_finished(worker)
                )
                worker.start()
                return
        if not letters:
            self.watch_status.setText("文本模型没有给出答案字母 · 未点击")
            self._append_log(
                "本地 OCR：文本模型没有返回答案字母，未点击。", "warn"
            )
            return
        if (
            qtype == "多选"
            and len(letters) >= 2
            and not self._multi_verified
            and self.auto_tap_check.isChecked()
            and self._text_answer_provider() is not None
        ):
            self._start_multi_scope_verify(letters)
            return
        clean_ocr = re.sub(
            r"(?m)^\s*答案\s*[:：].*$", "", self._watch_ocr_text
        ).rstrip()
        final_text = clean_ocr + "\n答案：" + "".join(letters)
        body = html.escape(text).replace(chr(10), "<br>")
        self.watch_result.setHtml(
            '<p style="color:#2F80ED;font-size:11px;font-weight:600;">'
            "OCR + 文本模型作答</p>"
            f'<p style="color:#31566D;font-size:12px;line-height:1.55;">'
            f"{body}</p>"
        )
        self.watch_status.setText(
            "文本模型答案 " + "、".join(letters) + " · 准备点击"
        )
        self._append_log(
            "本地 OCR + 文本模型：答案 " + "、".join(letters) + "。", "ok"
        )
        if self.auto_tap_check.isChecked():
            self._maybe_auto_tap(final_text)

    def _watch_text_failed(self, message: str) -> None:
        self.watch_status.setText(f"文本模型作答失败：{message} · 未点击")
        self._append_log(f"本地 OCR：文本模型失败：{message}", "error")

    def _watch_text_retry_done(self, text: str) -> None:
        current = hashlib.sha1(self._watch_last_png).hexdigest()
        if self._watch_ocr_token and current != self._watch_ocr_token:
            return
        letters = self._answer_letters(text)
        if not letters:
            tail = re.findall(r"[A-H]", (text or "").upper())
            if tail:
                letters = [tail[-1]]
        if not letters:
            letters = self._answer_letters(self._watch_ocr_text)
        if not letters:
            self.watch_status.setText("短提示也没有给出答案字母 · 未点击")
            self._append_log(
                "本地 OCR：短提示仍没有答案字母，未点击。", "warn"
            )
            return
        clean_ocr = re.sub(
            r"(?m)^\s*答案\s*[:：].*$", "", self._watch_ocr_text
        ).rstrip()
        final_text = clean_ocr + "\n答案：" + "".join(letters)
        self.watch_result.setHtml(
            '<p style="color:#2F80ED;font-size:11px;font-weight:600;">'
            "OCR + 文本模型作答（短提示）</p>"
            f'<p style="color:#31566D;font-size:12px;line-height:1.55;">'
            f"{html.escape(text).replace(chr(10), '<br>')}</p>"
        )
        self.watch_status.setText(
            "文本模型答案 " + "、".join(letters) + " · 准备点击"
        )
        self._append_log(
            "本地 OCR：短提示得到答案 " + "、".join(letters) + "。", "ok"
        )
        if self.auto_tap_check.isChecked():
            self._maybe_auto_tap(final_text)

    def _watch_single_text_done(self, text: str) -> None:
        current = hashlib.sha1(self._watch_last_png).hexdigest()
        if self._watch_ocr_token and current != self._watch_ocr_token:
            return
        letters = self._answer_letters(text) or re.findall(r"[A-H]", text or "")[-1:]
        if len(letters) != 1:
            self.watch_status.setText("单选题重问仍不是单答案 · 未点击")
            self._append_log(
                "本地 OCR：单选题重问仍不是单答案，未点击。", "warn"
            )
            return
        clean_ocr = re.sub(
            r"(?m)^\s*答案\s*[:：].*$", "", self._watch_ocr_text
        ).rstrip()
        final_text = clean_ocr + "\n答案：" + letters[0]
        self.watch_status.setText("单选题答案 " + letters[0] + " · 准备点击")
        self._append_log(
            "本地 OCR：单选题重问得到 " + letters[0] + "。", "ok"
        )
        if self.auto_tap_check.isChecked():
            self._maybe_auto_tap(final_text)

    def _watch_single_text_finished(self, worker: AnswerWorker) -> None:
        if self._watch_single_text_worker is worker:
            self._watch_single_text_worker = None
        self._watch_maybe_start_pending()

    def _start_multi_scope_verify(self, first: list[str]) -> None:
        provider = self._text_answer_provider()
        strategy = strategy_for("多选")
        if provider is None or strategy is None:
            self._multi_verified = True
            return
        self._multi_verify_first = list(first)
        snapshot = QuizSnapshot(
            qtype="多选", raw_text=self._watch_ocr_text
        )
        self.watch_status.setText(
            "多选第一次 "
            + "、".join(first)
            + " · 正在按题干范围复核…"
        )
        self._append_log(
            "多选题：第一次 "
            + "、".join(first)
            + "，做一次范围复核，排除超纲项。",
            "muted",
        )
        worker = AnswerWorker(
            strategy.verify_prompt(snapshot),
            provider.ai_config(),
            self,
            max_tokens=800,
        )
        self._multi_verify_worker = worker
        worker.done.connect(self._multi_scope_done)
        worker.failed.connect(self._multi_scope_failed)
        worker.finished.connect(
            lambda: self._multi_scope_finished(worker)
        )
        worker.start()

    def _multi_scope_done(self, text: str) -> None:
        current = hashlib.sha1(self._watch_last_png).hexdigest()
        if self._watch_ocr_token and current != self._watch_ocr_token:
            return
        strategy = strategy_for("多选")
        second = strategy.parse_answer(text) if strategy else []
        if len(second) < 2:
            self.watch_status.setText("多选范围复核没有完整答案 · 未点击")
            self._append_log(
                "多选题范围复核：没有给出至少两个正确项，未点击。",
                "warn",
            )
            return
        first = list(self._multi_verify_first)
        common = [item for item in first if item in set(second)]
        if len(common) < 2:
            self.watch_status.setText("多选范围复核交集不足两个 · 未点击")
            self._append_log(
                "多选题：两次答案交集不足两个，未点击。", "warn"
            )
            return
        self._multi_verified = True
        clean_ocr = re.sub(
            r"(?m)^\s*答案\s*[:：].*$", "", self._watch_ocr_text
        ).rstrip()
        final_text = clean_ocr + "\n答案：" + "".join(common)
        self.watch_status.setText(
            "多选最终 " + "、".join(common) + " · 准备点击"
        )
        self._append_log(
            "多选题：第一次 "
            + "、".join(first)
            + "，范围复核 "
            + "、".join(second)
            + "，取交集 "
            + "、".join(common)
            + "。",
            "ok",
        )
        self._maybe_auto_tap(final_text)

    def _multi_scope_failed(self, message: str) -> None:
        self.watch_status.setText(f"多选范围复核失败：{message} · 未点击")
        self._append_log(
            f"多选题范围复核失败：{message}，未点击。", "warn"
        )

    def _multi_scope_finished(self, worker: AnswerWorker) -> None:
        if self._multi_verify_worker is worker:
            self._multi_verify_worker = None
        self._watch_maybe_start_pending()

    def _watch_multi_text_done(self, text: str) -> None:
        current = hashlib.sha1(self._watch_last_png).hexdigest()
        if self._watch_ocr_token and current != self._watch_ocr_token:
            return
        letters = self._answer_letters(text)
        option_letters = self._multi_option_letters(text)
        if len(option_letters) >= 2:
            letters = option_letters
        if len(letters) < 2:
            self.watch_status.setText("多选题重问仍只有一个字母 · 未点击")
            self._append_log(
                "本地 OCR：多选题重问仍只有一个字母，未点击。", "warn"
            )
            return
        clean_ocr = re.sub(
            r"(?m)^\s*答案\s*[:：].*$", "", self._watch_ocr_text
        ).rstrip()
        final_text = clean_ocr + "\n答案：" + "".join(letters)
        self.watch_status.setText(
            "多选答案 " + "、".join(letters) + " · 准备点击"
        )
        self._append_log(
            "本地 OCR：多选题重问得到 " + "、".join(letters) + "。", "ok"
        )
        if self.auto_tap_check.isChecked():
            self._maybe_auto_tap(final_text)

    def _watch_multi_text_finished(self, worker: AnswerWorker) -> None:
        if self._watch_multi_text_worker is worker:
            self._watch_multi_text_worker = None
        self._watch_maybe_start_pending()

    def _watch_judge_text_done(self, text: str) -> None:
        current = hashlib.sha1(self._watch_last_png).hexdigest()
        if self._watch_ocr_token and current != self._watch_ocr_token:
            return
        letters = self._answer_letters(text) or re.findall(r"[A-H]", text or "")
        if len(letters) != 1 or letters[0] not in "AB":
            self.watch_status.setText("判断题重问仍不是 A/B · 未点击")
            self._append_log(
                "本地 OCR：判断题重问仍不是 A/B，未点击。", "warn"
            )
            return
        clean_ocr = re.sub(
            r"(?m)^\s*答案\s*[:：].*$", "", self._watch_ocr_text
        ).rstrip()
        final_text = clean_ocr + "\n答案：" + letters[0]
        self.watch_status.setText("判断题答案 " + letters[0] + " · 准备点击")
        self._append_log(
            "本地 OCR：判断题重问得到 " + letters[0] + "。", "ok"
        )
        if self.auto_tap_check.isChecked():
            self._maybe_auto_tap(final_text)

    def _watch_judge_text_finished(self, worker: AnswerWorker) -> None:
        if self._watch_judge_text_worker is worker:
            self._watch_judge_text_worker = None
        self._watch_maybe_start_pending()

    def _watch_text_retry_finished(self, worker: AnswerWorker) -> None:
        if self._watch_text_retry_worker is worker:
            self._watch_text_retry_worker = None
        self._watch_maybe_start_pending()

    def _watch_text_finished(self, worker: AnswerWorker) -> None:
        if self._watch_text_worker is worker:
            self._watch_text_worker = None
        self._watch_maybe_start_pending()

    @staticmethod
    def _answer_letters(text: str) -> list[str]:
        matches = re.findall(
            r"答案\s*[:：]\s*([A-Ha-h][A-Ha-h,，、/\s]*)",
            text or "",
        )
        if matches:
            return list(
                dict.fromkeys(re.findall(r"[A-H]", matches[-1].upper()))
            )
        judgment = re.search(
            r"答案\s*[:：]\s*(对|正确|√|是|错|错误|×|否)", text or ""
        )
        if judgment:
            return ["A" if judgment.group(1) in ("对", "正确", "√", "是") else "B"]
        # Some local models drop the "答案：" prefix and return a bare line
        # like "B" followed by option coordinates.
        standalone = re.findall(
            r"(?m)^\s*([A-H])\s*$", (text or "").upper()
        )
        if standalone:
            return [standalone[-1]]
        return []

    @staticmethod
    def _is_single_choice(text: str) -> bool:
        return ("单选" in (text or "")) and ("多选" not in (text or ""))

    @staticmethod
    def _is_multi_choice(text: str) -> bool:
        return "多选" in (text or "") and "单选" not in (text or "")

    @staticmethod
    def _multi_option_letters(text: str) -> list[str]:
        letters: list[str] = []
        for line in (text or "").splitlines():
            match = re.match(r"\s*([A-H])\s*[:：]\s*(.+)", line)
            if not match:
                continue
            body = match.group(2).strip()
            head = re.split(r"[—\-–:：]", body, maxsplit=1)[0].strip()
            if "正确" in head or "√" in head or head.startswith("对"):
                letters.append(match.group(1).upper())
        return list(dict.fromkeys(letters))

    @classmethod
    def _judge_letter(cls, text: str) -> str:
        letters = cls._answer_letters(text)
        if len(letters) == 1 and letters[0] in "AB":
            return letters[0]
        standalone = re.findall(r"(?m)^\s*([AB])\s*$", (text or "").upper())
        if standalone:
            return standalone[-1]
        match = re.search(
            r"(?:答案|判断|选择|是)\s*[:：]?\s*([AB])", (text or "").upper()
        )
        if match:
            return match.group(1)
        return ""

    @staticmethod
    def _is_judge_choice(text: str) -> bool:
        return (
            "判断" in (text or "")
            and "单选" not in (text or "")
            and "多选" not in (text or "")
        )

    def _start_answer_recheck(self, text: str, letters: list[str]) -> None:
        vision = self._watch_vision_provider()
        if vision is None:
            self.watch_status.setText("没有视觉模型，无法二次核对答案 · 未点击")
            return
        self._watch_first_text = text
        self._watch_first_letters = list(letters)
        self._watch_first_vision = vision
        self._watch_recheck_single = self._is_single_choice(text)
        self._watch_recheck_judge = self._is_judge_choice(text)
        self._watch_judge_votes = []
        self._watch_check_token = self._watch_ai_token
        if self._watch_recheck_single and len(letters) > 1:
            self.watch_status.setText(
                "单选题第一次却给出多个答案 · 正在按单选重判…"
            )
            self._append_log(
                "自动作答：单选题第一次返回 "
                + "、".join(letters)
                + "，改按单选题重判。",
                "warn",
            )
        else:
            self.watch_status.setText(
                "第一次答案 " + "、".join(letters) + " · 正在独立复核…"
            )
            self._append_log(
                "自动作答：第一次答案 "
                + "、".join(letters)
                + "，开始二次核对。",
                "muted",
            )
        if self._watch_recheck_judge:
            prompt = JUDGE_RECHECK_PROMPT
        elif self._watch_recheck_single:
            prompt = SINGLE_RECHECK_PROMPT.format(answer="".join(letters))
        else:
            prompt = RECHECK_PROMPT.format(answer="".join(letters))
        worker = WatchAnalyzeWorker(
            self._watch_last_png, vision.ai_config(), prompt, self
        )
        self._watch_check_worker = worker
        worker.done.connect(self._watch_check_done)
        worker.failed.connect(self._watch_check_failed)
        worker.finished.connect(lambda: self._watch_check_finished(worker))
        worker.start()

    def _watch_check_done(self, text: str) -> None:
        current = hashlib.sha1(self._watch_last_png).hexdigest()
        if self._watch_check_token and current != self._watch_check_token:
            self.watch_status.setText("复核期间画面已切换 · 丢弃旧答案")
            self._append_log(
                "自动作答：二次核对期间画面已变化，丢弃旧答案。", "warn"
            )
            return
        second = self._answer_letters(text)
        if self._watch_recheck_judge:
            judge_second = self._judge_letter(text)
            if judge_second in "AB":
                second = [judge_second]
        self._watch_recheck_second_letter = second[0] if len(second) == 1 else ""
        first = list(self._watch_first_letters)
        if not second:
            self.watch_status.setText("二次核对没有返回答案 · 未自动点击")
            self._append_log(
                "自动作答：二次核对没有解析出答案，已阻止点击。",
                "warn",
            )
            return
        if self._watch_recheck_single:
            if len(second) != 1:
                # The first pass already produced a valid single answer.
                # The recheck sometimes repeats the option list and returns
                # several letters; do not let that invalidate the first pass.
                if len(first) == 1:
                    self.watch_status.setText(
                        "复核返回多个字母 · 采用第一次单选答案 "
                        + first[0]
                    )
                    self._append_log(
                        "自动作答：单选题复核返回 "
                        + "、".join(second)
                        + "，采用第一次单选答案 "
                        + first[0]
                        + "。",
                        "warn",
                    )
                    self._maybe_auto_tap(self._watch_first_text)
                    return
                self.watch_status.setText(
                    "单选题复核仍返回多个答案 · 未点击"
                )
                self._append_log(
                    "自动作答：单选题复核仍返回 "
                    + "、".join(second)
                    + "，未点击。",
                    "warn",
                )
                return
            if len(first) != 1:
                self.watch_status.setText(
                    "按单选题重判为 " + second[0] + " · 准备点击"
                )
                self._append_log(
                    "自动作答：单选题重判为 " + second[0] + "。", "ok"
                )
                self._maybe_auto_tap(
                    "题型：单选\n答案：" + second[0]
                )
                return
            if second == first:
                self.watch_status.setText(
                    "两次答案一致：" + second[0] + " · 准备点击"
                )
                self._append_log(
                    "自动作答：两次答案一致（" + second[0] + "）。", "ok"
                )
                self._maybe_auto_tap(self._watch_first_text)
                return
            self.watch_status.setText(
                f"单选题两次答案不同（{first[0]} / {second[0]}）· 未点击"
            )
            self._append_log(
                f"自动作答：单选题两次答案不同（{first[0]} / {second[0]}），"
                "未点击。",
                "warn",
            )
            return
        if self._watch_recheck_judge and set(second) != set(first):
            if not self._watch_judge_tiebreak:
                self._start_judge_tiebreak()
                return
            self.watch_status.setText("判断题两次不一致，第三次仍未定 · 未点击")
            self._append_log(
                "自动作答：判断题三次仍无法形成多数，未点击。", "warn"
            )
            return
        if set(second) != set(first):
            first_text = "、".join(first)
            second_text = "、".join(second)
            self.watch_result.setHtml(
                '<p style="color:#C45353;font-size:12px;">'
                f"两次答案不一致：第一次 {first_text}，复核 {second_text}。"
                "为避免点错，本次不自动点击。</p>"
            )
            self.watch_status.setText(
                f"两次答案不一致（{first_text} / {second_text}）· 未点击"
            )
            self._append_log(
                f"自动作答：两次答案不一致（{first_text} / {second_text}），"
                "未点击。",
                "warn",
            )
            return
        self.watch_status.setText(
            "两次答案一致：" + "、".join(first) + " · 准备点击"
        )
        self._append_log(
            "自动作答：两次答案一致（" + "、".join(first) + "）。", "ok"
        )
        self._maybe_auto_tap(self._watch_first_text)

    def _watch_check_failed(self, message: str) -> None:
        self.watch_status.setText(f"二次核对失败：{message} · 未自动点击")
        self._append_log(
            f"自动作答：二次核对失败（{message}），已阻止点击。", "error"
        )

    def _watch_check_finished(self, worker: WatchAnalyzeWorker) -> None:
        if self._watch_check_worker is worker:
            self._watch_check_worker = None
        self._watch_maybe_start_pending()

    def _start_judge_tiebreak(self) -> None:
        vision = self._watch_vision_provider()
        if vision is None:
            self.watch_status.setText("没有视觉模型 · 判断题第三次未做")
            return
        self._watch_judge_tiebreak = True
        self._watch_judge_votes = [
            self._watch_first_letters[0] if self._watch_first_letters else "",
        ]
        self.watch_status.setText("判断题两次不一致 · 第三次独立裁决…")
        self._append_log(
            "自动作答：判断题前两次不一致，开始第三次独立裁决。", "warn"
        )
        worker = WatchAnalyzeWorker(
            self._watch_last_png,
            vision.ai_config(),
            JUDGE_RECHECK_PROMPT,
            self,
        )
        self._watch_judge_tiebreak_worker = worker
        worker.done.connect(self._watch_judge_tiebreak_done)
        worker.failed.connect(self._watch_judge_tiebreak_failed)
        worker.finished.connect(
            lambda: self._watch_judge_tiebreak_finished(worker)
        )
        worker.start()

    def _watch_judge_tiebreak_done(self, text: str) -> None:
        current = hashlib.sha1(self._watch_last_png).hexdigest()
        if self._watch_check_token and current != self._watch_check_token:
            return
        third_letter = self._judge_letter(text)
        if third_letter not in "AB":
            self.watch_status.setText("判断题第三次也没有 A/B · 未点击")
            self._append_log(
                "自动作答：判断题第三次没有 A/B，未点击。", "warn"
            )
            return
        votes = [self._watch_judge_votes[0], third_letter]
        if self._watch_recheck_second_letter in "AB":
            votes.append(self._watch_recheck_second_letter)
        chosen = "A" if votes.count("A") >= votes.count("B") else "B"
        self.watch_status.setText(
            f"判断题三次裁决：{' / '.join(votes)} → {chosen} · 准备点击"
        )
        self._append_log(
            "自动作答：判断题三次投票 "
            + " / ".join(votes)
            + "，采用 "
            + chosen
            + "。",
            "ok",
        )
        self._maybe_auto_tap("题型：判断\n答案：" + chosen)

    def _watch_judge_tiebreak_failed(self, message: str) -> None:
        self.watch_status.setText(f"判断题第三次失败：{message} · 未点击")
        self._append_log(
            f"自动作答：判断题第三次失败（{message}），未点击。", "warn"
        )

    def _watch_judge_tiebreak_finished(self, worker: WatchAnalyzeWorker) -> None:
        if self._watch_judge_tiebreak_worker is worker:
            self._watch_judge_tiebreak_worker = None
        self._watch_maybe_start_pending()

    def _watch_maybe_start_pending(self) -> None:
        if (
            self._watch_ai_worker is not None
            or self._watch_check_worker is not None
            or self._watch_text_worker is not None
            or self._watch_text_retry_worker is not None
            or self._watch_single_text_worker is not None
            or self._watch_multi_text_worker is not None
            or self._multi_verify_worker is not None
            or self._watch_judge_text_worker is not None
            or self._watch_ocr_retry_worker is not None
            or self._watch_judge_tiebreak_worker is not None
        ):
            return
        pending = self._watch_pending
        self._watch_pending = None
        if pending is not None and self._watch_worker is not None:
            png, vision = pending
            self._start_watch_ai(png, vision)

    def _maybe_auto_tap(self, text: str) -> None:
        if self._watch_auto_tapped:
            return
        ui_selected, ui_type = self._ui_quiz_state()
        self._ui_selected_before = ui_selected
        qtype, type_source = self._resolve_question_type(text, ui_type)
        self._current_qtype = qtype
        if qtype not in ("单选", "多选", "判断"):
            self.watch_status.setText(
                "题型未确认 · 请在「题型」下拉选择后重试"
            )
            self._append_log(
                "自动作答跳过：题型未确认，未点击。", "warn"
            )
            return
        text = self._apply_question_type(text, qtype)
        if (qtype, type_source) != self._last_type_key:
            self._last_type_key = (qtype, type_source)
            self._append_log(
                f"题型识别：{qtype}（来源：{type_source}）", "muted"
            )
        letters = self._answer_letters(text)
        if not letters:
            self.watch_status.setText("已识别题目，但没有找到答案字母 · 未点击")
            self._append_log("自动作答跳过：模型没有返回答案字母。", "warn")
            return
        is_single = qtype == "单选"
        if is_single and len(letters) != 1:
            self.watch_status.setText(
                "单选题却返回多个答案字母 · 已拒绝多选点击"
            )
            self._append_log(
                "自动作答跳过：单选题返回了 "
                + "、".join(letters)
                + "，拒绝多选。",
                "warn",
            )
            return
        is_multi = qtype == "多选"
        if qtype == "判断" and (
            len(letters) != 1 or letters[0] not in "AB"
        ):
            self.watch_status.setText("判断题只允许 A/B · 未点击")
            self._append_log(
                "自动作答跳过：判断题答案不是 A/B。", "warn"
            )
            return
        if is_multi and len(letters) < 2:
            self.watch_status.setText(
                "多选题只识别出一个答案字母 · 为防止漏选，未点击"
            )
            self._append_log(
                "自动作答跳过：题型为多选，但模型只给了 "
                + "、".join(letters)
                + "，拒绝只点一个。",
                "warn",
            )
            return

        image = QImage.fromData(self._watch_last_png)
        if image.isNull():
            return
        width, height = image.width(), image.height()
        device = self.device_provider()
        if not device or not device.online:
            self._append_log("自动作答跳过：设备未连接。", "warn")
            return

        box_pattern = re.compile(
            r"^[ \t]*(?:\d+\s*[.、)]\s*)?([A-H])\s*[:：]\s*\[?\s*"
            r"(\d+(?:\.\d+)?)\s*[,，]\s*(\d+(?:\.\d+)?)\s*[,，]\s*"
            r"(\d+(?:\.\d+)?)\s*[,，]\s*(\d+(?:\.\d+)?)",
            re.MULTILINE,
        )
        boxes: dict[str, tuple[float, float, float, float]] = {}
        for match in box_pattern.finditer(text or ""):
            box_letter = match.group(1).upper()
            boxes[box_letter] = tuple(float(match.group(i)) for i in range(2, 6))

        count_match = re.search(r"选项(?:数量|数)\s*[:：]\s*(\d+)", text or "")
        declared_count = int(count_match.group(1)) if count_match else None
        if declared_count is None:
            if boxes:
                declared_count = max(OPTION_LETTERS.index(item) for item in boxes) + 1
            elif letters:
                declared_count = max(OPTION_LETTERS.index(item) for item in letters) + 1
            else:
                declared_count = 4
        count = max(2, min(8, declared_count))

        # Primary path: rendered rows, for both 4-option and 2-option pages.
        rows = _find_option_rows(image, count)
        if len(rows) != count:
            self.watch_status.setText(
                "当前画面不是答题页（没有找到 A–H 选项行）· 未点击"
            )
            self._append_log(
                "自动作答跳过：当前截图没有可识别的选项行，"
                "可能是成绩/报告页，已阻止误点。",
                "warn",
            )
            return
        if all(item in OPTION_LETTERS[:count] for item in letters):
            # Tap the circle itself, not the middle of the option text. Some
            # quiz WebViews make only the circle hit-target reliably selectable.
            points = [
                (
                    _option_circle_x(image, rows[OPTION_LETTERS.index(item)]),
                    rows[OPTION_LETTERS.index(item)],
                )
                for item in letters
            ]
            self._schedule_taps(device, points, letters, "截图选项行", count)
            return

        # Two-option and multi-select questions fall back to the model's
        # per-option boxes. Only the options that actually exist are required.
        required = OPTION_LETTERS[:count]
        missing = [item for item in required if item not in boxes]
        if count >= 4:
            boxes, inferred = _fill_option_boxes(boxes)
            missing = [item for item in required if item not in boxes]
            if inferred:
                self._append_log(
                    "自动作答：模型缺 " + "、".join(inferred) + " 坐标，"
                    "已按 A–D 行距补全。",
                    "muted",
                )
        if missing:
            self.watch_status.setText(
                "选项坐标不全（缺 " + "、".join(missing) + "）· 为防止点错，未点击"
            )
            self._append_log(
                "自动作答跳过：模型没有给齐实际存在的选项框，拒绝猜坐标。",
                "warn",
            )
            return

        normalized = max(max(values) for values in boxes.values()) <= 1000
        pixel_boxes: dict[str, tuple[float, float, float, float]] = {}
        for box_letter, values in boxes.items():
            if normalized:
                pixel_boxes[box_letter] = (
                    values[0] / 1000 * width,
                    values[1] / 1000 * height,
                    values[2] / 1000 * width,
                    values[3] / 1000 * height,
                )
            else:
                pixel_boxes[box_letter] = values

        centers = {
            item: (
                (pixel_boxes[item][0] + pixel_boxes[item][2]) / 2,
                (pixel_boxes[item][1] + pixel_boxes[item][3]) / 2,
            )
            for item in required
        }
        ordered = [centers[item][1] for item in required]
        if ordered != sorted(ordered):
            self.watch_status.setText("选项框顺序异常 · 未点击")
            self._append_log("自动作答跳过：选项框的纵向顺序不合理。", "warn")
            return

        points: list[tuple[int, int]] = []
        for item in letters:
            if item not in centers:
                self._append_log(
                    f"自动作答跳过：答案 {item} 没有对应选项框。",
                    "warn",
                )
                return
            x = int(max(0, min(width - 1, centers[item][0])))
            y = int(max(0, min(height - 1, centers[item][1])))
            points.append((x, y))
        self._schedule_taps(device, points, letters, "视觉框", count)

    def _schedule_taps(
        self,
        device,
        points: list[tuple[int, int]],
        letters: list[str],
        source: str,
        count: int,
    ) -> None:
        delay = self._click_delay_ms()
        joined = "、".join(letters)
        if delay <= 0:
            self._tap_answers(device, points, letters, source, count)
            return
        self._watch_auto_tapped = True
        self.watch_status.setText(f"等待 {delay / 1000:.1f} 秒后点击 {joined}…")
        self._append_log(f"自动作答：{delay / 1000:.1f} 秒后点击 {joined}。", "muted")
        QTimer.singleShot(
            delay,
            lambda: self._delayed_taps(device, points, letters, source, count),
        )

    def _delayed_taps(
        self,
        device,
        points: list[tuple[int, int]],
        letters: list[str],
        source: str,
        count: int,
    ) -> None:
        if not self.auto_tap_check.isChecked():
            return
        if not self._watch_auto_tapped or self._watch_worker is None:
            return
        self._tap_answers(device, points, letters, source, count)

    def _tap_answers(
        self,
        device,
        points: list[tuple[int, int]],
        letters: list[str],
        source: str,
        count: int,
    ) -> None:
        self._ui_cache_key = ""
        self._ui_cache_dump = None
        self._pre_click_png = self._watch_last_png
        before_image = QImage.fromData(self._pre_click_png)
        self._pre_click_rows = _find_option_rows(before_image, count)
        selected_before: set[str] = set()
        # An empty XML selection list is not authoritative: some WebViews do
        # not append the "已选择" suffix until after a render. Falling back to
        # pixels avoids tapping an already-selected option off.
        if self._ui_selected_before:
            selected_before = set(self._ui_selected_before)
        elif len(self._pre_click_rows) == count:
            selected_before = set(
                _detect_selected_letters(
                    before_image, self._pre_click_rows
                )
                or []
            )
        expected = set(letters)
        missing = [letter for letter in letters if letter not in selected_before]
        extras = [
            letter for letter in OPTION_LETTERS[:count]
            if letter in selected_before and letter not in expected
        ]
        strategy = strategy_for(self._current_qtype)
        if strategy is None:
            self._append_log(
                "自动作答跳过：当前题型没有对应策略。", "warn"
            )
            return
        snapshot = QuizSnapshot(
            qtype=self._current_qtype,
            selected=frozenset(selected_before),
            rows=tuple(self._pre_click_rows),
            source="tap",
        )
        planned = strategy.plan_taps(selected_before, letters, count)
        tap_letters = [tap.letter for tap in planned]
        if planned:
            self._append_log(
                "自动作答策略："
                + "；".join(f"{tap.letter} {tap.reason}" for tap in planned),
                "muted",
            )
        point_map = dict(zip(letters, points))
        if len(self._pre_click_rows) == count:
            for i, letter in enumerate(OPTION_LETTERS[:count]):
                point_map.setdefault(
                    letter,
                    (
                        _option_circle_x(before_image, self._pre_click_rows[i]),
                        self._pre_click_rows[i],
                    ),
                )
        if selected_before:
            self._append_log(
                "自动作答：点击前已选 "
                + "、".join(sorted(selected_before))
                + ("；跳过已选，只点 " + "、".join(tap_letters)
                   if tap_letters else "；已满足答案，跳过点击"),
                "muted",
            )
        if self._watch_worker is not None:
            self._watch_worker.pause()
        used: dict[str, tuple[int, int]] = {
            letter: point_map[letter] for letter in letters
        }
        current_png = self._watch_last_png
        xml_points = self._ui_option_points()
        xml_bounds = self._ui_option_bounds()
        if xml_points:
            self._append_log(
                "自动作答：已用 UI XML 校正选项坐标 "
                + "、".join(sorted(xml_points)) + "。",
                "muted",
            )
        else:
            self._append_log(
                "自动作答：UI XML 选项坐标不可用，继续用截图行。",
                "muted",
            )
        try:
            for index, letter in enumerate(tap_letters):
                image = QImage.fromData(current_png)
                rows = _find_option_rows(image, count)
                point = self._safe_tap_point(
                    letter, xml_points, image, rows, count, "自动点击"
                )
                if point is None:
                    continue
                x, y = self._random_tap_point(
                    letter, point, xml_bounds.get(letter)
                )
                used[letter] = (x, y)
                run_adb(
                    ["shell", "input", "tap", str(x), str(y)],
                    serial=device.serial,
                    timeout=15,
                )
                if index + 1 < len(tap_letters):
                    # Re-read the layout before the next option: selecting an
                    # option can expand a result/explanation and push C/D down.
                    time.sleep(self._sim_option_gap_seconds())
                    current_png = run_adb(
                        ["exec-out", "screencap", "-p"],
                        serial=device.serial,
                        timeout=18,
                        binary=True,
                    )
        except Exception as exc:  # noqa: BLE001
            self._append_log(f"自动作答点击失败：{exc}", "error")
            if self._watch_worker is not None:
                self._watch_worker.resume()
            return
        self._watch_auto_tapped = True
        self._verify_letters = list(letters)
        self._verify_points = used
        self._review_retried = False
        self._review_retry_count = 0
        self._verify_count = count
        points = [used.get(letter, points[i]) for i, letter in enumerate(letters)]
        tapped_joined = "、".join(tap_letters)
        tapped_points = [used.get(letter) for letter in tap_letters]
        if not tap_letters and selected_before == expected:
            self._finish_review(list(letters), "点击前已全部选中")
            return
        if tap_letters:
            self.watch_status.setText(f"已点击 {tapped_joined} · 二次审查中…")
            self._append_log(
                f"自动作答：点击 {tapped_joined} @ {tapped_points}"
                f"（{source}），等待二次审查。",
                "ok",
            )
            QTimer.singleShot(1350, self._review_selection)
        else:
            self.watch_status.setText("答案已全部选中 · 直接二次审查")
            self._append_log(
                "自动作答：点击前 ABCD 已满足，跳过点击，直接审查。",
                "ok",
            )
            QTimer.singleShot(300, self._review_selection)

    def _review_selection(self) -> None:
        if not self._verify_letters:
            return
        device = self.device_provider()
        if not device or not device.online:
            self._finish_review([], "设备未连接，无法二次审查")
            return
        try:
            png = run_adb(
                ["exec-out", "screencap", "-p"],
                serial=device.serial,
                timeout=18,
                binary=True,
            )
        except Exception as exc:  # noqa: BLE001
            self._finish_review([], f"二次审查截屏失败：{exc}")
            return
        self._review_png = png
        if self.debug_snapshots and self.debug_snapshot_dir is not None:
            try:
                folder = self.debug_snapshot_dir / "ShuiMoNT——debug"
                folder.mkdir(parents=True, exist_ok=True)
                stamp = time.strftime("%Y%m%d-%H%M%S")
                before_path = folder / f"review-{stamp}-before.png"
                after_path = folder / f"review-{stamp}-after.png"
                before_path.write_bytes(self._pre_click_png)
                after_path.write_bytes(png)
                self._append_log(
                    f"调试截图已保存：{before_path.name} / {after_path.name}",
                    "muted",
                )
            except OSError as exc:
                self._append_log(f"调试截图保存失败：{exc}", "warn")
        image = QImage.fromData(png)
        rows = _find_option_rows(image, self._verify_count)
        self._review_abs = None
        self._review_diff = None
        self._review_row = None
        if len(rows) == self._verify_count:
            self._review_abs = _detect_selected_letters(image, rows)
            before = QImage.fromData(self._pre_click_png)
            before_rows = self._pre_click_rows
            shifted = (
                len(before_rows) == len(rows)
                and max(abs(a - b) for a, b in zip(before_rows, rows)) > 16
            )
            if shifted:
                self._append_log(
                    "二次审查：选项布局在点击后发生移动，跳过前后位置比较，改用实心圆与 AI。",
                    "warn",
                )
            else:
                self._review_diff = _detect_selected_by_diff(before, image, rows)
                self._review_row = _detect_selected_by_rows(before, image, rows)

        expected = set(self._verify_letters)
        ui_selected, _ui_type = self._ui_quiz_state()
        self._review_ui = ui_selected
        if ui_selected:
            self._finish_review(
                list(ui_selected), "UI XML 已选择"
            )
            return
        abs_ok = self._review_abs is not None and set(self._review_abs) == expected
        diff_ok = (
            self._review_diff is not None
            and set(self._review_diff) == expected
        )
        row_ok = (
            self._review_row is not None
            and set(self._review_row) == expected
        )
        pixel_sets = [
            set(value)
            for value in (
                self._review_abs,
                self._review_diff,
                self._review_row,
            )
            if value is not None
        ]
        pixel_subset = all(value <= expected for value in pixel_sets)
        if (
            (abs_ok and diff_ok)
            or (abs_ok and pixel_subset)
            or (row_ok and pixel_subset)
        ) and expected:
            self._finish_review(
                self._review_abs or self._review_row or [],
                "实心圆确认" if abs_ok else "行变化确认",
            )
            return

        if self.multi_review_check.isChecked():
            configs = self._review_model_configs()
            if configs:
                self._start_multi_verify(png, configs)
                return
            self._append_log(
                "二次审查：已勾选多模型，但没有可用的视觉模型，回退单模型。",
                "warn",
            )

        vision = self._watch_vision_provider()
        if vision is None:
            self._finish_review(
                self._review_abs or self._review_diff or [],
                "没有视觉模型，像素审查不一致",
            )
            return
        self.watch_status.setText("已点击答案 · AI 交叉复核中…")
        worker = VerifyWorker(png, vision.ai_config(), self)
        self._verify_worker = worker
        worker.done.connect(self._verify_done)
        worker.failed.connect(self._verify_failed)
        worker.finished.connect(lambda: self._verify_finished(worker))
        worker.start()

    @staticmethod
    def _parse_verify_selection(text: str) -> list[str] | None:
        match = re.search(r"已选\s*[:：]\s*([A-Ha-h,，、/\s]*)", text or "")
        if match is not None:
            return list(
                dict.fromkeys(re.findall(r"[A-H]", match.group(1).upper()))
            )
        if re.search(r"未选|没有选|无选项", text or ""):
            return []
        return None

    def _start_multi_verify(
        self,
        png: bytes,
        configs: list[tuple[str, AIConfig]],
    ) -> None:
        self._multi_verify_workers = []
        self._multi_verify_results = {}
        self.watch_status.setText(
            f"已点击答案 · {len(configs)} 个模型交叉复核中…"
        )
        for index, (_label, config) in enumerate(configs):
            worker = VerifyWorker(png, config, self)
            self._multi_verify_workers.append(worker)
            self._multi_verify_results[index] = None
            worker.done.connect(
                lambda text, i=index: self._multi_verify_done(i, text)
            )
            worker.failed.connect(
                lambda message, i=index: self._multi_verify_failed(i, message)
            )
            worker.finished.connect(
                lambda w=worker: self._multi_verify_finished(w)
            )
            worker.start()

    def _multi_verify_done(self, index: int, text: str) -> None:
        selected = self._parse_verify_selection(text)
        self._multi_verify_results[index] = selected

    def _multi_verify_failed(self, index: int, message: str) -> None:
        self._multi_verify_results[index] = None
        self._append_log(f"多模型复核：一个模型失败：{message}", "warn")

    def _multi_verify_finished(self, worker: VerifyWorker) -> None:
        if worker in self._multi_verify_workers:
            self._multi_verify_workers.remove(worker)
        self.watch_status.setText(
            f"多模型复核中 · 剩余 {len(self._multi_verify_workers)} 个"
            if self._multi_verify_workers
            else "多模型复核完成，正在汇总…"
        )
        if self._multi_verify_workers:
            return
        expected = set(self._verify_letters)
        results = [
            set(value)
            for value in self._multi_verify_results.values()
            if value is not None
        ]
        if not results:
            self._finish_review([], "多模型复核全部失败", force_fail=True)
            return
        exact = sum(1 for value in results if value == expected)
        votes = len(results)
        pixel_ok = (
            self._review_abs is not None
            and set(self._review_abs) == expected
        ) or (
            self._review_diff is not None
            and set(self._review_diff) == expected
        )
        pixel_sets = [
            set(value)
            for value in (self._review_abs, self._review_diff)
            if value is not None
        ]
        pixel_subset = all(value <= expected for value in pixel_sets)
        passed = exact >= max(2, (votes + 1) // 2) or (
            exact >= 1 and (pixel_ok or pixel_subset)
        )
        selected = (
            self._verify_letters
            if passed
            else list(results[0])
        )
        self._finish_review(
            selected,
            f"多模型 {exact}/{votes} 一致"
            + (" + 像素" if pixel_ok and exact < votes else ""),
            force_fail=not passed,
        )

    def _verify_done(self, text: str) -> None:
        selected = self._parse_verify_selection(text)
        if selected is None:
            self._finish_review([], "AI 二次审查没有返回选中项", force_fail=True)
            return

        expected = set(self._verify_letters)
        ai_ok = bool(expected) and set(selected) == expected
        abs_ok = (
            self._review_abs is not None
            and set(self._review_abs) == expected
        )
        diff_ok = (
            self._review_diff is not None
            and set(self._review_diff) == expected
        )
        pixel_sets = [
            set(value)
            for value in (self._review_abs, self._review_diff)
            if value is not None
        ]
        pixel_subset = all(value <= expected for value in pixel_sets)
        if ai_ok and (abs_ok or diff_ok):
            self._finish_review(selected, "AI + 像素交叉确认")
        elif ai_ok and (not pixel_sets or pixel_subset):
            self._finish_review(selected, "AI 补足像素漏检")
        else:
            pixel_values = [
                set(value) for value in pixel_sets
            ]
            agree = bool(pixel_values) and all(
                value == set(selected) for value in pixel_values
            )
            self._finish_review(
                selected,
                "AI 与像素一致但非期望" if agree else "AI 与像素审查不一致",
                force_fail=True,
            )

    def _verify_failed(self, message: str) -> None:
        self._finish_review([], f"AI 二次审查失败：{message}", force_fail=True)

    def _verify_finished(self, worker: VerifyWorker) -> None:
        if self._verify_worker is worker:
            self._verify_worker = None

    def _finish_review(
        self,
        selected: list[str],
        source: str,
        force_fail: bool = False,
    ) -> None:
        expected = set(self._verify_letters)
        actual = set(selected)
        if not force_fail and expected and actual == expected:
            joined = "、".join(self._verify_letters)
            self.watch_status.setText(f"二次审查通过：{joined} · 准备下一题")
            self._append_log(
                f"二次审查通过：期望 {joined}，检测到 {joined}（{source}）。",
                "ok",
            )
            if self.auto_page_check.isChecked():
                QTimer.singleShot(
                    self._auto_next_delay_ms(), self._auto_next_question
                )
            elif self._watch_worker is not None:
                self._watch_worker.resume()
            return

        # One corrective pass for a strict subset: if A/B/D registered but C
        # did not, tap C once more and re-run the whole review.
        conflict = force_fail and (
            "冲突" in source or "不一致" in source
        )
        missing = sorted(expected - actual)
        extras = sorted(actual - expected)
        strategy = strategy_for(self._current_qtype)
        max_corrections = strategy.max_corrections if strategy else 1
        if (
            self._review_retry_count < max_corrections
            and actual
            and (missing or extras)
            and not conflict
        ):
            self._review_retried = True
            self._review_retry_count += 1
            changes = []
            if extras:
                changes.append("取消 " + "、".join(extras))
            if missing:
                changes.append("补点 " + "、".join(missing))
            self.watch_status.setText(
                "二次审查不一致 · " + " / ".join(changes) + " 后重审…"
            )
            self._append_log(
                "二次审查：实际 " + "、".join(sorted(actual))
                + "，" + "，".join(changes) + "，修正一次。",
                "warn",
            )
            self._retry_correction(missing, extras)
            return

        expected_text = "、".join(sorted(expected)) or "-"
        actual_text = "、".join(sorted(actual)) or "无"
        if force_fail and expected and actual == expected:
            status = (
                "二次审查未通过：像素与 AI 结论冲突 · 不翻页"
            )
            detail = (
                f"像素/AI 结论冲突（{source}），期望 {expected_text}，"
                "未达到双重确认，已阻止翻页。"
            )
        else:
            status = (
                f"二次审查未通过：期望 {expected_text}，"
                f"实际 {actual_text} · 不翻页"
            )
            detail = (
                f"二次审查未通过：期望 {expected_text}，实际 {actual_text}"
                f"（{source}），已阻止翻页。"
            )
        self.watch_status.setText(status)
        self._append_log(detail, "error")
        if self._watch_worker is not None:
            self._watch_worker.resume()

    def _retry_correction(self, missing: list[str], extras: list[str]) -> None:
        self._ui_cache_key = ""
        self._ui_cache_dump = None
        device = self.device_provider()
        if device is None or not device.online:
            self._finish_review([], "设备未连接，无法修正重审", force_fail=True)
            return
        image = QImage.fromData(self._review_png or self._watch_last_png)
        rows = _find_option_rows(image, self._verify_count)
        xml_points = self._ui_option_points()
        xml_bounds = self._ui_option_bounds()
        taps = list(extras) + list(missing)
        try:
            for index, letter in enumerate(taps):
                point = self._safe_tap_point(
                    letter,
                    xml_points,
                    image,
                    rows,
                    self._verify_count,
                    "二次审查修正",
                )
                if point is None:
                    point = self._verify_points.get(letter)
                if point is None:
                    continue
                x, y = self._random_tap_point(
                    letter, point, xml_bounds.get(letter)
                )
                run_adb(
                    ["shell", "input", "tap", str(x), str(y)],
                    serial=device.serial,
                    timeout=15,
                )
                if index + 1 < len(taps):
                    time.sleep(self._sim_option_gap_seconds())
        except Exception as exc:  # noqa: BLE001
            self._finish_review([], f"修正点击失败：{exc}", force_fail=True)
            return
        self._append_log(
            "二次审查：已修正 "
            + " / ".join(
                part
                for part in (
                    ("取消 " + "、".join(extras)) if extras else "",
                    ("补点 " + "、".join(missing)) if missing else "",
                )
                if part
            )
            + "，等待重审。",
            "muted",
        )
        QTimer.singleShot(1600, self._review_selection)

    def _auto_next_question(self) -> None:
        if self._watch_worker is None:
            return
        device = self.device_provider()
        if not device or not device.online:
            if self._watch_worker is not None:
                self._watch_worker.resume()
            return
        width, height = 1080, 2392
        try:
            size_text = run_adb(
                ["shell", "wm", "size"],
                serial=device.serial,
                timeout=10,
            )
            match = re.search(r"(\d+)\s*x\s*(\d+)", size_text)
            if match:
                width, height = int(match.group(1)), int(match.group(2))

            if self.next_button_check.isChecked():
                point = self._next_button_from_xml(device)
                if point is None:
                    image = QImage.fromData(self._review_png or self._watch_last_png)
                    point = _find_next_button(image)
                if point is None:
                    x = int(width * 0.90)
                    y = int(height * 0.935)
                else:
                    x, y = point
                run_adb(
                    ["shell", "input", "tap", str(x), str(y)],
                    serial=device.serial,
                    timeout=15,
                )
                self._append_log(f"自动翻页：点「下一题」({x},{y})。", "ok")
                self.watch_status.setText("已点「下一题」· 等待新题截图")
                return

            end_x = int(width * 0.86)
            start_x = int(width * 0.14)
            y = int(height * 0.78)
            run_adb(
                [
                    "shell",
                    "input",
                    "swipe",
                    str(end_x),
                    str(y),
                    str(start_x),
                    str(y),
                    "320",
                ],
                serial=device.serial,
                timeout=15,
            )
            self._append_log(f"自动翻页：左滑 ({end_x},{y}) → ({start_x},{y})。", "ok")
            self.watch_status.setText("已左滑到下一题 · 等待新题截图")
        except Exception as exc:  # noqa: BLE001
            self._append_log(f"自动翻页失败：{exc}", "error")
        finally:
            # Page transitions sometimes keep the same small hash change below
            # the threshold; resume and force one fresh capture after the flip.
            if self._watch_worker is not None:
                self._watch_worker.resume()
                QTimer.singleShot(1600, self._force_watch_refresh)

    def _next_button_from_xml(self, device) -> tuple[int, int] | None:
        """Best-effort exact lookup for a node labelled 下一题."""
        try:
            run_adb(
                ["shell", "rm", "-f", "/sdcard/window_dump.xml"],
                serial=device.serial,
                timeout=5,
            )
            run_adb(
                ["shell", "uiautomator", "dump", "/sdcard/window_dump.xml"],
                serial=device.serial,
                timeout=7,
            )
            xml = run_adb(
                ["exec-out", "cat", "/sdcard/window_dump.xml"],
                serial=device.serial,
                timeout=7,
            )
        except Exception:  # noqa: BLE001
            return None
        for node in re.findall(r"<node\b[^>]*>", xml):
            if 'text="下一题"' not in node and 'content-desc="下一题"' not in node:
                continue
            bounds = re.search(
                r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"',
                node,
            )
            if bounds is None:
                continue
            x1, y1, x2, y2 = (int(bounds.group(i)) for i in range(1, 5))
            return ((x1 + x2) // 2, (y1 + y2) // 2)
        return None

    def _force_watch_refresh(self) -> None:
        worker = self._watch_worker
        if worker is not None:
            worker.force_next()

    def _watch_ai_failed(self, message: str) -> None:
        self.watch_result.setHtml(
            f'<p style="color:#C45353;font-size:12px;">AI 识题失败：{html.escape(message)}</p>'
        )
        self._append_log(f"实时识题失败：{message}", "error")

    def _watch_ai_finished(self, worker: WatchAnalyzeWorker) -> None:
        if self._watch_ai_worker is worker:
            self._watch_ai_worker = None
        self._watch_maybe_start_pending()

    def _watch_failed(self, message: str) -> None:
        self.watch_status.setText(f"截屏失败：{message}")
        self._append_log(f"实时识题截屏失败：{message}", "warn")

    def hideEvent(self, event) -> None:
        # Keep the watcher alive when the page is hidden or the window goes
        # to the background. It is stopped explicitly by shutdown()/the stop
        # button, not by a transient hide event.
        super().hideEvent(event)

    # ------------------------------------------------------------------ actions
    def read_current(self) -> None:
        if self._dump_worker is not None and self._dump_worker.isRunning():
            return
        device = self.device_provider()
        if not device or not device.online:
            self._append_log("没有已授权的 USB 设备。", "error")
            self.parse_status.setText("没有设备")
            return
        self.read_btn.setEnabled(False)
        self._dump = None
        self._target = None
        self.tap_btn.setEnabled(False)
        self.answer_btn.setEnabled(False)
        self.parse_status.setText("正在读取 UI XML…")
        self.warning.setText("")
        self._append_log(f"uiautomator dump · {device.serial}", "muted")
        worker = DumpWorker(device.serial, self)
        self._dump_worker = worker
        worker.done.connect(self._dump_done)
        worker.failed.connect(self._dump_failed)
        worker.finished.connect(lambda w=worker: self._clear_worker("dump", w))
        worker.start()

    def _dump_done(self, dump: QuizDump) -> None:
        self._dump = dump
        self._target = None
        self._last_answer = ""
        self.tap_btn.setEnabled(False)
        self.answer_badge.setStyleSheet("")
        self.answer_badge.setText("等待判断")
        self.answer_detail.setText("")

        self.question_label.setText(dump.question or "未识别到题干。")
        self.option_count.setText(f"{len(dump.options)} 个选项")
        self.parse_status.setText(
            f"已解析 · {len(dump.nodes)} 个节点" if dump.options else "已读取 · 未识别到选项"
        )
        if dump.options:
            rows = []
            for option in dump.options:
                x, y = option.center
                rows.append(
                    f'<p style="margin:0 0 9px 0;color:#31566D;font-size:12px;">'
                    f'<b style="color:#2F80ED;">{option.label}.</b> '
                    f'{html.escape(option.text) if option.text else "（选项文字未暴露）"}<br>'
                    f'<span style="color:#8AA6B8;font-size:10px;">'
                    f'点击中心 ({x}, {y}) · bounds {option.bounds}'
                    f'{" · clickable" if option.clickable else ""}</span></p>'
                )
            self.options_view.setHtml("".join(rows))
        else:
            self.options_view.setHtml(
                '<p style="color:#A56A16;font-size:12px;">没有找到 A/B/C/D 形式的选项。'
                "请停在题目页，等画面静止后重试；原始文本节点见下方。</p>"
            )
        raw_lines = node_debug_lines(dump)
        self.raw_label.setText("UI 文本节点（用于核对坐标）")
        self.raw_view.setHtml(
            "".join(
                f'<p style="color:#587486;font-size:10px;margin:0 0 2px 0;">{html.escape(line)}</p>'
                for line in raw_lines
            )
            or '<p style="color:#8AA6B8;font-size:11px;">没有文本节点。</p>'
        )
        if dump.warnings:
            self.warning.setText("；".join(dump.warnings))
            self.warning.setStyleSheet("color:#A56A16; font-size:11px;")
        else:
            self.warning.setText("解析完成。请核对题干、选项文字和中心坐标；还没有点击手机。")
            self.warning.setStyleSheet("color:#1B8F78; font-size:11px;")

        # Visible in the page, the log, and stdout for a terminal dry-run.
        print("=== UIAUTOMATOR QUIZ DUMP ===", flush=True)
        print("QUESTION:", dump.question, flush=True)
        for option in dump.options:
            print(
                f"OPTION {option.label}: {option.text} | center={option.center} | "
                f"bounds={option.bounds} | clickable={option.clickable}",
                flush=True,
            )
        print("WARNINGS:", dump.warnings, flush=True)
        self._append_log(
            f"解析完成：题干 {len(dump.question)} 字，{len(dump.options)} 个选项；未点击。",
            "ok" if dump.has_quiz else "warn",
        )
        if any(not option.text for option in dump.options):
            self._start_parse_ocr()
        self._update_provider()
        self.read_btn.setEnabled(True)

    def _start_parse_ocr(self) -> None:
        if self._parse_ocr_worker is not None and self._parse_ocr_worker.isRunning():
            return
        # The real-time OCR transcript is often already on screen. Reuse it
        # first so manual parsing does not wait for another vision call.
        if (
            self._dump is not None
            and self._watch_pipeline_ocr
            and self._watch_ocr_text.strip()
        ):
            self._parse_ocr_done(self._watch_ocr_text)
            if all(option.text for option in self._dump.options):
                return
        provider = self._watch_vision_provider()
        if provider is None:
            return
        device = self.device_provider()
        png = self._watch_last_png
        if device is not None and device.online:
            try:
                png = run_adb(
                    ["exec-out", "screencap", "-p"],
                    serial=device.serial,
                    timeout=18,
                    binary=True,
                )
            except Exception:  # noqa: BLE001
                png = self._watch_last_png
        if not png:
            return
        self.parse_status.setText("已解析 · 正在 OCR 补齐选项文字…")
        worker = WatchAnalyzeWorker(
            png, provider.ai_config(), OCR_PROMPT, self
        )
        self._parse_ocr_worker = worker
        worker.done.connect(self._parse_ocr_done)
        worker.failed.connect(self._parse_ocr_failed)
        worker.finished.connect(
            lambda w=worker: self._clear_worker("parse_ocr", w)
        )
        QTimer.singleShot(
            30000, lambda w=worker: self._parse_ocr_timeout(w)
        )
        worker.start()

    def _parse_ocr_done(self, text: str) -> None:
        dump = self._dump
        if dump is None:
            return
        by_label: dict[str, str] = {}
        question = ""
        for line in (text or "").splitlines():
            qmatch = re.match(r"\s*题干\s*[:：]\s*(.+)", line)
            if qmatch:
                question = qmatch.group(1).strip()
                continue
            match = re.match(r"\s*([A-H])\s*[.、:：]\s*(.+)", line)
            if match:
                body = match.group(2).strip()
                coordinate = re.fullmatch(
                    r"\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*\d+", body
                )
                if (
                    body
                    and not coordinate
                    and not body.startswith(("正确", "错误"))
                    and re.search(r"[\u4e00-\u9fffA-Za-z]", body)
                ):
                    by_label[match.group(1).upper()] = body
        changed = False
        for option in dump.options:
            if not option.text and option.label in by_label:
                option.text = by_label[option.label]
                changed = True
        if not dump.question and question:
            dump.question = question
            changed = True
        if not changed:
            self.parse_status.setText(
                f"已解析 · {len(dump.nodes)} 个节点（选项文字未暴露）"
            )
            return
        self.question_label.setText(dump.question or "未识别到题干。")
        rows = []
        for option in dump.options:
            x, y = option.center
            rows.append(
                f'<p style="margin:0 0 9px 0;color:#31566D;font-size:12px;">'
                f'<b style="color:#2F80ED;">{option.label}.</b> '
                f'{html.escape(option.text) if option.text else "（选项文字未暴露）"}'
                f'<br><span style="color:#8AA6B8;font-size:10px;">'
                f'点击中心 ({x}, {y}) · bounds {option.bounds}</span></p>'
            )
        self.options_view.setHtml("".join(rows))
        self.parse_status.setText(
            f"已解析 · {len(dump.nodes)} 个节点 · OCR 已补齐选项文字"
        )
        self.warning.setText("XML 坐标 + OCR 选项文字已补齐；没有点击手机。")
        self.warning.setStyleSheet("color:#1B8F78; font-size:11px;")

    def _parse_ocr_failed(self, message: str) -> None:
        self.parse_status.setText("已解析 · OCR 补齐失败（仅字母坐标）")
        self._append_log(f"手动解析 OCR 补齐失败：{message}", "warn")

    def _parse_ocr_timeout(self, worker) -> None:
        if self._parse_ocr_worker is not worker:
            return
        if worker.isRunning():
            worker.terminate()
            worker.wait(500)
            self._parse_ocr_worker = None
            self.parse_status.setText(
                "已解析 · OCR 超时（保留字母和坐标）"
            )
            self._append_log(
                "手动解析 OCR 补齐超时，保留 A–D 标签和坐标。", "warn"
            )

    def _dump_failed(self, message: str) -> None:
        self.parse_status.setText("读取失败")
        self.warning.setText(message)
        self.warning.setStyleSheet("color:#C45353; font-size:11px;")
        self._append_log(f"读取失败：{message}", "error")
        self.read_btn.setEnabled(True)

    def _mirror_realtime_parse(self, text: str, source: str = "实时识别") -> None:
        """Display-only copy of the latest real-time parse.

        This deliberately does not touch the watcher, the answer pipeline or
        the click logic; it only fills the visible "当前界面解析" card.
        """
        if not (text or "").strip():
            return
        question_lines: list[str] = []
        explicit_question = ""
        options_by_label: dict[str, str] = {}
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            bare = re.sub(r"^\s*\d+\s*[.、)]\s*", "", line)
            qmatch = re.match(
                r"^(?:题干(?:文字)?)\s*[:：]\s*(.+)", bare
            )
            if qmatch:
                explicit_question = qmatch.group(1).strip()
                continue
            if re.match(
                r"^(?:题型|选项数量|选项|答案|解析|置信度)\s*[:：]",
                bare,
            ):
                continue
            option = re.match(r"^\s*([A-H])\s*[.、:：]\s*(.+)", line)
            if option:
                body = option.group(2).strip()
                coordinate = re.fullmatch(
                    r"\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*\d+", body
                )
                if not body or coordinate:
                    continue
                label = option.group(1).upper()
                previous = options_by_label.get(label)
                if previous is None or len(body) > len(previous):
                    options_by_label[label] = body
                continue
            if re.match(r"^\d+\s*[.、)]", line):
                continue
            question_lines.append(line)
        question = explicit_question or "\n".join(question_lines).strip()
        options = list(options_by_label.items())
        answer = self._answer_letters(text)
        self.parse_status.setText(
            f"{source} · {len(options)} 个选项"
            if options
            else f"{source} · 未解析到选项"
        )
        self.option_count.setText(
            f"{len(options)} 个选项" if options else ""
        )
        self.question_label.setText(question or "实时识别没有返回题干。")
        if options:
            rows = []
            answer_set = set(answer)
            for letter, content in options:
                mark = (
                    '<span style="color:#1B8F78;font-size:10px;"> · 答案</span>'
                    if letter in answer_set
                    else ""
                )
                rows.append(
                    '<p style="margin:0 0 7px 0;color:#31566D;font-size:12px;">'
                    f'<b style="color:#2F80ED;">{letter}.</b> '
                    f"{html.escape(content)}{mark}</p>"
                )
            self.options_view.setHtml("".join(rows))
        else:
            self.options_view.setHtml(
                '<p style="color:#A56A16;font-size:12px;">'
                "实时识别没有返回 A/B/C/D 选项；请看下方原文。</p>"
            )
        self.raw_label.setText("实时识别原文（只读）")
        self.raw_view.setHtml(
            "".join(
                f'<p style="color:#587486;font-size:10px;margin:0 0 2px 0;">'
                f"{html.escape(line)}</p>"
                for line in text.splitlines()
            )
        )
        self.warning.setText(
            "来自实时识题，仅供核对；不会改变实时识题的识别与点击。"
        )
        self.warning.setStyleSheet("color:#1B8F78; font-size:11px;")

    def ask_ai(self) -> None:
        if not self._dump or not self._dump.has_quiz:
            self._append_log("先读取并解析题目，再让 AI 判断。", "warn")
            return
        if self._answer_worker is not None and self._answer_worker.isRunning():
            return
        provider = self.ai_page.providers.get(self.ai_page.selected_key)
        if provider is None or not provider.ready:
            self._append_log("当前模型未配置 API。", "error")
            self._open_settings()
            return
        self.answer_btn.setEnabled(False)
        self.answer_badge.setText("AI 判断中…")
        self.answer_detail.setText("只发送题干与选项文字，不发送截图。")
        self._append_log(f"AI 判断 · {provider.name} / {provider.model}", "muted")
        worker = AnswerWorker(answer_prompt(self._dump), provider.ai_config(), self)
        self._answer_worker = worker
        worker.done.connect(self._answer_done)
        worker.failed.connect(self._answer_failed)
        worker.finished.connect(lambda w=worker: self._clear_worker("answer", w))
        worker.start()

    def _answer_done(self, response: str) -> None:
        self._last_answer = response.strip()
        option = parse_answer(response, self._dump.options if self._dump else [])
        if option is None:
            self.answer_badge.setText("无法确定答案")
            self.answer_detail.setText(f"模型返回：{response[:300]}")
            self._append_log(f"模型没有返回可识别的选项：{response[:120]}", "error")
            self.answer_btn.setEnabled(True)
            return
        self._target = option
        x, y = option.center
        self.answer_badge.setText(f"模型选择  {option.label}")
        self.answer_badge.setStyleSheet(
            "background: rgba(27,143,120,0.12); color:#176F59; border:1px solid rgba(27,143,120,0.32);"
            "border-radius:12px; font-size:20px; font-weight:700;"
        )
        self.answer_detail.setText(
            f"{option.label}. {option.text}\n目标中心：({x}, {y})\n\n"
            "还没有点击。核对后再按「确认点击」。"
        )
        self.tap_btn.setEnabled(True)
        self.answer_btn.setEnabled(True)
        self._append_log(f"模型选择 {option.label} · {option.text} · 目标 ({x}, {y})；未点击。", "ok")

    def _answer_failed(self, message: str) -> None:
        self.answer_badge.setStyleSheet("")
        self.answer_badge.setText("判断失败")
        self.answer_detail.setText(message)
        self._append_log(f"AI 判断失败：{message}", "error")
        self.answer_btn.setEnabled(True)

    def confirm_tap(self) -> None:
        if not self._target:
            self._append_log("还没有可点击的选项。", "warn")
            return
        device = self.device_provider()
        if not device or not device.online:
            self._append_log("没有已授权的 USB 设备。", "error")
            return
        option = self._target
        x, y = option.center
        try:
            tap_option(device.serial, option)
        except Exception as exc:  # noqa: BLE001
            self._append_log(f"点击失败：{exc}", "error")
            return
        self.tap_btn.setEnabled(False)
        self._append_log(f"已执行 tap：{option.label} @ ({x}, {y})", "ok")
        self.answer_detail.setText(
            f"已点击 {option.label} @ ({x}, {y})。\n如果选项没有变化，重新读取界面再判断。"
        )

    def _clear_worker(self, kind: str, worker) -> None:
        if kind == "dump" and self._dump_worker is worker:
            self._dump_worker = None
        if kind == "answer" and self._answer_worker is worker:
            self._answer_worker = None
        if kind == "parse_ocr" and self._parse_ocr_worker is worker:
            self._parse_ocr_worker = None

    def shutdown(self) -> None:
        self.stop_watch()
        for worker in (
            self._dump_worker,
            self._parse_ocr_worker,
            self._answer_worker,
        ):
            if worker and worker.isRunning():
                worker.terminate()
                worker.wait(1000)
