"""Hybrid semantic + lexical retrieval."""

from __future__ import annotations

import json
from typing import Optional

from app.core.bm25_index import BM25Index
from app.core.guardrails import RetrievalGuardrails
from app.core.types import (
    EmbeddingProvider,
    SearchBadge,
    SearchResult,
    VectorStore,
    VectorStoreQueryResult,
)


def _normalize(scores: dict[str, float]) -> dict[str, float]:
    if not scores:
        return {}
    values = list(scores.values())
    mn, mx = min(values), max(values)
    if mx == mn:
        return {k: 1.0 if v > 0 else 0.0 for k, v in scores.items()}
    return {k: (v - mn) / (mx - mn) for k, v in scores.items()}


class HybridRetriever:
    """Weighted merge of semantic and lexical retrieval scores."""

    def __init__(
        self,
        embedding_provider: EmbeddingProvider,
        vector_store: VectorStore,
        bm25_index: BM25Index,
        semantic_weight: float = 0.55,
        lexical_weight: float = 0.45,
        semantic_top_n: int = 8,
        lexical_top_n: int = 8,
        guardrails: Optional[RetrievalGuardrails] = None,
    ):
        self.embedding_provider = embedding_provider
        self.vector_store = vector_store
        self.bm25_index = bm25_index
        self.semantic_weight = semantic_weight
        self.lexical_weight = lexical_weight
        self.semantic_top_n = semantic_top_n
        self.lexical_top_n = lexical_top_n
        self.guardrails = guardrails or RetrievalGuardrails()

    def search(self, query: str, top_k: int = 5) -> tuple[list[SearchResult], bool]:
        if not query.strip():
            return [], False
        query_vec = self.embedding_provider.embed_query(query)
        sem_raw = self.vector_store.query(query_embedding=query_vec, top_k=self.semantic_top_n)
        lex_raw = self.bm25_index.search(query, top_n=self.lexical_top_n)

        sem_scores: dict[str, float] = {
            row.chunk_id: 1.0 / (1.0 + max(row.distance, 0.0)) for row in sem_raw
        }
        lex_scores: dict[str, float] = {chunk.chunk_id: score for chunk, score in lex_raw}
        sem_norm = _normalize(sem_scores)
        lex_norm = _normalize(lex_scores)

        sem_map: dict[str, VectorStoreQueryResult] = {row.chunk_id: row for row in sem_raw}
        lex_map = {chunk.chunk_id: chunk for chunk, _ in lex_raw}
        union_ids = set(sem_map) | set(lex_map)

        merged: list[SearchResult] = []
        for chunk_id in union_ids:
            s_score = sem_norm.get(chunk_id, 0.0)
            l_score = lex_norm.get(chunk_id, 0.0)
            combined = self.semantic_weight * s_score + self.lexical_weight * l_score

            if chunk_id in sem_map:
                sem_row = sem_map[chunk_id]
                meta = sem_row.metadata
                section_raw = meta.get("section_path", "[]")
                try:
                    section_path = (
                        json.loads(section_raw)
                        if isinstance(section_raw, str)
                        else (section_raw if isinstance(section_raw, list) else [])
                    )
                except json.JSONDecodeError:
                    section_path = []
                text = sem_row.text
                manual_id = str(meta.get("manual_id", ""))
                manual_name = str(meta.get("manual_name", ""))
                page_start = int(meta.get("page_start", 1))
                page_end = int(meta.get("page_end", page_start))
                heading = str(meta.get("heading", ""))
            else:
                lex_chunk = lex_map[chunk_id]
                section_path = lex_chunk.section_path
                text = lex_chunk.text
                manual_id = lex_chunk.manual_id
                manual_name = lex_chunk.manual_name
                page_start = lex_chunk.page_start
                page_end = lex_chunk.page_end
                heading = lex_chunk.heading

            badge = SearchBadge.BOTH
            if chunk_id in sem_map and chunk_id not in lex_map:
                badge = SearchBadge.SEM
            elif chunk_id in lex_map and chunk_id not in sem_map:
                badge = SearchBadge.LEX

            merged.append(
                SearchResult(
                    chunk_id=chunk_id,
                    manual_id=manual_id,
                    manual_name=manual_name,
                    page_start=page_start,
                    page_end=page_end,
                    section_path=section_path,
                    heading=heading,
                    snippet=text[:300].strip(),
                    semantic_score=s_score,
                    lexical_score=l_score,
                    combined_score=combined,
                    badge=badge,
                )
            )
        merged.sort(key=lambda x: x.combined_score, reverse=True)
        output = merged[:top_k]
        best = output[0].combined_score if output else 0.0
        return output, self.guardrails.has_strong_match(best)
