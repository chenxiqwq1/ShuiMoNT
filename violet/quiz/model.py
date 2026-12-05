"""Shared data contracts for all three quiz strategies."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class QuizSnapshot:
    """Everything a strategy may read. Strategies never touch UI/adb/AI."""

    qtype: str
    question: str = ""
    options: dict[str, str] = field(default_factory=dict)
    selected: frozenset[str] = frozenset()
    rows: tuple[int, ...] = ()
    source: str = ""
    raw_text: str = ""

    @property
    def count(self) -> int:
        if self.options:
            return max("ABCDEFGH".index(k) for k in self.options) + 1
        return len(self.rows)


@dataclass(frozen=True)
class Tap:
    letter: str
    reason: str = ""
