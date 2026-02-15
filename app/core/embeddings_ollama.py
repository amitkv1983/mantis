"""Local Ollama embedding provider implementation."""

from __future__ import annotations

import logging
from typing import Any

import requests

from app.core.types import EmbeddingProvider

logger = logging.getLogger(__name__)


class OllamaEmbeddingProvider(EmbeddingProvider):
    """Embedding provider backed by local Ollama `/api/embed` endpoint."""

    def __init__(self, model: str, base_url: str, batch_size: int = 32):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.batch_size = batch_size
        self._api_mode: str | None = None  # "embed" (new) or "embeddings" (legacy)

    def _embed_batch_api(self, texts: list[str]) -> list[list[float]]:
        """Use Ollama's newer `/api/embed` endpoint."""
        url = f"{self.base_url}/api/embed"
        payload: dict[str, Any] = {"model": self.model, "input": texts}
        resp = requests.post(url, json=payload, timeout=120)
        resp.raise_for_status()
        data = resp.json()
        embeddings = data.get("embeddings")
        if isinstance(embeddings, list) and embeddings:
            return embeddings
        single = data.get("embedding")
        if single is not None and len(texts) == 1:
            return [single]
        raise RuntimeError("Ollama `/api/embed` returned no embeddings.")

    def _embed_legacy_api(self, texts: list[str]) -> list[list[float]]:
        """Use Ollama's legacy `/api/embeddings` endpoint (one prompt per request)."""
        url = f"{self.base_url}/api/embeddings"
        output: list[list[float]] = []
        for text in texts:
            payload: dict[str, Any] = {"model": self.model, "prompt": text}
            resp = requests.post(url, json=payload, timeout=120)
            resp.raise_for_status()
            data = resp.json()
            vector = data.get("embedding")
            if not isinstance(vector, list):
                raise RuntimeError("Ollama `/api/embeddings` returned no embedding.")
            output.append(vector)
        return output

    def _embed_openai_compat_api(self, texts: list[str]) -> list[list[float]]:
        """Use Ollama OpenAI-compatible `/v1/embeddings` endpoint."""
        url = f"{self.base_url}/v1/embeddings"
        payload: dict[str, Any] = {"model": self.model, "input": texts}
        resp = requests.post(url, json=payload, timeout=120)
        resp.raise_for_status()
        data = resp.json()
        rows = data.get("data")
        if not isinstance(rows, list):
            raise RuntimeError("Ollama `/v1/embeddings` returned invalid payload.")
        vectors: list[list[float]] = []
        for row in rows:
            emb = row.get("embedding") if isinstance(row, dict) else None
            if not isinstance(emb, list):
                raise RuntimeError("Ollama `/v1/embeddings` returned invalid embedding row.")
            vectors.append(emb)
        return vectors

    @staticmethod
    def _is_model_missing_error(exc: requests.exceptions.HTTPError) -> bool:
        if exc.response is None:
            return False
        try:
            body = exc.response.text.lower()
        except Exception:  # noqa: BLE001
            return False
        return "model" in body and ("not found" in body or "pull" in body)

    @staticmethod
    def _error_text(exc: Exception) -> str:
        if isinstance(exc, requests.exceptions.HTTPError) and exc.response is not None:
            try:
                return exc.response.text[:500]
            except Exception:  # noqa: BLE001
                return ""
        return str(exc)

    @staticmethod
    def _sanitize_text(text: str) -> str:
        # Remove null/control bytes and normalize empty payloads.
        cleaned = text.replace("\x00", " ")
        cleaned = "".join(ch if ch.isprintable() or ch in "\n\t" else " " for ch in cleaned)
        cleaned = cleaned.strip()
        return cleaned if cleaned else " "

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        if self._api_mode == "embed":
            return self._embed_batch_api(texts)
        if self._api_mode == "embeddings":
            return self._embed_legacy_api(texts)
        if self._api_mode == "openai":
            return self._embed_openai_compat_api(texts)

        # First-call detection with fallbacks for mixed Ollama versions/configs.
        try:
            vectors = self._embed_batch_api(texts)
            self._api_mode = "embed"
            return vectors
        except requests.exceptions.HTTPError as exc:
            if self._is_model_missing_error(exc):
                raise RuntimeError(
                    f"Embedding model '{self.model}' is not available in Ollama. "
                    f"Run: ollama pull {self.model}"
                ) from exc
            status_code = exc.response.status_code if exc.response is not None else None
            if status_code != 404:
                raise

        try:
            logger.warning("`/api/embed` unavailable. Trying `/api/embeddings`.")
            vectors = self._embed_legacy_api(texts)
            self._api_mode = "embeddings"
            return vectors
        except requests.exceptions.HTTPError as exc:
            if self._is_model_missing_error(exc):
                raise RuntimeError(
                    f"Embedding model '{self.model}' is not available in Ollama. "
                    f"Run: ollama pull {self.model}"
                ) from exc
            status_code = exc.response.status_code if exc.response is not None else None
            if status_code != 404:
                raise

        logger.warning("`/api/embeddings` unavailable. Trying `/v1/embeddings`.")
        vectors = self._embed_openai_compat_api(texts)
        self._api_mode = "openai"
        return vectors

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        sanitized = [self._sanitize_text(t) for t in texts]
        output: list[list[float]] = []

        def embed_resilient(batch: list[str], start_idx: int) -> list[list[float]]:
            try:
                return self._embed_batch(batch)
            except requests.exceptions.HTTPError as exc:
                status = exc.response.status_code if exc.response is not None else None
                if status not in {400, 413, 422}:
                    raise
                logger.warning(
                    "Embedding HTTP %s for batch size=%s at index=%s. Attempting split. Error=%s",
                    status,
                    len(batch),
                    start_idx,
                    self._error_text(exc),
                )
            except requests.exceptions.RequestException as exc:
                logger.warning(
                    "Embedding request error for batch size=%s at index=%s. Attempting split. Error=%s",
                    len(batch),
                    start_idx,
                    self._error_text(exc),
                )

            if len(batch) > 1:
                mid = len(batch) // 2
                left = embed_resilient(batch[:mid], start_idx)
                right = embed_resilient(batch[mid:], start_idx + mid)
                return left + right

            # Single-item fallback with truncation in case of model/context limits.
            single = self._sanitize_text(batch[0])
            for limit in [12000, 8000, 4000, 2000, 1000]:
                candidate = single if len(single) <= limit else single[:limit]
                try:
                    return self._embed_batch([candidate])
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "Single-item embedding retry failed (limit=%s) at index=%s: %s",
                        limit,
                        start_idx,
                        self._error_text(exc),
                    )

            # Last resort: keep pipeline alive with a placeholder vector.
            try:
                logger.warning(
                    "Using placeholder embedding for failed chunk at index=%s; original chunk skipped.",
                    start_idx,
                )
                return self._embed_batch(["manual chunk placeholder"])
            except Exception as exc:  # noqa: BLE001
                raise RuntimeError(
                    f"Failed to embed chunk at index {start_idx} after fallback retries."
                ) from exc

        for i in range(0, len(sanitized), self.batch_size):
            batch = sanitized[i : i + self.batch_size]
            logger.info("Embedding batch %s-%s (%s texts)", i, i + len(batch) - 1, len(batch))
            output.extend(embed_resilient(batch, i))
        return output

    def embed_query(self, text: str) -> list[float]:
        vectors = self.embed_texts([text])
        if not vectors:
            raise RuntimeError("No query embedding returned by provider.")
        return vectors[0]
