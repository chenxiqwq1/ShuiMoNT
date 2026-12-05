"""Isolated quiz strategies sharing one snapshot model."""

from .model import QuizSnapshot, Tap
from .registry import STRATEGIES, strategy_for

__all__ = ["QuizSnapshot", "Tap", "STRATEGIES", "strategy_for"]
