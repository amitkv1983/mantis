"""Section-aware chunking for extracted manual text."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from app.core.types import ChunkRecord, HeadingRecord, PageRecord


@dataclass
class _Paragraph:
    page_num: int
    text: str
    section_path: list[str]
    heading: str
    hard_key: str


def _build_paragraphs(
    pages: list[PageRecord],
    headings: list[HeadingRecord],
) -> list[_Paragraph]:
    heading_map: dict[tuple[int, int], HeadingRecord] = {
        (h.page_num, h.line_index): h for h in headings
    }
    stack: dict[int, str] = {}
    current_hard_key = "root"
    paragraphs: list[_Paragraph] = []
    for page in pages:
        lines = page.text.splitlines()
        buffer: list[str] = []
        for idx, raw_line in enumerate(lines):
            heading = heading_map.get((page.page_num, idx))
            if heading:
                if buffer:
                    text = " ".join(ln.strip() for ln in buffer if ln.strip()).strip()
                    if text:
                        section_path = [stack[level] for level in sorted(stack) if stack[level]]
                        paragraphs.append(
                            _Paragraph(
                                page_num=page.page_num,
                                text=text,
                                section_path=section_path,
                                heading=section_path[-1] if section_path else "",
                                hard_key=current_hard_key,
                            )
                        )
                    buffer = []
                level = heading.level if heading.level in {1, 2, 3} else 3
                stack[level] = heading.text
                for key in [k for k in list(stack.keys()) if k > level]:
                    del stack[key]
                if level in {1, 2}:
                    l1 = stack.get(1, "")
                    l2 = stack.get(2, "")
                    current_hard_key = f"{l1}|{l2}"
                continue
            if raw_line.strip():
                buffer.append(raw_line)
            elif buffer:
                text = " ".join(ln.strip() for ln in buffer if ln.strip()).strip()
                if text:
                    section_path = [stack[level] for level in sorted(stack) if stack[level]]
                    paragraphs.append(
                        _Paragraph(
                            page_num=page.page_num,
                            text=text,
                            section_path=section_path,
                            heading=section_path[-1] if section_path else "",
                            hard_key=current_hard_key,
                        )
                    )
                buffer = []
        if buffer:
            text = " ".join(ln.strip() for ln in buffer if ln.strip()).strip()
            if text:
                section_path = [stack[level] for level in sorted(stack) if stack[level]]
                paragraphs.append(
                    _Paragraph(
                        page_num=page.page_num,
                        text=text,
                        section_path=section_path,
                        heading=section_path[-1] if section_path else "",
                        hard_key=current_hard_key,
                    )
                )
    return paragraphs


def _make_chunk(
    manual_id: str,
    manual_name: str,
    idx: int,
    paras: list[_Paragraph],
    overlap_text: str = "",
) -> ChunkRecord:
    chunk_text = "\n\n".join([p.text for p in paras]).strip()
    if overlap_text:
        chunk_text = f"{overlap_text}\n\n{chunk_text}".strip()
    return ChunkRecord(
        chunk_id=f"{manual_id}:{idx:06d}",
        manual_id=manual_id,
        manual_name=manual_name,
        page_start=min(p.page_num for p in paras),
        page_end=max(p.page_num for p in paras),
        section_path=paras[-1].section_path if paras else [],
        heading=paras[-1].heading if paras else "",
        text=chunk_text,
    )


def build_chunks(
    manual_id: str,
    manual_name: str,
    pages: list[PageRecord],
    headings: list[HeadingRecord],
    chunk_size: int,
    overlap: int,
) -> list[ChunkRecord]:
    """Build section-aware chunks with hard boundaries at level 1/2 headings."""
    paragraphs = _build_paragraphs(pages, headings)
    if not paragraphs:
        return []

    grouped: list[list[_Paragraph]] = []
    current: list[_Paragraph] = [paragraphs[0]]
    for para in paragraphs[1:]:
        if para.hard_key != current[-1].hard_key:
            grouped.append(current)
            current = [para]
        else:
            current.append(para)
    grouped.append(current)

    chunks: list[ChunkRecord] = []
    chunk_idx = 0
    min_size = int(chunk_size * 0.45)
    carryover: list[_Paragraph] = []
    for group in grouped:
        if carryover:
            group = carryover + group
            carryover = []
        local_paras: list[_Paragraph] = []
        local_len = 0
        prev_chunk_text = ""
        for para in group:
            para_len = len(para.text)
            if local_paras and local_len + para_len > chunk_size:
                overlap_text = prev_chunk_text[-overlap:] if prev_chunk_text else ""
                chunk = _make_chunk(
                    manual_id=manual_id,
                    manual_name=manual_name,
                    idx=chunk_idx,
                    paras=local_paras,
                    overlap_text=overlap_text,
                )
                chunks.append(chunk)
                chunk_idx += 1
                prev_chunk_text = chunk.text
                local_paras = [para]
                local_len = para_len
            else:
                local_paras.append(para)
                local_len += para_len + 2
        if local_paras:
            if len("\n\n".join(p.text for p in local_paras)) < min_size:
                carryover = local_paras
            else:
                overlap_text = prev_chunk_text[-overlap:] if prev_chunk_text else ""
                chunk = _make_chunk(
                    manual_id=manual_id,
                    manual_name=manual_name,
                    idx=chunk_idx,
                    paras=local_paras,
                    overlap_text=overlap_text,
                )
                chunks.append(chunk)
                chunk_idx += 1
    if carryover:
        chunk = _make_chunk(
            manual_id=manual_id,
            manual_name=manual_name,
            idx=chunk_idx,
            paras=carryover,
            overlap_text=chunks[-1].text[-overlap:] if chunks else "",
        )
        chunks.append(chunk)
    return chunks


def write_chunks_jsonl(chunks: list[ChunkRecord], output_path: Path) -> None:
    """Persist chunks to JSONL file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(json.dumps(chunk.model_dump(), ensure_ascii=False) + "\n")


def load_chunks_jsonl(path: Path) -> list[ChunkRecord]:
    """Load chunks from JSONL."""
    if not path.exists():
        return []
    rows: list[ChunkRecord] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rows.append(ChunkRecord.model_validate_json(line))
    return rows
