from __future__ import annotations

from .strategies import JudgeStrategy, MultiStrategy, SingleStrategy

STRATEGIES = {
    "单选": SingleStrategy(),
    "多选": MultiStrategy(),
    "判断": JudgeStrategy(),
}


def strategy_for(qtype: str):
    return STRATEGIES.get(qtype)
