"""PDF text extraction with PyMuPDF."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import fitz

from app.core.types import PageRecord

logger = logging.getLogger(__name__)


def extract_pages_to_jsonl(pdf_path: Path, output_path: Path) -> list[PageRecord]:
    """Extract plain text per page and persist as JSONL."""
    pages: list[PageRecord] = []
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with fitz.open(pdf_path) as doc:
        for idx, page in enumerate(doc):
            text = page.get_text("text")
            pages.append(PageRecord(page_num=idx + 1, text=text))
    with output_path.open("w", encoding="utf-8") as f:
        for page in pages:
            f.write(json.dumps(page.model_dump(), ensure_ascii=False) + "\n")
    logger.info("Extracted %s pages from %s", len(pages), pdf_path)
    return pages


def load_pages_from_jsonl(path: Path) -> list[PageRecord]:
    """Load extracted pages JSONL."""
    if not path.exists():
        return []
    pages: list[PageRecord] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            pages.append(PageRecord.model_validate_json(line))
    return pages
