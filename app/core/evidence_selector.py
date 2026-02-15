"""Stage 1 evidence selector (strict JSON output)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass

from pydantic import ValidationError

from app.core.types import ChatProvider, EvidenceSelection

logger = logging.getLogger(__name__)


@dataclass
class EvidenceCandidate:
    chunk_id: str
    manual_id: str
    manual_name: str
    page_start: int
    page_end: int
    section_path: list[str]
    heading: str
    text: str


def _default_selection(notes: str = "") -> EvidenceSelection:
    return EvidenceSelection(answerable=False, confidence=0.0, selected_chunks=[], notes=notes)


def _extract_json_object(raw: str) -> dict | None:
    raw = raw.strip()
    if not raw:
        return None
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        pass

    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    candidate = raw[start : end + 1]
    try:
        obj = json.loads(candidate)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        return None


def select_evidence(
    question: str,
    candidates: list[EvidenceCandidate],
    chat_provider: ChatProvider,
) -> EvidenceSelection:
    """Run Stage 1 evidence selection with strict JSON-only output."""
    if not candidates:
        return _default_selection("No candidates provided.")

    candidate_payload = []
    for c in candidates:
        candidate_payload.append(
            {
                "chunk_id": c.chunk_id,
                "manual_id": c.manual_id,
                "manual_name": c.manual_name,
                "page_start": c.page_start,
                "page_end": c.page_end,
                "section_path": c.section_path,
                "heading": c.heading,
                "text": c.text,
            }
        )

    schema_text = (
        '{\n'
        ' "answerable": boolean,\n'
        ' "confidence": number,\n'
        ' "selected_chunks": [\n'
        '   {\n'
        '     "chunk_id": "...",\n'
        '     "manual_id": "...",\n'
        '     "manual_name": "...",\n'
        '     "page_start": 1,\n'
        '     "page_end": 1,\n'
        '     "section_path": ["..."],\n'
        '     "heading": "...",\n'
        '     "reason": "..."\n'
        '   }\n'
        ' ],\n'
        ' "notes": "..."\n'
        '}'
    )

    system_prompt = (
        "You are an evidence selector for technical manuals. "
        "Return STRICT JSON only, no prose, no markdown, no extra keys. "
        "Select only chunks that directly answer the question. "
        "If insufficient evidence, set answerable=false and selected_chunks=[]."
    )

    user_prompt = (
        f"Question:\n{question}\n\n"
        f"Required JSON schema (exact keys):\n{schema_text}\n\n"
        "Candidates (use only these chunk IDs):\n"
        f"{json.dumps(candidate_payload, ensure_ascii=False)}"
    )

    try:
        raw = chat_provider.generate(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.0,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Stage 1 chat call failed: %s", exc)
        return _default_selection(f"Stage 1 call failed: {exc}")

    payload = _extract_json_object(raw)
    if payload is None:
        logger.warning("Stage 1 returned non-JSON output.")
        return _default_selection("Stage 1 output was not valid JSON.")

    try:
        selection = EvidenceSelection.model_validate(payload)
    except ValidationError as exc:
        logger.warning("Stage 1 JSON validation failed: %s", exc)
        return _default_selection("Stage 1 JSON did not match expected schema.")

    allowed_ids = {c.chunk_id for c in candidates}
    selection.selected_chunks = [chunk for chunk in selection.selected_chunks if chunk.chunk_id in allowed_ids]
    if not selection.selected_chunks:
        selection.answerable = False
    return selection
