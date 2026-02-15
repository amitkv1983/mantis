"""Chat provider stub for Milestone 2."""

from __future__ import annotations

from typing import Any

from app.core.types import ChatProvider


class StubChatProvider(ChatProvider):
    """Placeholder ChatProvider implementation."""

    def __init__(self, model: str = "qwen2.5:7b-instruct"):
        self.model = model

    def generate(
        self,
        messages: list[dict[str, Any]],
        temperature: float = 0.0,
    ) -> str:
        return "Chat is not implemented yet. This is a Milestone 2 placeholder."
