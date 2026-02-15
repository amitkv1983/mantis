"""Local Ollama chat provider implementation."""

from __future__ import annotations

from typing import Any

import requests

from app.core.types import ChatProvider


class OllamaChatProvider(ChatProvider):
    """Chat provider backed by local Ollama `/api/chat` endpoint."""

    def __init__(self, model: str, base_url: str):
        self.model = model
        self.base_url = base_url.rstrip("/")

    def generate(
        self,
        messages: list[dict[str, Any]],
        temperature: float = 0.0,
    ) -> str:
        url = f"{self.base_url}/api/chat"
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        try:
            resp = requests.post(url, json=payload, timeout=180)
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise RuntimeError(f"Ollama chat request failed: {exc}") from exc

        data = resp.json()
        message = data.get("message") if isinstance(data, dict) else None
        if isinstance(message, dict):
            content = message.get("content")
            if isinstance(content, str) and content.strip():
                return content.strip()

        if isinstance(data, dict) and isinstance(data.get("response"), str):
            content = data["response"].strip()
            if content:
                return content

        raise RuntimeError("Ollama chat response missing assistant content.")
