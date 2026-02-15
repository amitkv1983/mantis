"""Text-only heading detection heuristics."""

from __future__ import annotations

import re
from collections import defaultdict

from app.core.types import HeadingRecord, PageRecord

NUMBERED_PATTERNS = [
    re.compile(r"^\d+(\.\d+)*\s+.+"),
    re.compile(r"^\d+-\d+\s+.+"),
    re.compile(r"^[A-Z]\.\s+.+"),
]
KEYWORD_PATTERN = re.compile(r"\b(CHAPTER|SECTION|PART|APPENDIX)\b", re.IGNORECASE)


def _is_all_caps_short(line: str) -> bool:
    stripped = line.strip()
    if len(stripped) < 4 or len(stripped) > 80:
        return False
    alpha = [c for c in stripped if c.isalpha()]
    if not alpha:
        return False
    upper_ratio = sum(1 for c in alpha if c.isupper()) / max(1, len(alpha))
    return upper_ratio > 0.85


def build_noise_line_set(pages: list[PageRecord]) -> set[str]:
    """Identify repeated header/footer lines across many pages."""
    page_presence: dict[str, set[int]] = defaultdict(set)
    for page in pages:
        lines = [ln.strip() for ln in page.text.splitlines() if ln.strip()]
        for line in set(lines):
            page_presence[line].add(page.page_num)
    threshold = max(3, int(len(pages) * 0.4))
    return {line for line, page_set in page_presence.items() if len(page_set) >= threshold}


def infer_heading_level(text: str) -> int:
    """Infer heading level 1/2/3 or 0 for unknown."""
    stripped = text.strip()
    if KEYWORD_PATTERN.search(stripped):
        return 1
    numbered = re.match(r"^(\d+)(?:\.(\d+))?(?:\.(\d+))?\s+.+", stripped)
    if numbered:
        if numbered.group(3):
            return 3
        if numbered.group(2):
            return 2
        return 1
    if re.match(r"^\d+-\d+\s+.+", stripped):
        return 2
    if _is_all_caps_short(stripped):
        return 2
    return 0


def detect_headings(pages: list[PageRecord]) -> list[HeadingRecord]:
    """Detect headings from extracted text using text heuristics."""
    noise_lines = build_noise_line_set(pages)
    headings: list[HeadingRecord] = []
    for page in pages:
        lines = page.text.splitlines()
        for idx, raw_line in enumerate(lines):
            line = raw_line.strip()
            if not line or line in noise_lines:
                continue
            score = 0
            if any(pattern.match(line) for pattern in NUMBERED_PATTERNS):
                score += 2
            if KEYWORD_PATTERN.search(line):
                score += 2
            if _is_all_caps_short(line):
                score += 1
            prev_blank = idx == 0 or not lines[idx - 1].strip()
            next_blank = idx == len(lines) - 1 or not lines[idx + 1].strip()
            if prev_blank and next_blank:
                score += 1
            if score >= 2:
                headings.append(
                    HeadingRecord(
                        page_num=page.page_num,
                        line_index=idx,
                        text=line,
                        level=infer_heading_level(line),
                    )
                )
    return headings
