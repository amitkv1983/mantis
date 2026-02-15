"""Basic retrieval guardrails."""

from __future__ import annotations

from pydantic import BaseModel


class RetrievalGuardrails(BaseModel):
    strong_match_threshold: float = 0.45

    def has_strong_match(self, best_score: float) -> bool:
        return best_score >= self.strong_match_threshold


class ChatGuardrails(BaseModel):
    """Milestone 2 placeholder guardrails for chat."""

    min_sources: int = 2
