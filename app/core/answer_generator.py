"""Stage 2 answer generation using only selected evidence."""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass

from app.core.types import Citation, EvidenceQuote, OpenPageSuggestion, SelectedChunkRef

logger = logging.getLogger(__name__)


@dataclass
class SelectedEvidenceChunk:
    ref: SelectedChunkRef
    text: str


@dataclass
class AnswerResult:
    answer_markdown: str
    evidence_quotes: list[EvidenceQuote]
    citations: list[Citation]
    open_page_suggestions: list[OpenPageSuggestion]


def _truncate_words(text: str, max_words: int) -> str:
    words = text.replace("\n", " ").split()
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words])


def _build_quote(text: str) -> str:
    cleaned = " ".join(text.split())
    if not cleaned:
        return ""
    return _truncate_words(cleaned, 25)


def _build_citations(chunks: list[SelectedEvidenceChunk]) -> list[Citation]:
    grouped: dict[str, set[int]] = defaultdict(set)
    for item in chunks:
        pages = range(item.ref.page_start, item.ref.page_end + 1)
        grouped[item.ref.manual_name].update(pages)
    citations: list[Citation] = []
    for manual_name, pages in grouped.items():
        citations.append(Citation(manual_name=manual_name, pages=sorted(pages)))
    return citations


def _build_open_page_suggestions(chunks: list[SelectedEvidenceChunk]) -> list[OpenPageSuggestion]:
    seen: set[tuple[str, int]] = set()
    suggestions: list[OpenPageSuggestion] = []
    for item in chunks:
        key = (item.ref.manual_id, item.ref.page_start)
        if key in seen:
            continue
        seen.add(key)
        suggestions.append(
            OpenPageSuggestion(
                manual_id=item.ref.manual_id,
                manual_name=item.ref.manual_name,
                page=item.ref.page_start,
            )
        )
    return suggestions


def generate_answer(
    question: str,
    selected_chunks: list[SelectedEvidenceChunk],
    chat_provider,
) -> AnswerResult:
    """Generate conservative answer markdown using only selected chunks."""
    if not selected_chunks:
        return AnswerResult(
            answer_markdown=(
                "## Answer:\nInsufficient evidence to answer from the selected manual excerpts.\n\n"
                "## Evidence:\n- None\n\n"
                "## Citations:\n- None"
            ),
            evidence_quotes=[],
            citations=[],
            open_page_suggestions=[],
        )

    evidence_blocks = []
    for item in selected_chunks:
        evidence_blocks.append(
            {
                "chunk_id": item.ref.chunk_id,
                "manual_name": item.ref.manual_name,
                "page_start": item.ref.page_start,
                "page_end": item.ref.page_end,
                "section_path": item.ref.section_path,
                "heading": item.ref.heading,
                "text": item.text,
            }
        )

    system_prompt = (
        "You answer questions using only supplied evidence chunks. "
        "If evidence is insufficient, explicitly refuse. "
        "Output markdown with exact headings: '## Answer:', '## Evidence:', '## Citations:'. "
        "In Evidence, include 1-3 short verbatim quotes, each <= 25 words, with manual and page."
    )

    user_prompt = (
        f"Question:\n{question}\n\n"
        "Use ONLY these selected evidence chunks:\n"
        f"{evidence_blocks}"
    )

    try:
        answer_markdown = chat_provider.generate(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.0,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Stage 2 chat call failed: %s", exc)
        answer_markdown = (
            "## Answer:\nUnable to generate an answer right now.\n\n"
            "## Evidence:\n- Generation failed\n\n"
            "## Citations:\n- None"
        )

    if "## Answer:" not in answer_markdown:
        answer_markdown = f"## Answer:\n{answer_markdown.strip()}\n\n## Evidence:\n\n## Citations:\n"

    evidence_quotes: list[EvidenceQuote] = []
    for item in selected_chunks[:3]:
        quote = _build_quote(item.text)
        if not quote:
            continue
        evidence_quotes.append(
            EvidenceQuote(
                quote=quote,
                manual_name=item.ref.manual_name,
                page=item.ref.page_start,
            )
        )

    citations = _build_citations(selected_chunks)
    open_pages = _build_open_page_suggestions(selected_chunks)

    return AnswerResult(
        answer_markdown=answer_markdown,
        evidence_quotes=evidence_quotes,
        citations=citations,
        open_page_suggestions=open_pages,
    )
