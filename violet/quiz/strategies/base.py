"""Strategy contract. Each implementation owns only its own logic."""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..model import QuizSnapshot, Tap


class QuizStrategy(ABC):
    key = ""
    label = ""
    exclusive = False
    max_corrections = 1

    @abstractmethod
    def build_prompt(self, snapshot: QuizSnapshot) -> str:
        """Build the text-model prompt for this question type."""

    @abstractmethod
    def parse_answer(self, text: str) -> list[str]:
        """Parse the model output into option letters."""

    @abstractmethod
    def validate(self, letters: list[str]) -> list[str] | None:
        """Return a normalized answer, or None when the shape is invalid."""

    @abstractmethod
    def plan_taps(
        self,
        selected: set[str],
        answer: list[str],
        count: int,
    ) -> list[Tap]:
        """Return the taps this strategy would perform."""
