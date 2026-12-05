"""UIAutomator XML -> question/option geometry. No screenshots are involved."""

from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from .backend import AdbError, run_adb

BOUNDS_RE = re.compile(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]")
OPTION_RE = re.compile(r"^\s*([A-Ha-h])\s*(?:[\.\．\、\:\：\)\]]|\s)\s*(.+)$")
LABEL_RE = re.compile(r"^\s*([A-Ha-h])\s*[\.\．\、\:\：\)\]]?\s*$")
NUMBERED_OPTION_RE = LABEL_RE
CHROME = (
    "返回",
    "菜单",
    "更多",
    "分享",
    "搜索",
    "取消",
    "确定",
    "提交",
    "下一题",
    "上一题",
    "答题卡",
    "收藏",
    "设置",
    "关闭",
    "首页",
    "我的",
)


class UiError(RuntimeError):
    pass


@dataclass
class UiNode:
    text: str
    desc: str
    cls: str
    bounds: tuple[int, int, int, int]
    clickable: bool
    enabled: bool
    depth: int
    resource_id: str = ""

    @property
    def center(self) -> tuple[int, int]:
        x1, y1, x2, y2 = self.bounds
        return ((x1 + x2) // 2, (y1 + y2) // 2)

    @property
    def area(self) -> int:
        x1, y1, x2, y2 = self.bounds
        return max(0, x2 - x1) * max(0, y2 - y1)

    @property
    def label(self) -> str:
        return self.text or self.desc


@dataclass
class QuizOption:
    label: str
    text: str
    center: tuple[int, int]
    bounds: tuple[int, int, int, int]
    clickable: bool = False
    source: str = ""


@dataclass
class QuizDump:
    question: str
    options: list[QuizOption]
    nodes: list[UiNode]
    xml: str
    serial: str
    warnings: list[str] = field(default_factory=list)

    @property
    def has_quiz(self) -> bool:
        return bool(self.question and len(self.options) >= 2)


def _bounds(raw: str) -> tuple[int, int, int, int] | None:
    match = BOUNDS_RE.search(raw or "")
    if not match:
        return None
    x1, y1, x2, y2 = (int(value) for value in match.groups())
    if x2 <= x1 or y2 <= y1:
        return None
    return x1, y1, x2, y2


def _text(raw: str) -> str:
    return " ".join((raw or "").replace("\u00a0", " ").split()).strip()


def _parse_nodes(xml_text: str) -> tuple[list[UiNode], dict[int, int], int, int]:
    root = ET.fromstring(xml_text)
    parents: dict[int, int] = {}
    nodes: list[UiNode] = []
    counter = 0
    screen_w, screen_h = 1080, 2400

    def walk(element, parent_index: int | None, depth: int) -> None:
        nonlocal counter, screen_w, screen_h
        bounds = _bounds(element.attrib.get("bounds", ""))
        if parent_index is None:
            if bounds:
                screen_w = max(screen_w, bounds[2])
                screen_h = max(screen_h, bounds[3])
        if bounds:
            index = counter
            counter += 1
            if parent_index is not None:
                parents[index] = parent_index
            node = UiNode(
                text=_text(element.attrib.get("text", "")),
                desc=_text(element.attrib.get("content-desc", "")),
                cls=element.attrib.get("class", ""),
                bounds=bounds,
                clickable=element.attrib.get("clickable", "false").lower() == "true",
                enabled=element.attrib.get("enabled", "true").lower() == "true",
                depth=depth,
                resource_id=element.attrib.get("resource-id", ""),
            )
            nodes.append(node)
            next_parent = index
        else:
            next_parent = parent_index
        for child in list(element):
            walk(child, next_parent, depth + 1)

    walk(root, None, 0)
    return nodes, parents, screen_w, screen_h


def _clickable_ancestor(
    node: UiNode,
    nodes: list[UiNode],
    parents: dict[int, int],
) -> UiNode | None:
    # nodes is index-aligned with the XML bounds-bearing nodes.
    try:
        index = nodes.index(node)
    except ValueError:
        return None
    current = parents.get(index)
    while current is not None:
        parent = nodes[current]
        if parent.clickable and parent.bounds != node.bounds:
            return parent
        current = parents.get(current)
    return None


def _chrome(text: str) -> bool:
    if not text:
        return True
    if text in CHROME:
        return True
    if re.fullmatch(r"\d{1,2}:\d{2}", text):
        return True
    if re.fullmatch(r"[\d%mAhVv\s]+", text):
        return True
    return False


def _option_candidates(
    nodes: list[UiNode],
    parents: dict[int, int],
    screen_area: int,
) -> list[QuizOption]:
    raw: list[QuizOption] = []
    for node in nodes:
        text = node.label
        match = OPTION_RE.match(text)
        if not match:
            continue
        label = match.group(1).upper()
        body = _text(match.group(2))
        if not body or _chrome(body):
            continue
        ancestor = _clickable_ancestor(node, nodes, parents)
        if ancestor and ancestor.area < screen_area * 0.55:
            center = ancestor.center
            bounds = ancestor.bounds
            clickable = True
        else:
            center = node.center
            bounds = node.bounds
            clickable = node.clickable
        raw.append(
            QuizOption(
                label=label,
                text=body,
                center=center,
                bounds=bounds,
                clickable=clickable,
                source=text,
            )
        )

    # Some quiz apps render the circle "A" and the answer text as two
    # separate TextViews. Pair them by the same row (vertical distance) and
    # use the clickable row container as the tap target.
    for label_node in nodes:
        label_match = LABEL_RE.match(label_node.label)
        if not label_match:
            continue
        label = label_match.group(1).upper()
        candidates: list[tuple[float, int, UiNode]] = []
        for index, body_node in enumerate(nodes):
            body_text = body_node.label
            if body_node is label_node or not body_text:
                continue
            if _chrome(body_text) or LABEL_RE.match(body_text) or OPTION_RE.match(body_text):
                continue
            dy = abs(body_node.center[1] - label_node.center[1])
            dx = body_node.center[0] - label_node.center[0]
            if dy > 70 or dx < -10:
                continue
            if body_node.area > screen_area * 0.55:
                continue
            score = dy * 2.0 + max(0, dx) * 0.25
            candidates.append((score, index, body_node))
        if not candidates:
            continue
        candidates.sort(key=lambda item: item[0])
        body_node = candidates[0][2]
        ancestor = _clickable_ancestor(label_node, nodes, parents)
        if ancestor is None or ancestor.area >= screen_area * 0.55:
            ancestor = _clickable_ancestor(body_node, nodes, parents)
        if ancestor is not None and ancestor.area < screen_area * 0.55:
            center = ancestor.center
            bounds = ancestor.bounds
            clickable = True
        else:
            x1 = min(label_node.bounds[0], body_node.bounds[0])
            y1 = min(label_node.bounds[1], body_node.bounds[1])
            x2 = max(label_node.bounds[2], body_node.bounds[2])
            y2 = max(label_node.bounds[3], body_node.bounds[3])
            bounds = (x1, y1, x2, y2)
            center = ((x1 + x2) // 2, (y1 + y2) // 2)
            clickable = label_node.clickable or body_node.clickable
        raw.append(
            QuizOption(
                label=label,
                text=body_node.label,
                center=center,
                bounds=bounds,
                clickable=clickable,
                source=f"{label_node.label} + {body_node.label}",
            )
        )

    # Some WebViews expose the circle label ("A") but not the option body
    # text. Keep label-only options so the manual XML reader can still show
    # the question and geometry instead of reporting "0 options".
    known_labels = {option.label for option in raw}
    for label_node in nodes:
        label_match = LABEL_RE.match(label_node.label)
        if not label_match:
            continue
        label = label_match.group(1).upper()
        if label in known_labels:
            continue
        ancestor = _clickable_ancestor(label_node, nodes, parents)
        if ancestor is not None and ancestor.area < screen_area * 0.55:
            center = ancestor.center
            bounds = ancestor.bounds
            clickable = True
        else:
            center = label_node.center
            bounds = label_node.bounds
            clickable = label_node.clickable
        raw.append(
            QuizOption(
                label=label,
                text="",
                center=center,
                bounds=bounds,
                clickable=clickable,
                source=label_node.label,
            )
        )
        known_labels.add(label)

    # Keep one entry per label, preferring a clickable container / longer text.
    best: dict[str, QuizOption] = {}
    for option in raw:
        previous = best.get(option.label)
        if previous is None:
            best[option.label] = option
            continue
        if (option.clickable, len(option.text)) > (previous.clickable, len(previous.text)):
            best[option.label] = option
    ordered = sorted(best.values(), key=lambda item: item.center[1])
    if len(ordered) < 2:
        return []
    # A real multiple-choice block is usually a contiguous A/B/C/D block.
    labels = [option.label for option in ordered]
    expected = [chr(ord("A") + i) for i in range(len(labels))]
    if labels[: len(expected)] != expected:
        # Keep only the longest consecutive run starting at A.
        by_label = {option.label: option for option in ordered}
        run: list[QuizOption] = []
        for index in range(8):
            option = by_label.get(chr(ord("A") + index))
            if option is None:
                break
            run.append(option)
        if len(run) >= 2:
            ordered = run
    return ordered


def _question(
    nodes: list[UiNode],
    options: list[QuizOption],
) -> str:
    if not options:
        return ""
    first_y = min(option.center[1] for option in options)
    option_texts = {option.text for option in options}
    candidates: list[UiNode] = []
    for node in nodes:
        text = node.label
        if not text or _chrome(text) or len(text) < 5:
            continue
        if text in option_texts:
            continue
        if OPTION_RE.match(text) or LABEL_RE.match(text):
            continue
        if node.center[1] >= first_y - 4:
            continue
        if node.center[1] < 60:
            continue
        candidates.append(node)
    if not candidates:
        candidates = [
            node
            for node in nodes
            if node.label and not _chrome(node.label) and len(node.label) >= 8
        ]
    if not candidates:
        return ""
    longest = max(candidates, key=lambda node: len(node.label))
    # If several lines sit just above the options, join the relevant ones.
    lines = [
        node
        for node in candidates
        if node.center[1] >= longest.center[1] - 220 and node.center[1] <= first_y
    ]
    lines.sort(key=lambda node: (node.center[1], node.center[0]))
    parts: list[str] = []
    for node in lines:
        text = node.label
        if text not in parts and not OPTION_RE.match(text):
            parts.append(text)
    if len(parts) > 1 and sum(len(part) for part in parts) < len(longest.label) * 2.2:
        return "\n".join(parts)
    return longest.label


def parse_quiz_xml(xml_text: str, serial: str = "") -> QuizDump:
    try:
        nodes, parents, screen_w, screen_h = _parse_nodes(xml_text)
    except ET.ParseError as exc:
        raise UiError(f"UI XML 解析失败：{exc}") from exc
    screen_area = max(1, screen_w * screen_h)
    options = _option_candidates(nodes, parents, screen_area)
    question = _question(nodes, options)
    warnings: list[str] = []
    if not question:
        warnings.append("没有识别到题干文字。")
    if len(options) < 2:
        warnings.append("没有识别到至少两个选项；当前界面可能不是题目页。")
    return QuizDump(
        question=question,
        options=options,
        nodes=nodes,
        xml=xml_text,
        serial=serial,
        warnings=warnings,
    )


def _dump_xml(serial: str) -> str:
    errors: list[str] = []
    for compressed in (True, False, True):
        # Never parse yesterday's dump after today's uiautomator command failed.
        try:
            run_adb(
                ["shell", "rm", "-f", "/sdcard/window_dump.xml"],
                serial=serial,
                timeout=8,
            )
        except AdbError:
            pass
        args = ["shell", "uiautomator", "dump"]
        if compressed:
            args.append("--compressed")
        args.append("/sdcard/window_dump.xml")
        try:
            output = run_adb(args, serial=serial, timeout=25)
        except AdbError as exc:
            errors.append(str(exc))
            time.sleep(0.5)
            continue
        if "ERROR" in output or "could not" in output.lower() or "dumped to" not in output:
            errors.append(output.strip())
            time.sleep(0.7)
            continue
        try:
            data = run_adb(
                ["exec-out", "cat", "/sdcard/window_dump.xml"],
                serial=serial,
                timeout=15,
                binary=True,
            )
        except AdbError as exc:
            errors.append(str(exc))
            time.sleep(0.5)
            continue
        if isinstance(data, bytes):
            text = data.decode("utf-8", "replace")
        else:
            text = str(data)
        if text.lstrip().startswith("<?xml") or "<hierarchy" in text:
            return text
        errors.append(text[:200])
        time.sleep(0.4)
    detail = "；".join(error for error in errors if error)[:500]
    raise UiError(
        "uiautomator dump 没有拿到 XML。请停在题目页并让画面静止后重试。"
        + (f"\n{detail}" if detail else "")
    )


def dump_quiz(serial: str) -> QuizDump:
    if not serial:
        raise UiError("没有已连接的设备。")
    xml_text = _dump_xml(serial)
    return parse_quiz_xml(xml_text, serial=serial)


def answer_prompt(dump: QuizDump) -> str:
    option_lines = "\n".join(f"{option.label}. {option.text}" for option in dump.options)
    return (
        "你是手机答题助手。请根据题目和选项判断唯一正确答案。\n"
        "只输出一行，格式必须是：ANSWER: B\n"
        "不要解释，不要输出其他内容。\n\n"
        f"题目：{dump.question}\n\n选项：\n{option_lines}\n"
    )


def parse_answer(text: str, options: list[QuizOption]) -> QuizOption | None:
    if not options:
        return None
    match = re.search(r"ANSWER\s*[:：]\s*([A-Ha-h])", text or "", re.IGNORECASE)
    if not match:
        match = re.search(r"(?<![A-Za-z])([A-Ha-h])(?![A-Za-z])", text or "")
    if not match:
        return None
    label = match.group(1).upper()
    return next((option for option in options if option.label == label), None)


def tap_option(serial: str, option: QuizOption) -> None:
    x, y = option.center
    run_adb(
        ["shell", "input", "tap", str(int(x)), str(int(y))],
        serial=serial,
        timeout=15,
    )


def node_debug_lines(dump: QuizDump, limit: int = 120) -> list[str]:
    lines: list[str] = []
    for node in dump.nodes:
        if not node.label:
            continue
        x, y = node.center
        flags = []
        if node.clickable:
            flags.append("click")
        if not node.enabled:
            flags.append("disabled")
        suffix = f" [{' '.join(flags)}]" if flags else ""
        lines.append(
            f"{node.label}  @({x},{y})  {node.bounds}  {node.cls.split('.')[-1]}{suffix}"
        )
        if len(lines) >= limit:
            break
    return lines
