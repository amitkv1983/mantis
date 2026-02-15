"""Milestone 2 chat orchestration service."""

from __future__ import annotations

import logging

from app.core.answer_generator import SelectedEvidenceChunk, generate_answer
from app.core.evidence_selector import EvidenceCandidate, select_evidence
from app.core.types import ChatResponse, ManualStatus, OpenPageSuggestion

logger = logging.getLogger(__name__)

STAGE1_CONFIDENCE_THRESHOLD = 0.55


class ChatService:
    """Evidence-first two-stage chat service."""

    def __init__(
        self,
        registry,
        retriever,
        vector_store,
        bm25_index,
        embedding_provider,
        chat_provider,
        cfg,
    ):
        self.registry = registry
        self.retriever = retriever
        self.vector_store = vector_store
        self.bm25_index = bm25_index
        self.embedding_provider = embedding_provider
        self.chat_provider = chat_provider
        self.cfg = cfg

    def _ready_manuals_exist(self) -> bool:
        manuals = self.registry.list_manuals()
        return any(m.status == ManualStatus.READY for m in manuals)

    def _build_full_text_candidates(self, question: str, results: list) -> list[EvidenceCandidate]:
        query_vec = self.embedding_provider.embed_query(question)
        sem_rows = self.vector_store.query(
            query_embedding=query_vec,
            top_k=self.cfg.retrieval.semantic_top_n,
        )
        semantic_text_map = {row.chunk_id: row.text for row in sem_rows if row.text}

        candidates: list[EvidenceCandidate] = []
        for row in results:
            full_text = semantic_text_map.get(row.chunk_id)
            if not full_text:
                bm_chunk = self.bm25_index.get_chunk(row.chunk_id)
                if bm_chunk is not None:
                    full_text = bm_chunk.text
            if not full_text:
                logger.warning("Missing full text for chunk_id=%s; falling back to snippet.", row.chunk_id)
                full_text = row.snippet

            candidates.append(
                EvidenceCandidate(
                    chunk_id=row.chunk_id,
                    manual_id=row.manual_id,
                    manual_name=row.manual_name,
                    page_start=row.page_start,
                    page_end=row.page_end,
                    section_path=row.section_path,
                    heading=row.heading,
                    text=full_text,
                )
            )
        return candidates

    def ask(self, question: str) -> ChatResponse:
        question = (question or "").strip()
        if not question:
            return ChatResponse(kind="not_found", answer_markdown="Question is empty.")

        if not self._ready_manuals_exist():
            return ChatResponse(
                kind="not_ready",
                answer_markdown="No manuals are READY yet. Process at least one manual before chat.",
            )

        results, strong_match = self.retriever.search(
            query=question,
            top_k=self.cfg.retrieval.default_top_k,
        )

        if not results:
            return ChatResponse(
                kind="not_found",
                answer_markdown="No matching passages were found for this question.",
            )

        if not strong_match:
            return ChatResponse(
                kind="weak_match",
                answer_markdown="No strong match found. Showing closest matches.",
                closest_matches=results,
                open_page_suggestions=[
                    OpenPageSuggestion(
                        manual_id=r.manual_id,
                        manual_name=r.manual_name,
                        page=r.page_start,
                    )
                    for r in results
                ],
            )

        candidates = self._build_full_text_candidates(question, results)
        selection = select_evidence(question=question, candidates=candidates, chat_provider=self.chat_provider)

        if (not selection.answerable) or (selection.confidence < STAGE1_CONFIDENCE_THRESHOLD):
            return ChatResponse(
                kind="refusal",
                answer_markdown=(
                    "I cannot answer confidently from the retrieved evidence. "
                    "Showing closest matches for manual navigation."
                ),
                closest_matches=results,
                open_page_suggestions=[
                    OpenPageSuggestion(
                        manual_id=r.manual_id,
                        manual_name=r.manual_name,
                        page=r.page_start,
                    )
                    for r in results
                ],
            )

        candidate_by_id = {c.chunk_id: c for c in candidates}
        selected_with_text: list[SelectedEvidenceChunk] = []
        for selected in selection.selected_chunks:
            candidate = candidate_by_id.get(selected.chunk_id)
            if not candidate:
                logger.warning("Stage 1 selected unknown chunk_id=%s", selected.chunk_id)
                continue
            selected_with_text.append(
                SelectedEvidenceChunk(
                    ref=selected,
                    text=candidate.text,
                )
            )

        if not selected_with_text:
            return ChatResponse(
                kind="refusal",
                answer_markdown="No usable evidence remained after Stage 1 selection.",
                closest_matches=results,
            )

        answer = generate_answer(
            question=question,
            selected_chunks=selected_with_text,
            chat_provider=self.chat_provider,
        )

        return ChatResponse(
            kind="answer",
            answer_markdown=answer.answer_markdown,
            evidence_quotes=answer.evidence_quotes,
            citations=answer.citations,
            open_page_suggestions=answer.open_page_suggestions,
            closest_matches=results,
        )
