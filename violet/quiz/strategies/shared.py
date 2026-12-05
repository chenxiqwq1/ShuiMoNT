"""Small pure helpers shared by strategies. No UI or network access."""

from __future__ import annotations

import re

LETTERS = "ABCDEFGH"


def answer_letters(text: str) -> list[str]:
    matches = re.findall(
        r"答案\s*[:：]\s*([A-Ha-h][A-Ha-h,，、/\s]*)",
        text or "",
    )
    if matches:
        return list(dict.fromkeys(re.findall(r"[A-H]", matches[-1].upper())))
    judgment = re.search(
        r"答案\s*[:：]\s*(对|正确|√|是|错|错误|×|否)", text or ""
    )
    if judgment:
        return ["A" if judgment.group(1) in ("对", "正确", "√", "是") else "B"]
    return []
