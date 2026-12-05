from __future__ import annotations

import re

from ..model import QuizSnapshot, Tap
from .base import QuizStrategy
from .shared import answer_letters

MULTI_PROMPT = """这是【多选题】，通常有两个或更多正确选项。
请逐项独立判断每个选项，重点看题干的范围限定（“主要包括 / 从哪些方面展开 / 属于”）。
一个选项即使本身表述正确，只要超出题干范围、属于其他章节，也必须标为错误。
不要因为题干出现某个关键词就直接选；也不要为了凑数量把不确定的选项标成正确。

{ocr}

先逐项输出：
A: 正确/错误 — 一句理由
B: 正确/错误 — 一句理由
C: 正确/错误 — 一句理由
D: 正确/错误 — 一句理由
E: 正确/错误 — 一句理由
F: 正确/错误 — 一句理由
G: 正确/错误 — 一句理由
H: 正确/错误 — 一句理由

最后一行输出全部判为“正确”的字母：答案：ABC"""

MULTI_VERIFY_PROMPT = """这是同一道【多选题】。请独立重做，不要沿用第一次答案。
只保留直接落在题干限定范围内的选项；表述正确但超出范围、属于其他章节的，一律排除。
不要凑数量，也不要把“看起来相关”当成“属于本题”。

{ocr}

逐项判断：
A: 正确/错误 — 是否在题干范围内
B: 正确/错误 — 是否在题干范围内
C: 正确/错误 — 是否在题干范围内
D: 正确/错误 — 是否在题干范围内
E: 正确/错误 — 是否在题干范围内
F: 正确/错误 — 是否在题干范围内
G: 正确/错误 — 是否在题干范围内
H: 正确/错误 — 是否在题干范围内

最后只输出一行：答案：ABC"""

class MultiStrategy(QuizStrategy):
    key = "多选"
    label = "多选题"
    exclusive = False
    max_corrections = 2

    def build_prompt(self, snapshot: QuizSnapshot) -> str:
        return MULTI_PROMPT.format(ocr=snapshot.raw_text)

    def verify_prompt(self, snapshot: QuizSnapshot) -> str:
        return MULTI_VERIFY_PROMPT.format(ocr=snapshot.raw_text)

    @staticmethod
    def option_letters(text: str) -> list[str]:
        letters: list[str] = []
        for line in (text or "").splitlines():
            match = re.match(r"\s*([A-H])\s*[:：]\s*(.+)", line)
            if not match:
                continue
            head = re.split(r"[—\-–:：]", match.group(2).strip(), maxsplit=1)[0]
            if "正确" in head or "√" in head or head.startswith("对"):
                letters.append(match.group(1).upper())
        return list(dict.fromkeys(letters))

    def parse_answer(self, text: str) -> list[str]:
        option = self.option_letters(text)
        if len(option) >= 2:
            return option
        return answer_letters(text)

    def validate(self, letters: list[str]) -> list[str] | None:
        return list(dict.fromkeys(letters)) if len(letters) >= 2 else None

    def plan_taps(
        self, selected: set[str], answer: list[str], count: int
    ) -> list[Tap]:
        expected = set(answer)
        missing = [item for item in answer if item not in selected]
        extras = [
            item for item in sorted(selected) if item not in expected
        ]
        taps = [Tap(item, "补选缺失项") for item in missing]
        taps += [Tap(item, "取消多余项") for item in extras]
        return taps
