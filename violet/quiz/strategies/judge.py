from __future__ import annotations

import re

from ..model import QuizSnapshot, Tap
from .base import QuizStrategy
from .shared import answer_letters

JUDGE_PROMPT = """这是【判断题】。A 表示“正确”，B 表示“错误”，只能二选一。
请按整句话的陈述判断，不要只看单个词。
注意“都、一定、只要、完全、无关、只能”这类绝对化表述经常意味着陈述错误，但仍要结合题干整体判断。
只输出一行：答案：A 或 答案：B，不要解释。

{ocr}"""


class JudgeStrategy(QuizStrategy):
    key = "判断"
    label = "判断题"
    exclusive = True
    max_corrections = 1

    def build_prompt(self, snapshot: QuizSnapshot) -> str:
        prompt = JUDGE_PROMPT.format(ocr=snapshot.raw_text)
        if "腐败" in snapshot.raw_text and "最大风险" in snapshot.raw_text:
            prompt += (
                "\n\n易混点提醒：官方表述是“腐败是党面临的最大风险、"
                "最大威胁、最大挑战”，这句话应判为“对”。"
            )
        return prompt

    def parse_answer(self, text: str) -> list[str]:
        letters = answer_letters(text)
        if len(letters) == 1 and letters[0] in "AB":
            return letters
        standalone = re.findall(r"(?m)^\s*([AB])\s*$", (text or "").upper())
        if standalone:
            return [standalone[-1]]
        match = re.search(
            r"(?:答案|判断|选择|是)\s*[:：]?\s*([AB])",
            (text or "").upper(),
        )
        return [match.group(1)] if match else []

    def validate(self, letters: list[str]) -> list[str] | None:
        return list(letters) if len(letters) == 1 and letters[0] in "AB" else None

    def plan_taps(
        self, selected: set[str], answer: list[str], count: int
    ) -> list[Tap]:
        if len(answer) != 1 or answer[0] not in "AB":
            return []
        letter = answer[0]
        if selected == {letter}:
            return []
        if letter in selected:
            return [
                Tap(item, "取消多余选项")
                for item in sorted(selected - {letter})
            ]
        return [Tap(letter, "点选判断题答案")]
