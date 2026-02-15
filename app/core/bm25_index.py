"""In-memory BM25 index over READY manual chunks."""

from __future__ import annotations

import re
from pathlib import Path

from rank_bm25 import BM25Okapi

from app.core.chunking import load_chunks_jsonl
from app.core.types import ChunkRecord, ManualRecord, ManualStatus


def simple_tokenize(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


class BM25Index:
    """Simple in-memory BM25 index for chunk lexical retrieval."""

    def __init__(self) -> None:
        self._bm25: BM25Okapi | None = None
        self._chunks: list[ChunkRecord] = []
        self.chunk_by_id: dict[str, ChunkRecord] = {}

    def rebuild(self, manuals: list[ManualRecord], extracted_dir: Path) -> None:
        self._chunks = []
        for manual in manuals:
            if manual.status != ManualStatus.READY:
                continue
            chunk_path = extracted_dir / f"{manual.manual_id}.chunks.jsonl"
            self._chunks.extend(load_chunks_jsonl(chunk_path))
        self.chunk_by_id = {chunk.chunk_id: chunk for chunk in self._chunks}
        corpus = [simple_tokenize(chunk.text) for chunk in self._chunks]
        self._bm25 = BM25Okapi(corpus) if corpus else None

    def search(self, query: str, top_n: int = 8) -> list[tuple[ChunkRecord, float]]:
        if not self._bm25 or not self._chunks:
            return []
        tokens = simple_tokenize(query)
        if not tokens:
            return []
        scores = self._bm25.get_scores(tokens)
        indexed = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)[:top_n]
        return [(self._chunks[idx], float(score)) for idx, score in indexed]

    def get_chunk(self, chunk_id: str) -> ChunkRecord | None:
        """Get full chunk by ID in O(1) after rebuild."""
        return self.chunk_by_id.get(chunk_id)
