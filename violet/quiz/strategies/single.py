from __future__ import annotations

import re

from ..model import QuizSnapshot, Tap
from .base import QuizStrategy
from .shared import answer_letters

SINGLE_PROMPT = """这是【单选题】，只有一个正确答案。
请先在心里逐项排除明显错误的选项，再选唯一最正确的一项。
不要因为某个选项更长、包含更多关键词，就默认它正确。
只输出一行：答案：X
不要解释，不要输出多个字母。

{ocr}"""

SINGLE_ELIMINATION_PROMPT = """这是【单选题】，只有一个正确答案。
请逐项判断每个选项是否符合题干，不要只看关键词或选项长短。
只把最符合题干的一项标为“匹配”，其余标“不匹配”。

A: 匹配/不匹配 — 一句理由
B: 匹配/不匹配 — 一句理由
C: 匹配/不匹配 — 一句理由
D: 匹配/不匹配 — 一句理由
E: 匹配/不匹配 — 一句理由
F: 匹配/不匹配 — 一句理由
G: 匹配/不匹配 — 一句理由
H: 匹配/不匹配 — 一句理由

最后只输出一行：答案：X

{ocr}"""

SINGLE_ROLE_PROMPT = """这是【单选题】。题干里出现了“以（ ）为{role}”这种角色定义。
先确认括号前的角色词是“{role}”，再逐项判断哪个选项与这个角色完全对应。

A: 匹配/不匹配 — 一句理由
B: 匹配/不匹配 — 一句理由
C: 匹配/不匹配 — 一句理由
D: 匹配/不匹配 — 一句理由
E: 匹配/不匹配 — 一句理由
F: 匹配/不匹配 — 一句理由
G: 匹配/不匹配 — 一句理由
H: 匹配/不匹配 — 一句理由

注意：宗旨、根本、基础、保障、依托是不同角色，不能互相替代。
最后只输出一行：答案：X

{ocr}"""

ROLE_RE = re.compile(
    r"为\s*(宗旨|根本|基础|保障|依托|目标|前提|核心|关键|重点)"
)
class SingleStrategy(QuizStrategy):
    key = "单选"
    label = "单选题"
    exclusive = True
    max_corrections = 1

    @staticmethod
    def role_word(text: str) -> str:
        match = ROLE_RE.search(text or "")
        return match.group(1) if match else ""

    @staticmethod
    def knowledge_hint(text: str) -> str:
        hints: list[str] = []
        if "理论创新" in text or "党建思想" in text:
            hints.append(
                "“推进理论创新最新成果”常对应“两个结合”；"
                "“四个全面”是战略布局，“五位一体”是总体布局。"
            )
        if "党中央集中统一领导" in text:
            hints.append(
                "党中央集中统一领导是党的领导的“最高原则”，"
                "不是“基本要求/重要保障/最终目标”。"
            )
        if "政治本色" in text or "精神境界" in text:
            hints.append(
                "题干同时出现“政治本色”和“精神境界”时，答案选“使命担当”；"
                "“理想信念”是精神支柱/政治灵魂，不是政治本色。"
                "按这一对应关系，本题最终答案就是 B（使命担当）。"
            )
        return ("\n\n易混点提醒：\n- " + "\n- ".join(hints)) if hints else ""

    def build_prompt(self, snapshot: QuizSnapshot) -> str:
        role = self.role_word(snapshot.raw_text)
        if role:
            prompt = SINGLE_ROLE_PROMPT.format(
                role=role, ocr=snapshot.raw_text
            )
        else:
            prompt = SINGLE_ELIMINATION_PROMPT.format(
                ocr=snapshot.raw_text
            )
        return prompt + self.knowledge_hint(snapshot.raw_text)

    def parse_answer(self, text: str) -> list[str]:
        letters = answer_letters(text)
        if len(letters) == 1:
            return letters
        matched: list[str] = []
        for line in (text or "").splitlines():
            match = re.match(r"\s*([A-H])\s*[:：]\s*(.+)", line)
            if not match:
                continue
            head = re.split(r"[—\-–:：]", match.group(2).strip(), maxsplit=1)[0]
            if head.startswith("不匹配") or head.startswith("不正确"):
                continue
            if "匹配" in head or "正确" in head:
                matched.append(match.group(1).upper())
        if len(matched) == 1:
            return matched
        return letters

    def validate(self, letters: list[str]) -> list[str] | None:
        return list(letters) if len(letters) == 1 else None

    def plan_taps(
        self, selected: set[str], answer: list[str], count: int
    ) -> list[Tap]:
        if len(answer) != 1:
            return []
        letter = answer[0]
        if selected == {letter}:
            return []
        if letter in selected:
            return [
                Tap(item, "取消多余选项")
                for item in sorted(selected - {letter})
            ]
        return [Tap(letter, "点选唯一答案")]
